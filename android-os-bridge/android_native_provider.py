"""Adapter for an injected native Android inference transport.
No HTTP, subprocess, Ollama, implicit fallback, or memory writes.
The caller owns lifecycle. Android laboratory supplies a JNI transport.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from threading import Lock
from typing import Any

from .model_provider import ModelProvider

MODEL = "qwen2.5:0.5b"
PROVIDER = "llama.cpp-android-jni"
EMBEDDING_MODEL = "nomic-embed-text-v2-moe"
EMBEDDING_SHA = "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22"
EMBEDDING_DIM = 768
MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


@dataclass(slots=True)
class NativeResult:
    ok: bool
    text: str
    model: str
    provider: str = PROVIDER
    error: str | None = None
    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None
    peft_requested: bool = False
    peft_applied: bool = False

    def to_dict(self):
        return asdict(self)


@dataclass(slots=True)
class NativeEmbeddingResult:
    ok: bool
    model: str
    embeddings: list[list[float]] = field(default_factory=list)
    provider: str = PROVIDER
    error: str | None = "native embeddings not implemented"

    @property
    def dimensions(self):
        return len(self.embeddings[0]) if self.ok and self.embeddings else 0

    def to_dict(self, include_vectors=False):
        result = asdict(self)
        result["dimensions"] = self.dimensions
        if not include_vectors:
            result.pop("embeddings")
        return result


class AndroidNativeProvider(ModelProvider):
    provider = PROVIDER

    def __init__(
        self,
        transport: Callable[[str, str, int], str],
        *,
        embedding_transport: Callable[[str, str], str] | None = None,
    ):
        if not callable(transport):
            raise TypeError("native transport required")
        if embedding_transport is not None and not callable(embedding_transport):
            raise TypeError("native embedding transport must be callable")
        self._transport = transport
        self._embedding_transport = embedding_transport
        self._embedding_observed = False
        self._lock = Lock()
        self._observed = False

    def health(self) -> dict[str, Any]:
        return {
            "ok": self._observed,
            "provider": self.provider,
            "model": MODEL,
            "native_generation_observed": self._observed,
            "embeddings_supported": self._embedding_transport is not None,
            "native_embedding_observed": self._embedding_observed,
            "peft_supported": False,
            "structured_output_supported": False,
            "network_required": False,
        }

    def generate(
        self,
        model: str,
        prompt: str,
        system: str | None = None,
        options: dict[str, Any] | None = None,
        *,
        use_active_peft: bool = False,
        response_format: str | dict[str, Any] | None = None,
    ) -> NativeResult:
        def fail(reason):
            return NativeResult(
                False, "", model, error=reason, peft_requested=use_active_peft
            )

        if model != MODEL:
            return fail("requested model unavailable")
        if response_format is not None:
            return fail("structured generation not supported")
        # Active PEFT is an optional preference in the current Central call.
        # It is explicitly not applied by this provider.
        if not isinstance(prompt, str) or not prompt.strip():
            return fail("invalid prompt")
        system = system or ""
        if not isinstance(system, str):
            return fail("invalid system")
        if any("<|" in v or "\x00" in v for v in (system, prompt)):
            return fail("prompt control tokens rejected")
        if len(system.encode("utf-8")) + len(prompt.encode("utf-8")) > 4096:
            return fail("native prompt byte budget exceeded")
        if options is not None and not isinstance(options, dict):
            return fail("invalid options")
        opts = options or {}
        if set(opts) - {
            "num_predict",
            "num_ctx",
            "num_thread",
            "num_gpu",
            "temperature",
        }:
            return fail("unsupported generation options")
        for k, v in {
            "num_ctx": 1024,
            "num_thread": 2,
            "num_gpu": 0,
            "temperature": 0,
        }.items():
            if k in opts and opts[k] != v:
                return fail("unsupported native resource or sampling option")
        limit = opts.get("num_predict", 64)
        if type(limit) is not int or not 1 <= limit <= 96:
            return fail("generation limit outside 1..96")
        if not self._lock.acquire(blocking=False):
            return fail("native model busy")
        try:
            t0 = time.monotonic_ns()
            raw = self._transport(system, prompt, limit)
            if not isinstance(raw, str) or len(raw.encode("utf-8")) > 65536:
                return fail("invalid native result size")
            result = json.loads(raw)
            if not isinstance(result, dict) or result.get("status") != "PASS":
                return fail("native transport reported failure")
            if result.get("model_sha256") != MODEL_SHA:
                return fail("native model identity mismatch")
            if (
                result.get("cpu_threads"),
                result.get("gpu_layers"),
                result.get("context"),
            ) != (2, 0, 1024):
                return fail("native runtime resource contract mismatch")
            answer = result.get("response")
            count = result.get("generated_tokens")
            input_count = result.get("prompt_tokens")
            if (
                not isinstance(answer, str)
                or not answer.strip()
                or type(count) is not int
                or not 1 <= count <= limit
                or type(input_count) is not int
                or not 1 <= input_count <= 512
            ):
                return fail("native response invalid")
            self._observed = True
            return NativeResult(
                True,
                answer,
                model,
                total_duration=time.monotonic_ns() - t0,
                prompt_eval_count=input_count,
                eval_count=count,
                peft_requested=use_active_peft,
                peft_applied=False,
            )
        except Exception as exc:  # noqa: BLE001 - foreign JNI boundary, fail closed
            return fail("native transport failure: " + type(exc).__name__)
        finally:
            self._lock.release()

    def embed(self, model, input_text, truncate=True, dimensions=None, *, role=None):
        """Opt-in semantic transport; never guess query vs document or truncate."""

        def fail(reason):
            return NativeEmbeddingResult(False, model, error=reason)

        if self._embedding_transport is None:
            return fail("native embeddings not implemented")
        if model != EMBEDDING_MODEL or role not in ("query", "document"):
            return fail("explicit embedding model and role required")
        if dimensions is not None and (
            type(dimensions) is not int or dimensions != EMBEDDING_DIM
        ):
            return fail("unsupported embedding dimensions")
        if type(truncate) is not bool:
            return fail("invalid truncation option")
        texts = [input_text] if isinstance(input_text, str) else input_text
        if not isinstance(texts, list) or not 1 <= len(texts) <= 8:
            return fail("invalid embedding batch")
        if any(
            not isinstance(value, str)
            or not value.strip()
            or "\\x00" in value
            or len(value.encode("utf-8", errors="replace")) > 512
            for value in texts
        ):
            return fail("invalid embedding input")
        if not self._lock.acquire(blocking=False):
            return fail("native model busy")
        try:
            vectors = []
            for value in texts:
                raw = self._embedding_transport(role, value)
                if not isinstance(raw, str) or len(raw.encode("utf-8")) > 65536:
                    return fail("invalid embedding result size")
                result = json.loads(raw)
                if (
                    not isinstance(result, dict)
                    or result.get("status") != "PASS"
                    or result.get("model_sha256") != EMBEDDING_SHA
                ):
                    return fail("native embedding identity not verified")
                vector = result.get("vector")
                if (
                    not isinstance(vector, list)
                    or len(vector) != EMBEDDING_DIM
                    or any(
                        type(x) not in (int, float) or not math.isfinite(x)
                        for x in vector
                    )
                    or abs(math.hypot(*vector) - 1.0) > 0.001
                ):
                    return fail("invalid normalized embedding")
                vectors.append([float(x) for x in vector])
            self._embedding_observed = True
            return NativeEmbeddingResult(True, model, vectors, error=None)
        except Exception as exc:  # noqa: BLE001 - foreign JNI boundary, fail closed
            return fail("native embedding transport failure: " + type(exc).__name__)
        finally:
            self._lock.release()

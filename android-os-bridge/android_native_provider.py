"""Adapter for an injected native Android inference transport.
No HTTP, subprocess, Ollama, implicit fallback, or memory writes.
The caller owns lifecycle. Android laboratory supplies a JNI transport.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from threading import Lock
from typing import Any

from .model_provider import ModelProvider

MODEL = "qwen2.5:0.5b"
PROVIDER = "llama.cpp-android-jni"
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
    error: str = "native embeddings not implemented"

    @property
    def dimensions(self):
        return 0

    def to_dict(self, include_vectors=False):
        result = asdict(self)
        result["dimensions"] = self.dimensions
        if not include_vectors:
            result.pop("embeddings")
        return result


class AndroidNativeProvider(ModelProvider):
    provider = PROVIDER

    def __init__(self, transport: Callable[[str, str, int], str]):
        if not callable(transport):
            raise TypeError("native transport required")
        self._transport = transport
        self._lock = Lock()
        self._observed = False

    def health(self) -> dict[str, Any]:
        return {
            "ok": self._observed,
            "provider": self.provider,
            "model": MODEL,
            "native_generation_observed": self._observed,
            "execution_policy": "cpu_only",
            "accelerator_admitted": False,
            "embeddings_supported": False,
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
            if k in opts and (
                isinstance(opts[k], bool)
                or opts[k] != v
                or (k != "temperature" and type(opts[k]) is not int)
            ):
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
            threads = result.get("cpu_threads")
            adaptive = result.get("cpu_policy") == "adaptive_v147"
            if (
                type(threads) is not int
                or not 1 <= threads <= 4
                or (not adaptive and threads != 2)
                or ("num_thread" in opts and threads != opts["num_thread"])
                or type(result.get("gpu_layers")) is not int
                or result["gpu_layers"] != 0
                or type(result.get("context")) is not int
                or result["context"] != 1024
                or result.get("execution_backend", "cpu") != "cpu"
                or result.get("offload_observed", False) is not False
            ):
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

    def embed(self, model, input_text, truncate=True, dimensions=None):
        return NativeEmbeddingResult(False, model)

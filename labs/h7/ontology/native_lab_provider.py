"""Lab-only ModelProvider for a pinned native CPU generation fixture."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

from hybrid_reasoning import parse_tokens

from triade.models.ollama_client import EmbeddingResult, ModelResult

MODEL_NAME = "stories260K-lab"
MODEL_SHA256 = "047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b"


class NativeLabProvider:
    """An explicit diagnostic provider, never registered in the runtime factory."""

    provider = "native-gguf-lab"

    def __init__(self, worker: Path, model_file: Path, worker_sha256: str) -> None:
        self.worker = worker.resolve(strict=True)
        self.model_file = model_file.resolve(strict=True)
        self.worker_sha256 = worker_sha256
        self.attempts: list[dict[str, Any]] = []

    def _verified(self) -> bool:
        for path, digest, cap in (
            (self.worker, self.worker_sha256, 128 * 1024 * 1024),
            (self.model_file, MODEL_SHA256, 4 * 1024 * 1024),
        ):
            if not path.is_file() or not 0 < path.stat().st_size <= cap:
                return False
            with path.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                    return False
        return True

    def generate(
        self,
        model: str,
        prompt: str,
        system: str | None = None,
        options: dict[str, Any] | None = None,
        *,
        use_active_peft: bool = False,
        response_format: str | dict[str, Any] | None = None,
    ) -> ModelResult:
        wire = f"{system}\n\n{prompt}" if system else prompt
        record: dict[str, Any] = {
            "model": model,
            "prompt_bytes": len(wire.encode("utf-8")),
            "prompt_sha256": hashlib.sha256(wire.encode("utf-8")).hexdigest(),
            "worker_called": False,
        }
        self.attempts.append(record)

        def fail(reason: str) -> ModelResult:
            record["status"] = reason
            return ModelResult(
                ok=False, text="", model=model, provider=self.provider, error=reason
            )

        if model != MODEL_NAME:
            return fail("unknown_model")
        if response_format is not None or use_active_peft or options:
            return fail("unsupported_contract")
        if not 1 <= record["prompt_bytes"] <= 512 or "\x00" in wire:
            return fail("prompt_bounds")
        try:
            if not self._verified():
                return fail("artifact_digest_mismatch")
            record["worker_called"] = True
            output = subprocess.run(
                [str(self.worker), str(self.model_file), wire, "16"],
                capture_output=True,
                check=True,
                timeout=20,
            )
            tokens, text = parse_tokens(output.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return fail("native_generation_failed")
        record["status"] = "generated_unverified"
        record["tokens"] = len(tokens)
        return ModelResult(
            ok=True,
            text=text,
            model=model,
            provider=self.provider,
            eval_count=len(tokens),
        )

    def embed(
        self,
        model: str,
        input_text: str | list[str],
        truncate: bool = True,
        dimensions: int | None = None,
    ) -> EmbeddingResult:
        return EmbeddingResult(
            ok=False, model=model, provider=self.provider, error="embedding_unsupported"
        )

    def health(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "scope": "lab",
            "production": False,
            "runtime_verified": False,
            "physical_gpu": False,
        }

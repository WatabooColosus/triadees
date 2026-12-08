"""Ollama adapter with safe fallback for Tríade."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from triade.models.model_router import ModelRouter
from triade.runtime.inference_authority import inference_turn


@dataclass(slots=True)
class ModelResult:
    ok: bool
    text: str
    model: str
    provider: str = "ollama"
    error: str | None = None
    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "text": self.text,
            "model": self.model,
            "provider": self.provider,
            "error": self.error,
            "total_duration": self.total_duration,
            "load_duration": self.load_duration,
            "prompt_eval_count": self.prompt_eval_count,
            "eval_count": self.eval_count,
        }


@dataclass(slots=True)
class EmbeddingResult:
    """Resultado trazable de una petición de embeddings a Ollama."""

    ok: bool
    model: str
    embeddings: list[list[float]] = field(default_factory=list)
    provider: str = "ollama"
    error: str | None = None
    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_count: int | None = None

    @property
    def dimensions(self) -> int:
        return len(self.embeddings[0]) if self.embeddings else 0

    def to_dict(self, include_vectors: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": self.ok,
            "model": self.model,
            "provider": self.provider,
            "error": self.error,
            "count": len(self.embeddings),
            "dimensions": self.dimensions,
            "total_duration": self.total_duration,
            "load_duration": self.load_duration,
            "prompt_eval_count": self.prompt_eval_count,
        }
        if include_vectors:
            payload["embeddings"] = self.embeddings
        return payload


class OllamaClient:
    """Minimal HTTP client for local Ollama.

    Uses the local Ollama REST API. If Ollama is unavailable, the caller can
    keep using template fallback without failing the run.
    """

    provider: str = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        timeout: int = 60,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.event_callback = event_callback
        # `os.getenv` con defecto devuelve `str`, pero `db_path` puede ser
        # `None` y mypy no puede concluir que el `or` lo resuelve siempre. Se
        # resuelve antes, que además deja explícito el orden de precedencia.
        ruta = db_path or os.getenv("TRIADE_DB_PATH") or "triade/memory/triade.db"
        self.db_path = Path(ruta)

    def _adaptive_residency_reason(self) -> str | None:
        """Observe local rest; never issue a separate model unload request."""
        if os.getenv("TRIADE_ADAPTIVE_MODEL_RESIDENCY", "0").strip().lower() not in {
            "1",
            "true",
            "yes",
            "on",
        }:
            return None
        from urllib.parse import urlsplit

        from triade.runtime.rest_observation import read_worker_rest

        if urlsplit(self.base_url).hostname not in {"127.0.0.1", "::1", "localhost"}:
            return None
        sample = read_worker_rest(self.db_path)
        if sample.get("status") in {"observed", "review_due"} and sample.get(
            "state"
        ) in {"critical", "degraded", "observe_only", "recovering"}:
            return "metabolic_rest"
        return None

    def _observe(self, payload: dict[str, Any]) -> None:
        """Notifica metadatos seguros; observar nunca puede romper la inferencia."""
        if self.event_callback is None:
            return
        try:
            self.event_callback(payload)
        except Exception:  # noqa: BLE001  # callback de observabilidad aislado
            return

    def residency_snapshot(self) -> dict[str, Any]:
        """Read provider residency without loading or unloading any model."""
        from urllib.parse import urlsplit

        unknown: dict[str, Any] = {
            "status": "unavailable",
            "loaded_models": None,
            "loaded_count": None,
            "reported_size_bytes": None,
            "reported_vram_bytes": None,
            "active_inference_verified": False,
            "ram_released_verified": False,
        }
        try:
            if urlsplit(self.base_url).hostname not in {
                "127.0.0.1",
                "::1",
                "localhost",
            }:
                return {**unknown, "status": "unsupported_remote"}
            request = urllib.request.Request(
                f"{self.base_url}/api/ps", method="GET"
            )
            with urllib.request.urlopen(request, timeout=2) as response:
                parsed = json.loads(response.read().decode("utf-8"))
            rows = parsed.get("models")
            if not isinstance(rows, list) or len(rows) > 128:
                return unknown
            models: list[dict[str, Any]] = []
            for row in rows:
                name = row.get("name") or row.get("model")
                size = row.get("size")
                vram = row.get("size_vram")
                if (
                    not isinstance(name, str)
                    or not name.strip()
                    or type(size) is not int
                    or type(vram) is not int
                    or not 0 <= vram <= size
                ):
                    return unknown
                models.append(
                    {
                        "name": name,
                        "reported_size_bytes": size,
                        "reported_vram_bytes": vram,
                        "expires_at": row.get("expires_at"),
                    }
                )
            return {
                **unknown,
                "status": "observed",
                "observed_at_epoch": time.time(),
                "loaded_models": models,
                "loaded_count": len(models),
                "reported_size_bytes": sum(
                    model["reported_size_bytes"] for model in models
                ),
                "reported_vram_bytes": sum(
                    model["reported_vram_bytes"] for model in models
                ),
            }
        except (
            OSError,
            ValueError,
            TypeError,
            AttributeError,
            ImportError,
        ):
            return unknown

    def _device_report(self, model: str) -> dict[str, Any]:
        """Lee /api/ps después de trabajo real; no carga ni mantiene modelos."""
        if self.event_callback is None:
            return {"device_reported": "unknown", "size_vram": None}
        request = urllib.request.Request(f"{self.base_url}/api/ps", method="GET")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                parsed = json.loads(response.read().decode("utf-8"))
            for loaded in parsed.get("models", []):
                if str(loaded.get("name") or loaded.get("model") or "") == model:
                    size_vram = int(loaded.get("size_vram") or 0)
                    return {
                        "device_reported": "gpu" if size_vram > 0 else "cpu",
                        "size_vram": size_vram,
                    }
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
            AttributeError,
            TypeError,
            ValueError,
        ):
            pass
        return {"device_reported": "unknown", "size_vram": None}

    @contextmanager
    def _inference_turn(self) -> Iterator[bool]:
        from urllib.parse import urlsplit

        if (
            os.getenv("TRIADE_SERIAL_INFERENCE", "0").strip().lower()
            in {"1", "true", "yes", "on"}
            and urlsplit(self.base_url).hostname in {"127.0.0.1", "::1", "localhost"}
        ):
            with inference_turn(self.db_path) as acquired:
                yield acquired
        else:
            yield True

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
        """Request a cooperative inference turn before generating."""
        with self._inference_turn() as acquired:
            if not acquired:
                return ModelResult(
                    ok=False, text="", model=model, error="inference_turn_unavailable"
                )
            return self._generate_admitted(
                model,
                prompt,
                system=system,
                options=options,
                use_active_peft=use_active_peft,
                response_format=response_format,
            )

    def _generate_admitted(
        self,
        model: str,
        prompt: str,
        system: str | None = None,
        options: dict[str, Any] | None = None,
        *,
        use_active_peft: bool = False,
        response_format: str | dict[str, Any] | None = None,
    ) -> ModelResult:
        """Genera texto. `options` viaja tal cual al campo `options` de Ollama.

        Sirve para fijar `temperature`, `seed` o `top_p` cuando una evaluación
        necesita ser reproducible. Sin `options` el comportamiento no cambia:
        se omite el campo y Ollama aplica sus propios valores por defecto, que
        es lo que hacían todas las llamadas existentes.
        """
        if use_active_peft and response_format is not None:
            raise ValueError("structured_output_not_supported_by_peft")
        if use_active_peft:
            peft_result = self._generate_with_active_peft(
                model, prompt, system=system, options=options
            )
            if peft_result is not None:
                return peft_result

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
        }
        # En equipos de 8 GB el modelo residente compite con Windows y la
        # interfaz. El modo explícito evita retenerlo cinco minutos entre
        # llamadas y limita el contexto sin cambiar el comportamiento normal.
        if os.getenv("TRIADE_LOW_RESOURCE_MODE", "0").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }:
            payload["keep_alive"] = 0
            low_resource_options = dict(options or {})
            low_resource_options.setdefault("num_ctx", 2048)
            payload["options"] = low_resource_options
        elif options:
            payload["options"] = dict(options)
        residency_reason = (
            "low_resource_profile"
            if "keep_alive" in payload
            else self._adaptive_residency_reason()
        )
        if residency_reason is not None:
            payload["keep_alive"] = 0
        if system:
            payload["system"] = system
        if response_format is not None:
            payload["format"] = response_format

        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
                parsed = json.loads(body)
                result = ModelResult(
                    ok=True,
                    text=str(parsed.get("response", "")).strip(),
                    model=str(parsed.get("model") or model),
                    total_duration=parsed.get("total_duration"),
                    load_duration=parsed.get("load_duration"),
                    prompt_eval_count=parsed.get("prompt_eval_count"),
                    eval_count=parsed.get("eval_count"),
                )
                self._observe(
                    {
                        "operation": "generate",
                        "endpoint": f"{self.base_url}/api/generate",
                        "requested_model": model,
                        "model_used": result.model,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        "total_duration": result.total_duration,
                        "load_duration": result.load_duration,
                        "prompt_eval_count": result.prompt_eval_count,
                        "eval_count": result.eval_count,
                        "ok": True,
                        "residency_policy": residency_reason or "provider_default",
                        "keep_alive_requested": payload.get("keep_alive"),
                        **self._device_report(result.model),
                    }
                )
                return result
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
            ImportError,
        ) as exc:
            result = ModelResult(
                ok=False,
                text="",
                model=model,
                error=str(exc),
            )
            self._observe(
                {
                    "operation": "generate",
                    "endpoint": f"{self.base_url}/api/generate",
                    "requested_model": model,
                    "model_used": model,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "ok": False,
                    "error": str(exc),
                }
            )
            return result

    def _generate_with_active_peft(
        self,
        model: str,
        prompt: str,
        *,
        system: str | None,
        options: dict[str, Any] | None,
    ) -> ModelResult | None:
        """Sirve el slot PEFT canónico sólo para llamadas que lo solicitan.

        Central opta explícitamente por este camino; Hipotálamo y embeddings no
        cambian de modelo por accidente. Si el slot no está activo se devuelve
        ``None`` y la llamada continúa por Ollama como siempre. Si el adaptador
        activo falla, también hay fallback a Ollama y el fallo queda registrado
        por ``PeftCanaryServer``.
        """
        try:
            from triade.db import sqlite3
            from triade.training.serving_governance import normalize_model_id

            if not self.db_path.is_file():
                return None
            with sqlite3.connect(self.db_path) as conn:
                tables = {
                    str(row[0])
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND "
                        "name IN ('governed_peft_active_slot','governed_peft_versions')"
                    )
                }
                if len(tables) != 2:
                    return None
                row = conn.execute(
                    """SELECT v.version_id,v.adapter_path,v.base_model
                    FROM governed_peft_active_slot s
                    JOIN governed_peft_versions v ON v.version_id=s.version_id
                    WHERE s.slot='production' AND v.status='active'"""
                ).fetchone()
            if row is None or normalize_model_id(
                str(row[2] or "")
            ) != normalize_model_id(model):
                return None

            from triade.training.peft_canary import PeftCanaryServer

            adapter_path = str(row[1])
            generation = PeftCanaryServer(
                self.db_path, Path(adapter_path).parent
            ).generate(
                adapter_path,
                prompt,
                system=system,
                options=options,
                max_new_tokens=int((options or {}).get("num_predict") or 128),
                event="production_generation",
            )
            if (
                generation.get("status") != "completed"
                or not str(generation.get("response") or "").strip()
            ):
                self._observe(
                    {
                        "operation": "generate",
                        "endpoint": "local://peft",
                        "requested_model": model,
                        "model_used": f"peft:{row[0]}",
                        "ok": False,
                        "error": str(generation.get("error") or "empty_peft_response"),
                        "fallback": "ollama",
                    }
                )
                return None
            result = ModelResult(
                ok=True,
                text=str(generation["response"]).strip(),
                model=f"peft:{row[0]}",
                provider="peft-local",
                total_duration=int(
                    float(generation.get("latency_ms") or 0) * 1_000_000
                ),
            )
            self._observe(
                {
                    "operation": "generate",
                    "endpoint": "local://peft",
                    "requested_model": model,
                    "model_used": result.model,
                    "duration_ms": generation.get("latency_ms"),
                    "ok": True,
                    "device_reported": "gpu",
                    "adapter_path": adapter_path,
                }
            )
            return result
        except (
            OSError,
            ImportError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            self._observe(
                {
                    "operation": "generate",
                    "endpoint": "local://peft",
                    "requested_model": model,
                    "ok": False,
                    "error": str(exc),
                    "fallback": "ollama",
                }
            )
            return None

    def embed(
        self,
        model: str,
        input_text: str | list[str],
        truncate: bool = True,
        dimensions: int | None = None,
    ) -> EmbeddingResult:
        """Request the same cooperative turn as generative inference."""
        with self._inference_turn() as acquired:
            if not acquired:
                return EmbeddingResult(
                    ok=False, model=model, error="inference_turn_unavailable"
                )
            return self._embed_admitted(model, input_text, truncate, dimensions)

    def _embed_admitted(
        self,
        model: str,
        input_text: str | list[str],
        truncate: bool = True,
        dimensions: int | None = None,
    ) -> EmbeddingResult:
        """Genera embeddings mediante el endpoint local POST /api/embed."""
        if not model.strip():
            return EmbeddingResult(
                ok=False,
                model=model,
                error="Debe especificarse el modelo de embedding.",
            )
        if isinstance(input_text, str):
            if not input_text.strip():
                return EmbeddingResult(
                    ok=False,
                    model=model,
                    error="El texto para embedding no puede estar vacío.",
                )
        elif not input_text or not all(str(item).strip() for item in input_text):
            return EmbeddingResult(
                ok=False,
                model=model,
                error="Los textos para embedding no pueden estar vacíos.",
            )

        payload: dict[str, Any] = {
            "model": model.strip(),
            "input": input_text,
            "truncate": truncate,
        }
        # Embeddings are bursty in the 8 GB profile.  Do not leave the
        # embedding model resident in Ollama after each request; otherwise a
        # single `nomic-embed-text` load can push the host into cooldown.
        if os.getenv("TRIADE_LOW_RESOURCE_MODE", "0").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }:
            payload["keep_alive"] = 0
        residency_reason = (
            "low_resource_profile"
            if "keep_alive" in payload
            else self._adaptive_residency_reason()
        )
        if residency_reason is not None:
            payload["keep_alive"] = 0
        if dimensions is not None:
            payload["dimensions"] = dimensions
        request = urllib.request.Request(
            f"{self.base_url}/api/embed",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                parsed = json.loads(response.read().decode("utf-8"))
                vectors = parsed.get("embeddings", [])
                if (
                    not isinstance(vectors, list)
                    or not vectors
                    or not all(
                        isinstance(vector, list) and vector for vector in vectors
                    )
                ):
                    return EmbeddingResult(
                        ok=False,
                        model=model.strip(),
                        error="Ollama no retornó embeddings válidos.",
                    )
                embeddings = [[float(value) for value in vector] for vector in vectors]
                result = EmbeddingResult(
                    ok=True,
                    model=str(parsed.get("model", model.strip())),
                    embeddings=embeddings,
                    total_duration=parsed.get("total_duration"),
                    load_duration=parsed.get("load_duration"),
                    prompt_eval_count=parsed.get("prompt_eval_count"),
                )
                self._observe(
                    {
                        "operation": "embed",
                        "endpoint": f"{self.base_url}/api/embed",
                        "requested_model": model.strip(),
                        "model_used": result.model,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        "total_duration": result.total_duration,
                        "load_duration": result.load_duration,
                        "prompt_eval_count": result.prompt_eval_count,
                        "embedding_count": len(result.embeddings),
                        "dimensions": result.dimensions,
                        "ok": True,
                        "residency_policy": residency_reason or "provider_default",
                        "keep_alive_requested": payload.get("keep_alive"),
                        **self._device_report(result.model),
                    }
                )
                return result
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
            ImportError,
            TypeError,
            ValueError,
        ) as exc:
            result = EmbeddingResult(ok=False, model=model.strip(), error=str(exc))
            self._observe(
                {
                    "operation": "embed",
                    "endpoint": f"{self.base_url}/api/embed",
                    "requested_model": model.strip(),
                    "model_used": model.strip(),
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "ok": False,
                    "error": str(exc),
                }
            )
            return result

    def health(self) -> dict[str, Any]:
        request = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                body = response.read().decode("utf-8")
                parsed = json.loads(body)
                models = [item.get("name") for item in parsed.get("models", [])]
                return {"ok": True, "base_url": self.base_url, "models": models}
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
            ImportError,
        ) as exc:
            return {
                "ok": False,
                "base_url": self.base_url,
                "models": [],
                "error": str(exc),
            }


def check_ollama_cognitive_health(
    base_url: str = "http://127.0.0.1:11434",
    timeout: int = 5,
) -> dict[str, Any]:
    """Diagnóstico de Ollama como motor cognitivo local."""

    client = OllamaClient(base_url=base_url, timeout=timeout)
    started = time.perf_counter()
    health = client.health()
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    models = [str(model) for model in health.get("models", []) if model]
    router = ModelRouter(available_models=models)

    reasoning = router.route("central")
    coding = router.route("coder")
    embedding = router.route("embedding")
    lightweight = router.route("fast", prefer_speed=True)
    selected_reasoning = reasoning.selected_model
    selected_coding = coding.selected_model
    selected_embedding = embedding.selected_model
    selected_lightweight = lightweight.selected_model
    if not models:
        fallback_model = os.getenv("TRIADE_LOW_RESOURCE_MODEL", "qwen2.5:1.5b")
        selected_reasoning = fallback_model
        selected_coding = fallback_model
        # Los embeddings siguen siendo opcionales y no se cuentan como el
        # modelo generativo residente del runtime low-resource.
        selected_embedding = "disabled:embedding-on-demand"
        selected_lightweight = fallback_model

    installed = set(models)
    reasoning_available = bool(health.get("ok")) and selected_reasoning in installed
    coder_available = bool(health.get("ok")) and selected_coding in installed
    embedding_available = bool(health.get("ok")) and selected_embedding in installed
    required_present = reasoning_available and embedding_available

    roles_by_model: dict[str, list[str]] = {}
    for role, decision in {
        "reasoning": selected_reasoning,
        "coding": selected_coding,
        "embedding": selected_embedding,
        "lightweight": selected_lightweight,
    }.items():
        roles_by_model.setdefault(decision, []).append(role)

    degraded_functions: list[str] = []
    if not health.get("ok"):
        degraded_functions = [
            "semantic_embedding",
            "neuron_nutrition",
            "learning_evaluation",
            "memory_diagnosis",
            "stable_consolidation",
        ]
    else:
        if not reasoning_available:
            degraded_functions.extend(
                [
                    "neuron_nutrition",
                    "learning_evaluation",
                    "memory_diagnosis",
                    "stable_consolidation",
                ]
            )
        if not embedding_available:
            degraded_functions.append("semantic_embedding")

    errors: list[str] = []
    if health.get("error"):
        errors.append(str(health["error"]))

    if not health.get("ok"):
        recommended_action = "Iniciar Ollama y confirmar que /api/tags responda."
    elif not embedding_available:
        recommended_action = "Mantener embeddings bajo demanda; instalar un modelo sólo si la memoria disponible lo permite."
    elif not reasoning_available:
        recommended_action = (
            "Instalar el modelo ligero configurado en TRIADE_LOW_RESOURCE_MODEL."
        )
    else:
        recommended_action = "Ollama listo como motor cognitivo local."

    return {
        "ok": bool(health.get("ok")),
        "base_url": health.get("base_url", base_url),
        "models_available": models,
        "models": models,
        "required_models_present": required_present,
        "embedding_model_available": embedding_available,
        "reasoning_model_available": reasoning_available,
        "coder_model_available": coder_available,
        "latency_ms": latency_ms,
        "errors": errors,
        "recommended_action": recommended_action,
        "selected_models": {
            "reasoning": selected_reasoning,
            "coding": selected_coding,
            "embeddings": selected_embedding,
            "lightweight": selected_lightweight,
        },
        "role_capabilities": roles_by_model,
        "degraded_functions": sorted(set(degraded_functions)),
        "mode": "full_local"
        if health.get("ok") and required_present
        else ("degraded_no_ollama" if not health.get("ok") else "partial_local"),
        "truth": "Sin Ollama, Tríade opera en observación/fallback; no consolida aprendizaje profundo automáticamente.",
    }

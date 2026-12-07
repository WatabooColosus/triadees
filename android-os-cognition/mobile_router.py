"""Original ModelRouter with the currently bundled Android inventory.

The native JNI guard remains the authority for RAM and thermal admission.
No desktop probes, network, download, or uninstalled model claims.
"""

import json
from typing import ClassVar

from triade.models.android_native_provider import MODEL, PROVIDER, AndroidNativeProvider

from triade.models.model_router import ModelRouter

EMBEDDING = "nomic-embed-text-v2-moe"


class MobileRouter(ModelRouter):
    DEFAULTS: ClassVar = {**ModelRouter.DEFAULTS, "embedding": [EMBEDDING]}

    def _measured_route(self, role):
        # Desktop routing files have not been certified on Android.
        return None


def inventory_router():
    return MobileRouter(available_models=[MODEL, EMBEDDING], provider=PROVIDER)


def shared_route():
    router = inventory_router()
    roles = ("hypothalamus", "central", "fast", "deep", "coder", "embedding")
    decisions = {role: router.route(role).to_dict() for role in roles}
    selected = decisions["central"]["selected_model"]
    if selected != MODEL or decisions["hypothalamus"]["selected_model"] != selected:
        raise RuntimeError("shared Android model unavailable")
    return decisions


def probe(cache, transport):
    from mobile_cycle import run_slice

    calls = []

    def generate(system, prompt, limit):
        raw = str(transport.generate(system, prompt, limit))
        calls.append(json.loads(raw))
        return raw

    result = run_slice(
        cache,
        "Analiza por qué el cielo es azul.",
        AndroidNativeProvider(generate),
        model_hypothalamus=True,
    )
    evidence = result.get("hypothalamus_model_result", {})
    ok = (
        result.get("status") == "ok"
        and result.get("trace_integrity") == "verified"
        and evidence.get("ok") is True
        and len(calls) == 2
        and all(call.get("status") == "PASS" for call in calls)
        and calls[0].get("model_sha256") == calls[1].get("model_sha256")
    )
    return json.dumps(
        {
            "status": "PASS" if ok else "BLOCKED",
            "scope": "shared_model_two_sequential_roles",
            "calls": len(calls),
            "hypothalamus": evidence,
            "central_trace": result.get("trace_integrity"),
            "routes": shared_route(),
            "specialized_models_installed": False,
            "external_search_enabled": False,
        },
        ensure_ascii=False,
    )


def probe_unified_provider(transport):
    """CI-only synthetic native sequence; no history or production activation."""
    from triade.models.android_native_provider import EMBEDDING_MODEL

    calls = []

    def generate(system, prompt, limit):
        raw = str(transport.generate(system, prompt, limit))
        calls.append("qwen")
        return raw

    def embed(role, text):
        raw = str(transport.nomicVector(role, text))
        calls.append("nomic:" + role)
        return raw

    provider = AndroidNativeProvider(generate, embedding_transport=embed)
    initial = provider.health()
    if initial["native_generation_observed"] or initial["native_embedding_observed"]:
        raise RuntimeError("unexpected initial observation")
    if provider.embed(EMBEDDING_MODEL, "agua").ok or calls:
        raise RuntimeError("implicit embedding role admitted")
    first = provider.generate(
        MODEL,
        "Responde con una palabra: agua.",
        system="Responde en español de forma breve.",
        options={"num_predict": 16},
    )
    document = provider.embed(
        EMBEDDING_MODEL, "Las plantas necesitan agua.", role="document"
    )
    query = provider.embed(EMBEDDING_MODEL, "¿Qué necesitan las plantas?", role="query")
    last = provider.generate(
        MODEL,
        "Responde con una palabra: luz.",
        system="Responde en español de forma breve.",
        options={"num_predict": 16},
    )
    health = provider.health()
    expected = ["qwen", "nomic:document", "nomic:query", "qwen"]
    if (
        not first.ok
        or not document.ok
        or not query.ok
        or not last.ok
        or document.dimensions != 768
        or query.dimensions != 768
        or calls != expected
        or not health["native_generation_observed"]
        or not health["native_embedding_observed"]
    ):
        errors = [first.error, document.error, query.error, last.error]
        raise RuntimeError(f"unified native sequence failed: {calls}; errors={errors}")
    return json.dumps(
        {
            "status": "PASS",
            "calls": calls,
            "dimensions": 768,
            "implicit_role_denied": True,
            "production_activated": False,
            "cross_process_contention_tested": False,
        }
    )

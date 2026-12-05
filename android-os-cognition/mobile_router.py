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

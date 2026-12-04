"""Device entrypoint. Nonpersistent and explicit about limited cognitive scope."""

import json

from mobile_cycle import run_slice
from triade.models.android_native_provider import AndroidNativeProvider


def run(root, text, transport):
    observed = []

    def generate(system, prompt, limit):
        raw = str(transport.generate(system, prompt, limit))
        observed.append(json.loads(raw))
        return raw

    before = int(transport.getCalls())
    result = run_slice(root, text, AndroidNativeProvider(generate))
    calls = int(transport.getCalls()) - before
    result["native_calls"] = calls
    if result["status"] == "ok":
        if calls != 1 or len(observed) != 1:
            raise RuntimeError("native call evidence mismatch")
        result["generated_tokens"] = observed[0]["generated_tokens"]
        result["prompt_tokens"] = observed[0]["prompt_tokens"]
    return json.dumps(result, ensure_ascii=False)


def probe(root, transport):
    before = int(transport.getCalls())
    policy = json.loads(run(root, "¿Quién eres?", transport))
    assert policy["status"] == "policy"
    assert int(transport.getCalls()) == before
    result = json.loads(run(root, "Analiza por qué el cielo es azul.", transport))
    assert result["status"] == "ok", result
    assert result["intent"] == "analyze"
    assert result["trace_integrity"] == "verified"
    assert result["generated_tokens"] > 0
    assert result["native_calls"] == 1
    assert result["memory_persisted"] is False
    assert result["runner_connected"] is False
    result["probe"] = "PASS"
    return json.dumps(result, ensure_ascii=False)

"""On-device bridge acceptance probe; no conversation or cognitive writes."""

import json

from triade.models.android_native_provider import MODEL, AndroidNativeProvider


def probe(transport):
    calls_before = int(transport.getCalls())
    provider = AndroidNativeProvider(
        lambda system, prompt, max_tokens: str(
            transport.generate(system, prompt, max_tokens)
        )
    )
    try:
        assert not provider.health()["ok"]
        rejected = provider.generate("unavailable", "test")
        assert not rejected.ok
        assert int(transport.getCalls()) == calls_before
        result = provider.generate(
            MODEL,
            "Complete: seven plus five equals",
            "Answer with a short phrase in English.",
            {"num_predict": 16},
        )
        assert result.ok, result.error
        assert result.eval_count > 0
        assert result.prompt_eval_count > 0
        assert int(transport.getCalls()) - calls_before == 1
        assert provider.health()["native_generation_observed"]
        assert not provider.embed(MODEL, "test").ok
        assert int(transport.getCalls()) - calls_before == 1
        return json.dumps(
            {
                "status": "PASS",
                "provider": result.provider,
                "generated_tokens": result.eval_count,
                "prompt_tokens": result.prompt_eval_count,
                "native_calls": 1,
                "response": result.text,
                "runner_connected": False,
                "memory_written": False,
                "scope": "provider transport only",
            },
            ensure_ascii=False,
        )
    except (AssertionError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        return json.dumps(
            {
                "status": "BLOCKED",
                "error": type(exc).__name__ + ": " + str(exc),
                "native_calls": int(transport.getCalls()) - calls_before,
            },
            ensure_ascii=False,
        )

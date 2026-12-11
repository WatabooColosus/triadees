"""Capture only the bounded synthetic native transport evidence."""

import json


class Capture:
    def __init__(self, host):
        self.host = host
        self.call = None

    def __getattr__(self, name):
        return getattr(self.host, name)

    def generate(self, system, prompt, limit):
        if self.call is not None:
            raise ValueError("transfer generation budget")
        raw = str(self.host.generate(system, prompt, limit))
        if len(raw.encode("utf-8")) > 65536:
            raise ValueError("native result budget")
        native = json.loads(raw)
        self.call = {
            key: native[key]
            for key in (
                "status",
                "model_sha256",
                "cpu_threads",
                "gpu_layers",
                "context",
                "generated_tokens",
                "prompt_tokens",
            )
        }
        for key in ("execution_backend", "offload_observed"):
            if key in native:
                self.call[key] = native[key]
        self.call.update(role="educator", synthetic_answer=native["response"])
        return raw

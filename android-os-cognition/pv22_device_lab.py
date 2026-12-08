"""Debug instrumentation bridge; no app route calls this entrypoint."""

import json

from mobile_cycle import run_slice


def probe(root, text):
    return json.dumps(
        run_slice(root, text, None, experimental_exact_route=True),
        ensure_ascii=False,
    )

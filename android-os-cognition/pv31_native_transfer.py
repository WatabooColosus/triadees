"""One transfer measurement under the existing native metabolic authority."""

import json

from pv31_native_education import probe
from pv31_transfer_evaluation import CASES, manifest


def step_json(host, index):
    if type(index) is not int or not 0 <= index < len(CASES):
        raise ValueError("invalid transfer index")
    result = json.loads(probe(host, CASES[index][0], "unassisted_repeat"))
    return json.dumps(
        {
            **result,
            "transfer_index": index,
            "transfer_manifest_sha256": manifest()["manifest_sha256"],
        },
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

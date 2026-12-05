"""Host-only evidence: real model retrieval via a loopback laboratory server."""

import hashlib
import json
import math
import tempfile
import time
import urllib.request
from pathlib import Path

from semantic_index import SemanticIndex

MODEL = json.loads(Path(__file__).with_name("model.json").read_text())
BASE = "http://127.0.0.1:18761"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def embed(text):
    payload = json.dumps({"input": text, "model": "nomic-lab"}).encode()
    req = urllib.request.Request(
        BASE + "/v1/embeddings",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with OPENER.open(req, timeout=90) as response:
        vector = json.load(response)["data"][0]["embedding"]
    if len(vector) != MODEL["dimension"] or not all(map(math.isfinite, vector)):
        raise RuntimeError("Invalid real embedding")
    if math.hypot(*vector) <= 0:
        raise RuntimeError("Zero embedding")
    return vector


def main():
    for _ in range(120):
        try:
            with OPENER.open(BASE + "/health", timeout=2) as response:
                if response.status == 200:
                    break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Local server did not become ready")
    samples = {
        "battery": "La batería del dispositivo se descarga al usar la pantalla.",
        "plants": "Las plantas necesitan agua y luz solar para crecer.",
        "music": "La guitarra y el piano son instrumentos musicales.",
    }
    cases = [
        ("¿Por qué se agota la carga de mi tableta?", "battery"),
        ("¿Qué requieren los vegetales para desarrollarse?", "plants"),
        ("¿Con qué instrumentos puedo interpretar una melodía?", "music"),
    ]
    results = []
    with tempfile.TemporaryDirectory() as root:
        index = SemanticIndex(root)
        for source, text in samples.items():
            index.store(
                "lab",
                source,
                MODEL["sha256"],
                hashlib.sha256(text.encode()).hexdigest(),
                embed("search_document: " + text),
            )
        for text, expected in cases:
            start = time.monotonic()
            vector = embed("search_query: " + text)
            ranked = index.recall("lab", MODEL["sha256"], vector)
            results.append(
                {
                    "expected": expected,
                    "ranked": ranked,
                    "elapsed_ms": round((time.monotonic() - start) * 1000),
                    "pass": ranked[0]["source"] == expected,
                }
            )
    passed = all(case["pass"] for case in results)
    evidence = {"scope": "host CPU, not Android", "passed": passed, "cases": results}
    Path("nomic-host-evidence.json").write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

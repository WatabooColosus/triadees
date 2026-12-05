"""Offline comparison on a fixed synthetic Spanish corpus; never a production gate."""

import json
import math
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = json.loads((HERE / "comparison-models.json").read_text())
CORPUS = json.loads((HERE / "comparison-corpus.json").read_text())
BASE = "http://127.0.0.1:18761"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def vector(text, dimension):
    request = urllib.request.Request(
        BASE + "/v1/embeddings",
        data=json.dumps({"input": text, "model": "lab"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with OPENER.open(request, timeout=90) as response:
        values = json.load(response)["data"][0]["embedding"]
    if len(values) != dimension or not all(map(math.isfinite, values)):
        raise RuntimeError("Invalid vector")
    norm = math.hypot(*values)
    if norm <= 0 or not math.isfinite(norm):
        raise RuntimeError("Invalid norm")
    return [x / norm for x in values]


def evaluate(model, group):
    docs = {
        key: vector(model["document"] + text, model["dimension"])
        for key, text in group["documents"].items()
    }
    rows = []
    for query, target in group["queries"]:
        start = time.monotonic()
        q = vector(model["query"] + query, model["dimension"])
        scores = {
            key: math.fsum(a * b for a, b in zip(q, v)) for key, v in docs.items()
        }
        ranking = sorted(scores, key=lambda key: (-scores[key], key))
        rank = ranking.index(target) + 1
        rows.append(
            {
                "query": query,
                "expected": target,
                "rank": rank,
                "top": ranking[:3],
                "scores": scores,
                "ms": round((time.monotonic() - start) * 1000),
            }
        )
    return {
        "top1": sum(row["rank"] == 1 for row in rows) / len(rows),
        "mrr": sum(1 / row["rank"] for row in rows) / len(rows),
        "cases": rows,
    }


def main():
    model = next(m for m in MODELS if m["id"] == sys.argv[1])
    executable, weights = sys.argv[2:4]
    evidence = {"model": model, "scope": "host CPU only", "status": "BLOCKED"}
    log_path = Path("comparison-server.log")
    with log_path.open("w") as log:
        server = subprocess.Popen(
            [
                executable,
                "-m",
                weights,
                "--embeddings",
                "--pooling",
                "mean",
                "--host",
                "127.0.0.1",
                "--port",
                "18761",
                "-ngl",
                "0",
                "-t",
                "2",
                "-c",
                "1024",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(120):
                if server.poll() is not None:
                    raise RuntimeError("Server exited")
                try:
                    with OPENER.open(BASE + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(1)
            else:
                raise RuntimeError("Server not ready")
            evidence["groups"] = {
                name: evaluate(model, group) for name, group in CORPUS.items()
            }
            evidence["status"] = "MEASURED"
        except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError) as exc:
            evidence["error"] = str(exc)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            Path("comparison-evidence.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2)
            )
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    if evidence["status"] != "MEASURED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

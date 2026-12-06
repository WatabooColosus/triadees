"""Compare finite bounded baseline Crystal inputs to original v2 formulas."""

import itertools
import subprocess
import sys

from triade.core.contracts import MemoryPacket, SignalPacket
from triade.core.crystal import Crystal


def main():
    cases = list(
        itertools.product(
            ("low", "medium", "high", "critical"),
            ("low", "medium", "high"),
            (0.0, 0.1, 0.25, 0.39, 0.4, 0.5, 0.75, 1.0),
            (
                (),
                (0.0,),
                (0.25,),
                (0.5,),
                (0.75,),
                (1.0,),
                (-1.0, 2.0),
                (0.25, 0.5, 0.75),
            ),
        )
    )
    lines = [
        " ".join(map(str, (risk, urgency, confidence, *pv7)))
        for risk, urgency, confidence, pv7 in cases
    ]
    out = subprocess.run(
        [sys.argv[1]],
        input="\n".join(lines) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=60,
    )
    actual = out.stdout.splitlines()
    assert len(actual) == len(cases)
    for case, row in zip(cases, actual, strict=True):
        risk, urgency, confidence, pv7 = case
        signal = SignalPacket(
            "fixture",
            "conversation",
            "neutral",
            urgency,
            risk,
            dict(zip(map(str, range(len(pv7))), pv7)),
        )
        r = Crystal().regulate(signal, MemoryPacket("fixture", confidence=confidence))
        want = [
            r.ethics,
            r.depth,
            r.creativity,
            r.relation,
            r.pv7_score,
            r.stability,
            r.intensity,
            r.q_crystal,
            r.ethics_vector["s_rel"],
            r.ethics_vector["phi_memory"],
        ]
        got = list(map(float, row.split()))
        assert len(got) == len(want)
        assert all(abs(x - y) < 1e-9 for x, y in zip(got, want)), (case, want, got)
    print(f"RUST_CRYSTAL_BASELINE_PARITY_PASS cases={len(cases)}")


if __name__ == "__main__":
    main()

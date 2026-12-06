"""Compare original stateless no-mood Hypothalamus rules."""

import ast
import itertools
import subprocess
import sys
import tempfile
from pathlib import Path

from triade.core.contracts import InputPacket
from triade.core.hypothalamus import Hypothalamus


def main():
    cases = [
        " ".join(parts)
        for parts in itertools.product(
            ("hola", "crea", "revisa", "recuerda", "actualiza y audita", "MEMORIA"),
            ("ahora", "urgente", "rápido", "error", "falló", "mañana"),
            ("documento", "borrar", "contraseña", "token", "credencial", "eliminar"),
        )
    ]
    out = subprocess.run(
        [sys.argv[1]],
        input="\n".join(cases) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=60,
    )
    rows = out.stdout.splitlines()
    assert len(rows) == len(cases)
    intent_names = {
        "conversation": "Conversation",
        "analyze": "Analyze",
        "memory": "Memory",
        "build_or_update": "BuildOrUpdate",
    }
    with tempfile.TemporaryDirectory() as stage:
        h = Hypothalamus(db_path=str(Path(stage) / "fixture.sqlite3"))
        for question, row in zip(cases, rows, strict=True):
            s = h._analyze_rules(InputPacket(question), mood=None)
            intent, urgency, risk, values = row.split(" ", 3)
            assert intent == intent_names[s.intent], (question, row)
            assert urgency == s.urgency.capitalize(), (question, row)
            assert risk == s.risk.capitalize(), (question, row)
            assert ast.literal_eval(values) == list(s.pv7.values()), (question, row)
    print(f"RUST_HYPOTHALAMUS_RULE_PARITY_PASS cases={len(cases)}")


if __name__ == "__main__":
    main()

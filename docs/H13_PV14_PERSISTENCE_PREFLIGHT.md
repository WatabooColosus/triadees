# H13/A10.7 — persistence preflight and CI repair

Evidence: Python Tests run 47916768229 on f7d6cbc9: 3062 passed,
1 failed, 20 skipped (606.73 s). The failure was the actual process
restart regression: ModuleNotFoundError for triade.memory.semantic_governance.
That source file exists. tests/conftest.py changes cwd to a temporary
directory containing a partial triade/memory tree; Python's new process
does not inherit pytest's source import path. Explicitly place the exact
checkout root on the child sys.path, while retaining temporary cwd and
isolated SQLite database. Do not mock the actual subprocess or remove
the restart assertion. The diagnosis must be confirmed by CI.

Runtime Truth CI 47918645948 on b131e021 failed Ruff formatting in
curiosity_review.py; apply the exact reported one-line formatting.

PV-14 persistence: ViceVirtueState already provides init_db, save,
save_snapshot, load and get_history. Add a real child-process write and
parent-process recovery check for all 14 independent dimensions, run ID,
per-dimension decay rate and history. This tests the storage primitive,
not runtime persistence, user/session isolation or learning. Existing
save uses INSERT OR REPLACE and snapshots are separate transactions.
Do not claim immutability, atomic event history or integration with
Hypothalamus.vice_virtue. No production storage or formula is changed.

No native integration until #218 and #220 are certified.

# H14.3B — canonical SQLite gate and worker dependency review

Both full suites at 42e5f672 failed the same repository contract:
test_productive_code_uses_canonical_sqlite_contract identified a direct
stdlib sqlite3 import in triade/metabolism/budget_review.py.
Python 3.11 run 47933578995: 3158 passed, 1 failed, 20 skipped,
1 warning, 680.34 s. Python 3.12 run 47933578158: same failed test.
Replace with triade.db.sqlite3. Keep read-only URI, query_only and
closing scope. Add regression for canonical opened/closed counters and
the full connection lifecycle suite to focused CI. Existing tests not
removed; no changes to admission thresholds, schema or queue.

Worker/supervisor dependency audit: AutonomousTaskStore uses
EffectReceipt (Pydantic v2) and migration 009/012/013;
RuntimeProcessLock imports psutil; ResourceLedger uses resource,
optional psutil, configuration and migrations 009/018.
Do not substitute fake implementations or expose task dispatch until
these are available and verified in the actual mobile profile.
No worker implementation changed in this checkpoint. Priority is
closing the discovered regression and running existing H14.2/3A tests.
Full suites of 3313d2db still active at initial inspection. No native
APK, service or physical-device certification.

# H13/A11.2 — certification and recovery diagnostics

Python Tests 47919198087, commit 92c569dc: 3085 passed, 20 skipped,
1 warning in 593.10 s. This includes actual subprocess Qualia restart
and PV-14 persistence regression. It is not an Android certificate.
Runtime Truth CI 47921075894 (PR merge context) rejected C408 in
test_h13_prompt_profile.py. Replace the dict constructor with an
equivalent literal, preserving every test value and assertion.

Level8 recovery failure in job 146968931281 at f7d6cbc9: worker never
reached persisted checkpoint. Other matrix jobs did not reproduce this
failure. Inspecting run_level8_task_recovery.py shows a real two-process
crash/reclaim protocol with a 2-second lease and a 30-second checkpoint
deadline. No evidence yet identifies the cause. Add flushed stage and
exit-code diagnostics to the isolated probe only: queue open, claim,
effect commit, checkpoint publication, child exit, and supervisor state
on timeout. Keep all timeouts, kill window, recovery assertions, fencing
and idempotency checks unchanged. The diagnostics are not a bug fix.

The current convergence branch f7a55f9d still has active full test runs.
Prepare this commit separately; avoid cancelling them. The corrected
Ruff gate, convergence test, worker stability and Android integration
remain unverified. #218 and #220 stay open. No production code changes.

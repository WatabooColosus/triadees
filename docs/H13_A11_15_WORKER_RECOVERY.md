# H13/A11.15 — worker recovery regression

Full Python Tests 47926375303 (9035c7f5): 3097 passed, 1 failed,
20 skipped, 1 warning in 701.56 s. The failing case is
test_real_process_crash_recovers_committed_effect_and_fences_old_owner.
Captured stdout stops at "opening isolated queue"; supervisor_alive=True,
exitcode=None. The Python 3.12 full suite 47926375145 succeeded.
Hypothesis: default Linux fork from a long-lived multithreaded parent
inherits locked runtime state, possibly the SQLite metrics lock.
Not established by a stack trace. Use an explicit multiprocessing
spawn context for both supervisor and worker in the isolated recovery
harness. Preserve SIGTERM, deadlines, actual effect, lease fencing,
attempt count, and database integrity assertions. No production queue
change and no extra retry or timeout. Add the actual Level8 tests to
focused CI. Pending execution; focused pass alone will not establish
that the full-suite intermittent failure is resolved.

Native evidence remains negative: 48-call protocol returned regressed
despite improved explicit-rule accuracy. Original result preserved.
A distinct uncertainty-aware protocol must test new cases, keep raw
responses and avoid treating deterministic routing as weight learning.
No new native inference or promotion in this checkpoint.

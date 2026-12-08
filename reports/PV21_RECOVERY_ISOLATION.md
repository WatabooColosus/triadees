# PV21 recovery laboratory corrective candidate

Baseline: PV21.4 R3 069544f2db9d03284a7dd5efb15670e9b375880d, Tríade Tests run 48107522002,
job 147623408382. Real crash recovery test timed out before checkpoint 1.
Python 3.12 reported a multithreaded fork warning. This is a plausible
cause, not a confirmed root cause. Runtime Truth CI passed on the same
source. Change only the isolated recovery harness to use an explicit
spawn context for supervisor and worker. Fail early if the supervisor
exits before checkpoint. Preserve original timeout, kill, database,
idempotency, lease generation, receipt and fencing assertions.
No changes to production task scheduling or multiprocessing configuration.
Targeted repetitions and general regressions required; no waiver.

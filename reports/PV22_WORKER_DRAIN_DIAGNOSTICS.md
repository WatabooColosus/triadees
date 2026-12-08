# PV22 WorkerLoop drain diagnostics

PV21.5 run 48108875811, Python 3.12 job 147628066756, failed
test_worker_loop_once_runs_all_default_tasks: system_debt_scan was still
claimable. WorkerRunConfig defaults to a bounded 2-second, 20-claim drain;
a completed run does not itself prove a drained queue. Resource pressure
and saturated lanes are other plausible causes. No root cause established.
This experimental branch records the last drain's existing budget, elapsed
time, claim count, resource deferrals and saturation waits. The original
empty-queue assertion remains unchanged. Targeted CI records bounded
summary and queue counts even if the test fails. No change to scheduling,
admission, deadlines, status semantics, model or production release.
Derived from recovery spawn candidate a1abbbf0bc00f7819a586de77f195f8db3d507b2; not merged to Android.

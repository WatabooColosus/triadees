# M07.8 — Durable physiological diagnostic coordinator

Uses the adaptive planner, existing heartbeat writer and bounded Runner with
a new isolated SQLite decision journal. Real procfs uptime and Runner receipts
are recorded. No Android application thermal/battery adapter is wired into this
CLI: model actions are explicitly blocked, while the already bounded arithmetic
diagnostic is independently authorized. Never pretend that a diagnostic is
model execution.

Three processes test commit boundaries: interrupt after Runner has committed
42 but before journal verification; recover by quarantining the outstanding
intent without replay; execute a distinct diagnostic; verify both databases and
the journal. A completed Runner mission may remain uncertain at coordinator
level. Writer reservation prevents concurrent cooperating coordinators.
The DBs are intentionally separate; there is no cross-DB atomicity claim.
Production integration, real Blood lifecycle effects, persistent adaptive
cooldown, Android app bridge into this coordinator and per-model evidence
remain pending. No changes to V129.
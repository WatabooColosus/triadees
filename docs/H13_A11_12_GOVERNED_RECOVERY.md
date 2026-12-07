# H13/A11.12 — exact-reference learning ingestion preflight

The existing autonomous queue has lease generation, fencing, idempotency
and recovery. MissionPlanner already plans Central observations and
pending learning review. MetabolicCoordinator blocks non-telemetry needs
in cooldown/blocked; it calls PolicyEngine with configured mode, so a
future adapter must explicitly handle effective observe_only, freshness,
budget and dry_run. Do not add a second scheduler or register a new task.

LearningPipeline.ingest has a bounded similarity lookup before an
independent insertion. Add an opt-in exact_qualia_source mode: require
qualia_bus and explicit qualia: reference, skip similarity aliasing,
BEGIN IMMEDIATE, exact lookup across all statuses and insert on same
connection. Reject historical duplicate references and changes in
content/domain/risk. Return existing candidate on replay, without resetting
status. Legacy behavior unchanged. Eight concurrent requests are included
in regression tests, alongside reopen, conflicts and distinct sources.
Nine test cases prepared, not executed.

This is idempotent insertion only among callers using the exact mode,
not exactly-once execution or authorization. Legacy writers can still
insert duplicates; global experience IDs are not authenticated profile
scope. No journal dispatch or acknowledgment yet; no automatic promotion.
Future integration must bind receipt to persisted scope, use existing
authority, resource budget, leases, actual measurement and rollback.
Do not activate until #218/#220 resolved.

At inspection native 47924985210: compile PASS, CPU benchmark running.
Convergence 9035c7f5 full tests running; Ruff failure corrected in
19095087. This commit is prepared separately to preserve active runs.

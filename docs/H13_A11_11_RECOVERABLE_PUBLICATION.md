# H13/A11.11 — recoverable publication intent (opt-in)

Source audit: AutonomousTaskStore already provides idempotency keys,
leases, fencing and recovery. LearningPipeline.ingest reads a bounded
recent window before inserting in a separate transaction; route_to_learning
also checks candidate source references in a bounded window. Neither
check is an atomic exactly-once ingestion guarantee. Do not dispatch
a new autonomous task type or add a second worker.

Opt-in publish_qualia_packet(..., defer_learning=True) persists a full
serialized snapshot and optional candidate intent within the unified
publication transaction. Direct learning ingestion is withheld.
Recovery reads bounded records by explicit run ID, checks SHA-256 and
matching anchor/run/chain, and returns candidate-only metadata. Duplicate
(run_id, experience_id) insert is rejected, rolling back new publication
writes. This is not transparent retry or exactly-once task execution.
Existing non-opt-in behavior is retained. Four SQLite regression cases
are prepared; not executed. No native integration.

Limitations: hash stored in same database detects accidental corruption,
not malicious rewriting of payload and hash. No authenticated profile
scope, independent anchor, complete ancestry validation or automatic
dispatch/acknowledgment/reconciliation. No durable migration yet: table
created transactionally on opt-in. Need real evidence and existing
scheduler/authority integration after #218/#220. No production use.

CI at inspection: native 47924985210 compile PASS/android-cpu running;
9035c7f5 full suites running. Do not move active branches.

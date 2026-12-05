# M08.4 Ontology persistence
Isolated SQLite application ID, schema v1, one scope per DB, WAL and FULL sync.
Append-only cooperating application event API (not cryptographically tamper
proof). Immediate transaction serializes reconstruction and writes. Event log
contains original proposals, evidence, assessment cases, computed receipts and
revocation references. Reopening reconstructs and recomputes assessments;
a mismatched receipt, missing sequence or invalid event fails closed.
512-event experimental cap; no compaction or migration yet. Logical time is
caller-supplied and monotonic, not an authenticated clock. Trusted bootstrap
and assessment APIs are lab boundaries, not access control. Scope mismatch
and foreign database are refused. Five independent processes test proposal,
assessment, retrieval, revocation and retrieval after restart; malformed
proposal and repeated assessment do not append. Synthetic evidence only.
No production Bodega, APK, model weights or V129 changes. Replay cost and
physical device performance remain unmeasured; no power-loss durability claim.

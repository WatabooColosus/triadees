# H13/A11.24 — metabolic ledger budget review

Audit of original BudgetTracker and MetabolicCoordinator at eec237db:
* Cycle usage is read but only the individual estimate is compared
  against CPU/RAM/duration thresholds; authorization occurs in a batch.
* Global CPU usage filters by need kind 'cpu_seconds', not all workloads;
  it is not called by the inspected coordinator admission path.
* Query errors return zero, and _measure_rss_mb returns zero on missing
  psutil/OS error. ReceiptLedger logs persistence errors without raising.
* Existing CPU process_time includes concurrent threads, excludes other
  processes; RSS is one post-action sample, not peak or incremental RAM.
* Effective observe_only is not consistently passed to policy.authorize.

New read-only budget_review candidate uses original SQL schema and limits.
Consistent snapshot of up to 4096 relevant execution receipts; count
execution receipts, sum recorded CPU across task kinds and windows,
compare projected cumulative CPU/time, do not sum RAM. Zero measurement,
missing/duplicate/orphan receipt or invalid timestamp/measurement yields
review required. Missing DB raises, no creation. RSS maximum is sampled
only; peak and energy remain unknown. Eight SQLite tests prepared.
No change to production BudgetTracker or coordinator. Not an admission
gate, no reservations, provenance or freshness proof, no claim of
attributable CPU time. Window uses completion timestamps and can charge
a whole operation to its completion window. Task elapsed sum not cycle
wall clock. Concurrent reservations and reliable durable receipts require
separate design. No global completeness proof for all historical needs.

Native 47930186131 still in CPU benchmark, compile PASS.
Current 6a6eeca3 full suites active; retain them. Existing experiment
eec237db metrics on 48 original calls and negative learning result
preserved. No production memory or APK changes.

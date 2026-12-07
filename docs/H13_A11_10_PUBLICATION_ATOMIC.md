# H13/A11.10 — unified Qualia publication transaction

Candidate change on 9035c7f5, preserving standalone store operations.
Extend the four-row bundle transaction to read its own writes, compute
and persist the run state, construct the Qualia packet, and append the
continuity anchor. Shared connection must remain open, not commit
nested calls, and must use the same persistent database. Separate
in-memory or foreign continuity is rejected for unified publication.
The returned packet is constructed before commit but not returned on
failure. Real SQLite abort triggers test state/anchor rollback, successful
reopen and foreign database rejection. No runtime test executed yet.

Learning ingestion deliberately occurs only after the database transaction.
It is not atomic with publication; if learning ingestion fails the packet
remains committed and the caller receives the error. Durable outbox,
idempotent publication ID, full packet persistence, authenticated profile
scope and in-memory MeaningEngine rollback remain open. Existing
publish_experience is not converted to this wider transaction. No claim
of immutable history or promotion; no Crystal formula or stable memory
changes. This is a candidate change to the experimental branch only.

Exact previous Ruff formatting corrected in QualiaStore. Prior CI
47926375335 failed formatting only; full suites still running.
Android native lab 47924985210 compile PASS, android-cpu running;
no 48-call results at inspection. Preserve active runs.

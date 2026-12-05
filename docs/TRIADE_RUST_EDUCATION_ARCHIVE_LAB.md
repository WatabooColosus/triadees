# M06 persistent education archive laboratory

Reference: original triade/neurons/competency_store.py and education
resolver. This is a narrow archive adapter for the existing synthetic Luma
experiment, not a migration of all competency or curricula tables.
New SQLite application ID, foreign DB refusal, immediate transaction,
WAL/FULL, owner/session primary key, no production state, raw observations,
lesson/specification, pinned model label and rubric version. Import and
recovery both recompute exact-match scores from raw outputs, then invoke
the paired evaluation policy. The previously written report is not used
as input. Same evidence is idempotent; conflicting records rejected.
CI extends the real teaching workflow to import its host and Android
artifacts, verify in a separate process and compare results.
Fixture unit tests are NOT measured learning. Owner and timestamps are
laboratory labels; model identity is bound by CI, not cryptographically
bound to raw outputs. No trust against tampering with all fields, no
authenticated issuer, no general registry or production activation.
No previous V129 database is opened. No schema migration or automatic
rollback is implemented.

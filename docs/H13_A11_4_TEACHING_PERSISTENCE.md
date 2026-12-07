# H13/A11.4 — isolated teaching receipt persistence

Local Python 3.13.5: 11 unittest checks passed in 0.838 s. The five prior
checks were reproduced from exact Git blobs 43fc571a and 08619291.
Six new checks cover genuine subprocess write / parent read, duplicate
rejection, modified response, profile-bound anchor, read-only missing
database, and incomplete receipt rejection. The 48 responses are synthetic
fixtures, not model outputs. The stored scores of 8/16/8 are fixture
expectations, not measured learning.

Reproduce:
```sh
cd android-os-cognition
python -m unittest -v teaching_receipt_candidate_checks teaching_receipt_store_checks
```

Storage uses a dedicated synthetic SQLite database with a unique
(profile,candidate) key, a transaction, synchronous FULL, read-only reopen
and caller-retained SHA-256 envelope anchor. Maximum serialized receipt 1 MiB.
The API prevents duplicate insertion, not direct SQL modifications.
The anchor binds scope but is not a signature, authentication boundary,
trusted independent provenance, or durable external anchor service.
The child process returns the anchor to the parent for the test. A real
verifier needs an independently trusted anchor. Do not pass production DBs.

No native probe wiring, model inference, permission, stable memory or weight
changes. Still required: real native captures, model identity validation,
independent evaluation, control of context leakage, actual authorization,
rollback and acceptance #218/#220. Standalone checks not part of Android
workflow's fixed discovery count. Local tests only, CI pending.

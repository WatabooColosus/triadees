# M03 isolated durable storage experiment

A separate workspace tests bundled SQLite through rusqlite, initially pinned
at 0.32.1. The bootstrap workflow resolves a lockfile, formats the sources and
uploads the exact resolved/formatted artifacts for review and committing before
merging. Host tests and Android cross-build are laboratory gates, not production.

A lab-only queue refuses foreign databases, uses application_id and version,
WAL/FULL, owner-scoped idempotency, immediate claim transactions, fenced
generation and expiry, cancellation before start, and quarantine on expired
running work. The only executable mission is a pure integer sum. A second
arithmetic check against persisted operands gates atomic result publication.
Tests exercise incorrect result rejection, two independent processes competing
for a lease, close/reopen, exhausted attempts, and account-scope filtering.

No Android device execution, authenticated owner binding, trusted monotonic
clock/reboot adapter, migration, external effect receipts, general-purpose
Runner or arbitrary command execution is implemented. The worker and owner
labels are lab fixture identifiers, not a production authorization boundary.
Production will need authenticated scope, schema parity, immutable provenance,
trusted verifier issuance, reconciliation and clock/boot safety. No existing
Bodega data is opened by CI. This workspace is intentionally independent of
the certified dependency-free core until dependency lock and parity review.

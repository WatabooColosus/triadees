# H6.2 — Durable engine evidence journal
Agencia Digital Wataboo. H6.1 policy run 47581552326 PASS.
Central owns separate scoped engine-evidence.sqlite3, application ID,
WAL/FULL, 128 immutable receipts, canonical bounded payloads, unique
reference, replay through the verified policy at every read/write.
No production DB/schema changed. Central diagnostic grant required;
trusted adapter flags are not authentication. Failure receipt replaces
old recommendation, survives restart, rejects older receipt and duplicate
reference atomically. Test uses synthetic physical-device labels,
not actual measurements. No automatic activation, JNI ingestion,
cryptographic attestation, crash-intent recovery, or actual Cristal
episode integration yet. Clock domain must be trustworthy before real
ingestion. Bounded journal refuses capacity; compaction/archival needs
a separate policy that preserves failure history. Revalidation pending.
OpenCL Android and semantic regression still pending. V129 unchanged.

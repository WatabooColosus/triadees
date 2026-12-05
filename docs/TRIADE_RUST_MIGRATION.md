# Tríade OS Ω — Rust Native Core

Decision: migrate the productive portable runtime incrementally, not rewrite
and replace the verified Python system in one step. Keep the V129 release
pipeline independent. Python remains a reference and research environment.

## R0/R1 scope
This first workspace has no third-party dependencies. It contains an explicit
versioned scalar JNI interface, a pure provisional resource admission policy,
boundary tests and a standalone executable probe. It does not start a worker,
read user data, perform inference or alter Android permissions. Thresholds are
lab defaults, not measured hardware limits or parity with the Python governor.

CI verifies Windows/Linux/macOS host behavior, native JVM loading on Linux,
and Android NDK builds for ARM64 and x86-64. A separate Android emulator
executes the x86-64 Rust probe. ARM64 physical execution, Android JNI
integration in the APK, memory consumption and performance remain pending.

## Ordered milestones
- R0: inventory original runtime entrypoints, persistent schemas, permissions,
  tests and dependencies; assign an owner and a parity gate to each.
- R1: Rust workspace, platform ABI and target certification.
- R2: Safety, Governance and Resource Governor parity; fail closed.
- R3: durable Runner, WorkerLoop, leases, receipts, cancellation and recovery.
- R4: llama.cpp adapter, verified model store, independent downloads,
  measured model admission and native acceleration probes.
- R5: Central and Hypothalamus, no whole-question response lookup tables.
- R6: Creator and Formadora; declarative missions, actual baseline and
  held-out evaluation, durable application, regression gates and rollback.
- R7: Metabolism, Supervisor and Vital Pulse; Android lifecycle integration.
- R8: Qualia evidence producers, observation versus hypothesis versus fact.
- R9: shared ontology, relation provenance, contradictions and revocation.
- R10: Bodega final organization, SQLite compatibility and migration.
- R11: same-signer in-place update, physical-device tests and 24h residency.

## Non-negotiable gates
No loss of identity, authentication, conversations, privacy choices or
existing knowledge. No automatic promotion based on self-report. No
unverified execution receipt. No implicit permission elevation. No data
migration until a backed-up, reversible path passes integrity and parity
tests. No arbitrary generated native code execution; future extension
sandboxes must be explicitly designed and verified. The UI and Android
permission adapters remain separate from the portable core. Rust alone
does not grant GPU/NPU access or remove OS background limits.

## R2 initial execution truth projection

Port the exact persisted task-state vocabulary and the acceptance conditions of
EffectReceipt and ExecutionResult. Differential CI compares the Rust boolean
projection with the original Python validators across all states and flag
combinations. This is structural acceptance parity only: no file hash verifier,
lease store, serialized full schema, trusted receipt issuance, runtime task
execution or production admission is implemented by this milestone.

## R3 preliminary lease transitions

The pure Rust state machine rejects double claims, expired owners and stale
lease generations. Unstarted expired leases can recover until the attempt
limit; expired running work is quarantined as completion_uncertain. This is
an intentionally stricter rule than legacy automatic running-task recovery,
because effects may already exist. Only unstarted cancellation is supported.
No SQLite persistence, multi-process atomicity, effect reconciliation, or
production task completion is claimed. Next gate: durable transactional store
and restart/concurrency tests; do not expose the pure model as a real worker.

# M09.1 — Convergence audit (2026-12-05)
Project: Agencia Digital Wataboo. This is an audit branch, not a Full release.

## Exact inspected baseline
- Rust cumulative: 99e1409ce99a64f1016aaa4d363a335e864b80d4.
- main: 879bcbf4d8dfee8e85b4ecda443123df9a7ccb9a, ancestor, 273 commits ahead / 0 behind (222 changed files in compare).
- android-os-convergence: 68fb45f499f88194837bae8fef18583294d235e7, ancestor, 106 commits ahead / 0 behind (184 changed files in compare).
- V129: source 660d6491e7b44a6b3998e2b9ca7107e665e0a37c, signed publication 47552872952 per existing master mission document; operator-reported installation. Physical migration not independently tested.
- M07/M08.1–6 laboratory gates previously PASS. M08.7 run 47564512535 host inference step completed at audit, Android not yet complete; M08.8 47564738599 in progress.
- Runtime Truth 47564738511: Python 3.11 and 3.12 fail Ruff I001 in two parity scripts; frontend PASS. Correct only import ordering; no bypass or weakened rule. Further gates must rerun.
- Tríade Tests 47564738563 in progress at initial audit.

## Observed architecture
Root Rust Cargo workspace contains core + native. Storage, model store and Blood are separate lab workspaces, each with its own lockfile. Do not blindly merge workspaces. Native JNI exposes scalar policy/diagnostics, not conversation or durable runtime. Existing Android packaging generates app sources from bootstrap scripts. Profile bridge calls Chaquopy local_profiles.dispatch with local token and ProviderTransport. Java Monitor owns foreground lifecycle and overlay. Existing Nomic JNI and verified model store must be preserved until parity. Neither separate lab APK nor local.triade.node package is a production update.

## Decisions and debt
Machine-readable matrix: M09_CONVERGENCE_MATRIX.csv. All rows are integration gates, not completeness percentages. P0 identity/authorization, durable queue, single-model lifecycle, admission, packaging and release are blockers. No production database migration or modification in M09.1.
Retain the original Python paths as behavioral reference; replace only behind an adapter and verified parity. Never promote a synthetic lesson to stable knowledge. No new applicationId, signing key, mandatory Termux/Colab/Drive, root or blanket permissions. Keep Bodega UI redesign last; profile/consent preservation is mandatory now. GPU arithmetic is not model inference.
Roadmap reconciliation: master document names M08 Qualia/Crystal, M09 Ontology, M10 Bodega, M11 certification. Recent working sequence grouped ontology under M08 and calls M09 convergence; use M09.1–9 as convergence subtrack, not evidence that master gates are closed. Do not remove original requirements.

## Next implementation boundary (M09.2)
Create a single Rust laboratory runtime facade owning scoped ontology store, durable Runner, resource planner and evidence journal. Typed request and result, explicit authorization adapter, serialized effects, fail-closed startup/recovery. Prove query -> learning demand -> reviewed proposal -> persistent assessment -> next query across processes. No claim of actual autonomous dispatch until a real scheduler executes it. Then wire a JNI transport into an isolated same-source Android build with explicit experimental flag; prove Android package/lifecycle and migration before release. Physical 24h only after shorter endurance tests.

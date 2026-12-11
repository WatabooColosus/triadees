# PV52.1 — CPU-only Android provider release boundary

The packaged Android native provider continues to use its existing bounded CPU transport. The operator's PV51 physical CPU fixed-answer suite passed 12/12 in ADB shell; this is not evidence of the installed APK or of unrestricted conversation accuracy.

Reject explicit non-CPU backend declarations, contradictory offload flags, non-integer GPU-layer/context receipts, and ambiguous boolean/float resource options. Older V147 CPU receipts without the optional backend/offload declarations remain compatible; their absence is not independent proof of the actual backend. Health exposes a CPU-only policy and no accelerator admission, not physical certification.

Test the generated mobile source package with synthetic receipts, without importing the desktop runtime or performing hardware inference. This change does not activate the Rust selector in production and does not produce a signed APK. The actual V147 build source, signer/update manifest and production release lineage still need reconciliation before V148 promotion.

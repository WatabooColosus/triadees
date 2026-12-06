# H6.4.8 — resident inference lease integration
Agencia Digital Wataboo. CognitiveBridge now acquires the app-private
kernel lease before calling the native Blood inference entry point.
The lease spans active execution and idle model residency. Native state
is sampled under the Java gate; busy/unknown preserves ownership.
Pulse reconciliation and explicit native unload can release only after
native state reports no resident model, with no active Java call.
Host test verifies idle reuse, unknown status, competing lease and release.
Dedicated Android cumulative workflow builds both ABIs and exercises existing
resident and pulse instrumentation. No new permissions, no physical GPU
claim, no diagnostic service registered. Direct test/native callers outside
CognitiveBridge are not governed by this adapter; do not ship new callers
until they acquire the same lease. Existing stable V129 unchanged.

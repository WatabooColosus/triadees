# H6.4.28B.3 — durable metabolic memory
Agencia Digital Wataboo. Schema v3 adds immutable optional telemetry
attachment keyed to existing scoped SoftwareLab receipt. Exact ordered
trial slots, bounded canonical numeric summary, Rust revalidation.
Missing metrics remain -1 or absent, never inferred. Same attachment
retry idempotent; conflicting replacement rejected. Java draft carries
separate telemetry envelope, preserving existing 2048-byte JNI limit
per call. Receipt and attachment are two transactions; a partial commit
freezes draft and explicit reconciliation completes exact attachment
after confirming stored summary. No automatic execution. Existing
v1/v2 receipts migrate without fabricated telemetry. Current host tests
verify attachment persistence, grants, duplicate/conflict; Android
end-to-end attachment and migration from an actual v2 fixture pending.
No projection into Qualia advice yet, no raw time-series retention,
no physical comparison or motor-attributed energy. V129 unchanged.

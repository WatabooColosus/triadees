# H6.1 — Evidence contract for Central and Qualia
Pure Rust bounded registry (16 entries), no new dependency. Exact device,
environment, engine revision, model hash, suite/workload, context, driver,
and profile identity. Four cases x three unique repetitions, correct
outcomes and actual offload observation for non-CPU inference. Compute
only is never inference proof. Latest failed inference invalidates that
key; older/equal receipts cannot overwrite. Fresh telemetry, thermal,
battery, headroom and comparable physical CPU baseline required. On
battery CPU until energy measurements exist; plugged-in advice requires
15% median latency benefit. Peak RSS is not total GPU memory; resource
governor must still approve. Seven-day evidence expiry is provisional and
requires a trusted comparable clock; no use of untrusted user inputs.
Tests are synthetic, not physical evidence. No persistence or runtime
wiring, no activation. Next gate: durable authenticated receipts,
crash/timeout ingestion, hardware identity adapter, workload-specific
quality suite, energy and shared-memory measurements. Do not promote
based on software tests. OpenCL Android and semantic regression pending.
V129 unchanged.

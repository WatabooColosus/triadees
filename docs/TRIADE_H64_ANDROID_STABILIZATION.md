# H6.4.29 — Android stabilization
Agencia Digital Wataboo. Prior interactive run 47590370471 passed actual
isolated CPU ingress and restart recovery, then reported Process crashed
in motor-ui. Source audit identifies readiness race (snapshot published
before UI refresh) and discard not refreshing controls immediately.
These are candidate causes, not a confirmed crash stack. Fix discard
refresh, preserve draft while journal worker active, require owner session.
Instrumentation awaits actual enabled controls, checks missing controls,
catches main-loop assertions and reports them through instrumentation;
checks discard removes draft. Existing cumulative markers retained.
AtomicFile SDK compatibility correction inherited from 51da10c.
No new modules or permissions. Physical GPU and full new APK pending.

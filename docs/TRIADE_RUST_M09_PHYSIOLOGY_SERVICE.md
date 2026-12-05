# M09.6A — Android foreground physiological supervisor
Agencia Digital Wataboo. Explicit start from visible nonexported test Activity;
foreground special-use service, persistent visible notification and stop
action. Not sticky, no boot receiver, no overlay, no wake lock, no attempt
to evade Android stop/permission controls. Every two seconds a HandlerThread
calls JNI -> Rust dedicated scoped private heartbeat ledger, records actual
process identity and uptime, samples real Android RAM/thermal/battery and
runs existing resource planner with no demand. No inference is launched.
Native cache state check also expires idle model after 60s at next tick;
non-Hold result requests unload; active native engine may refuse unload.
No mid-generation cancellation or continuous guarantee while OS suspends.
Planner persists in service process only; Central query admission still
opens separately and does not consume this planner's cooldown.
Separate heartbeat ledger avoids contention with bounded Runner diagnostics.
Recovery explicitly reconciles abandoned heartbeat via SQLite writer lock;
no automatic service restart, queued mission replay or boot persistence.
Test exercises four ticks including UI closed, clean stop, real process kill
and explicit restart with one durable interruption. No resident Central
instance yet, no productive Runner scheduler, no 24h/power-loss test, no
physical tablet validation. Android specialUse permission is laboratory
only, not Play policy approval. Cumulative Blood workflow pending.
V129 untouched.

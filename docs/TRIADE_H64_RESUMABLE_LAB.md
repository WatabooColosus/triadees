# H6.4.28A — resumable motor draft
Agencia Digital Wataboo. Single bounded AtomicFile in private noBackup
directory; no session token persisted. Explicit resume after new owner
authentication. Ready draft retains canonical completed prefix and same
reference. Intent checkpoint before dispatch; unresolved intent freezes
continuation, permits explicit commit of known prefix only. Interruption
is not falsely recorded as a measured native crash. Uncertain journal
commit freezes both continuation and retry; reconciliation is still
pending. Discard removes draft, not existing journal records.
Main-thread bounded synchronous file fsync may delay UI briefly. No
automatic retry, model load or routing. Synthetic draft recovery tests
plus cumulative Android certification pending. No physical data yet.
Physical telemetry is separate next increment. V129 unchanged.

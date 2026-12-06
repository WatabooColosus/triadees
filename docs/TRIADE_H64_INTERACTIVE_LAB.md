# H6.4.27 — interactive diagnostic laboratory
Agencia Digital Wataboo. Recursos adds explicit CPU/Vulkan batch creation,
per-trial confirmation, result/status, count, explicit save and discard.
Vulkan only if ARM64/API29 and installed JNI. Shared lease and child
resource policy remain authoritative. Concurrent service actions denied
during diagnostic transport; maintenance skips active diagnostic. Save
freezes wire on main and commits off main, no mutable state on worker.
Cancellation on lock/pause/stop discards uncommitted batch; a commit
already started may finish, cannot promise rollback. Single session TTL
and explicit trial consent limit long batches; no resume across lock or
process loss. No automatic batch, no physical certification, no routing.
UI test exercises creation/cancel/empty save, not real UI trial.
Cumulative native ingress and recovery remain separate gates.
Branch isolated from in-progress convergence. V129 unchanged.

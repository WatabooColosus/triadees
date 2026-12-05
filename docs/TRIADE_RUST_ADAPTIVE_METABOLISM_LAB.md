# M07.7 — Adaptive resource planner
Pure Rust experimental policy; no model downloads, process control, scheduling
or actual loading/unloading. One observed resident model maximum; Loading and
Unloading are barriers. Active workload is not dispatched again. Pause is a
request for a verified safe boundary, not a kill. Runtime must supply trusted
residency and verified per-model/backend evidence; bare Vulkan compute is not
inference evidence. Caller must supply bounded peak additional memory estimate
for the intended operation, reevaluate before effects and verify receipts.
 
Provisional thresholds: telemetry age <=5s; thermal <=2; battery >15% or
external power; formation on external power only; low-memory flag blocks.
After a resource trip: recovery samples span >=10s with gaps <=5s, thermal <=1,
memory >=768 MiB and battery >=20% or external power. Idle unload after 60s.
Existing router permissions and memory floors retained; additional peak memory
budget is additive. Backend ordering is provisional, not a performance ranking.
 
No production APK or DB changes. CI tests pure policy on three hosts and
cross-builds Android. Physical Android integration, durable controller state,
actual lifecycle effects, per-model measured budgets, ontology integration and
scheduler are NOT_RUN. Restart of planner loses recovery state: production
adapter must start in conservative recovery or persist state before admission.

# M07 bounded metabolism / Runner integration

Original references: triade/metabolism/budget.py, scheduler.py,
triade/core/life_pulse.py and triade/services/supervisor.py. The lab uses
existing certified pure arithmetic capability and durable mission queue,
not the full original scheduler. Each explicit diagnostic cycle publishes a
real heartbeat, reads procfs memory and process identity, applies a dedicated
narrow diagnostic gate, claims and starts one mission with real boot-relative
time, computes and independently verifies result, and checks persisted state.
The gate is a new explicit diagnostic-only policy (512 MiB available,
128 MiB RSS cap, 2 s observed elapsed budget); it does not grant general
maintenance admission. Inference and formation remain denied by canonical
Governor with missing thermal data. CPU accounting is raw kernel ticks,
not converted to seconds without an observed clock frequency. Three cycles
five seconds apart, then clean stop and separate-process recovery. Tests
check denied opt-in, low memory, RSS, stale heartbeat and valid case.

No atomic transaction across both DBs: heartbeat alone is not a completed
mission; a crash or over-budget execution can leave a running lease for
existing quarantine recovery. No automatic retry or kill deadline; elapsed
budget is post-observation. No actual battery/thermal/GPU metrics, persistent
service, authenticated user, full scheduler, CPU budget cap, education task
dispatch, general task admission or production integration. The two isolated
databases are not V129 or Bodega. Linux and Android certification pending.

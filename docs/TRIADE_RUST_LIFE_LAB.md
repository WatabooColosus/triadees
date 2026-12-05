# M07 observation-first life laboratory

Original references: triade/metabolism/{contracts,budget,health,policy}.py,
triade/core/life_pulse.py, triade/services/supervisor.py and
android-os-cognition/metabolic_continuity.py. Preserve observe-only default
and distinguish a completed observation from continuous cognitive work.

New isolated SQLite application ID with six real heartbeat writes at
five-second intervals; actual /proc uptime, PID start ticks, RSS and
MemAvailable. Observer checks freshness (12s experimental), process
identity/state and memory floor (512MiB provisional); independently
observes advancing cycles and clean stop. No simulated sensor values.
A fresh result is scoped to this lab heartbeat, not overall system health.
A missing procfs reading fails closed. Running owner cannot be replaced
after crash without explicit reconciliation. Boot identity not attested;
PID/start ticks across reboot may theoretically collide. No Android app
lifecycle or authenticated owner, CPU time, thermal, disk, GPU, battery,
actual budget accounting, scheduler, restart, continuous Runner, 24h
endurance or permanent service. No V129/Bodega data touched.

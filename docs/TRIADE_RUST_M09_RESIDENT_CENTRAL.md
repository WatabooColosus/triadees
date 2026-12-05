# M09.6B — Resident Central and bounded Runner coordination
Agencia Digital Wataboo. Foreground physiology service owns one scoped
Central instance under a process-wide Rust mutex. Existing query and Blood
JNI calls route to that instance while active, with request counter; other
lab phases can still open a temporary instance when the service is absent.
Competing requests fail immediately; no second writer and no arbitrary task
execution. Supervisor pulse remains separate and advances during occupied
Central, but skips planner update and marks central_busy. Shared planner
now observes physiological samples and serves admitted Blood requests
within the resident instance. No persistent cooldown across process death,
no concurrent inference cancellation or fresh-sample recheck during decode.
Startup reconciles abandoned Runner diagnostic intents and heartbeat;
only explicit resident diagnostic operation runs fixed arithmetic 20+22
through existing verified queue. No scheduled workload, no research
dispatch, no automatically trained neuron. Diagnostic itself uses prior
conservative RSS and memory gate; if denied, no success marker.
Service stop releases Central writer before reporting stopped; retries
busy close for bounded interval on worker, not UI thread. Test checks
resident request count, actual verified diagnostic, one retained result
after killed process, clean stop and denial of diagnostic without service.
Cumulative previous certification gates remain; V129 unchanged.

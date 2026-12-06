# H6.4.9 — isolated CPU service fixture
Agencia Digital Wataboo. Independent branch based on 1fb595c7 so the
resident Android certification continues undisturbed. Separate debuggable
test package co.wataboo.triade.h64fixture, not production or V129.
Same-UID private Binder one-shot service, fixed cases, private fixed model
path, exact model digest, fresh resource gate before and after hashing,
kernel lease held by executing child, hard watchdog and process retirement.
Fixture checks contention, missing model and actual CPU color inference
with the pinned Qwen model on Android x86_64 emulator.
Only lab instrumentation calls the service; no owner-credential workflow
or production integration, no live telemetry during native call besides
watchdog, no journal write, no GPU, no physical attestation. Main app must
add authenticated consent and lifecycle coordination before using it.

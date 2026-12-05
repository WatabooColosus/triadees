# M07.9 — Blood metabolism Android lab
Separate debug instrumentation APK, same laboratory package, not V129.
Pinned existing CPU Blood engine and Qwen GGUF. CI stages the model into
private files via debug run-as; no user download mechanism. The app hashes
the model and obtains a fresh Android sample before calling the Rust adaptive
planner, with explicit diagnostic authorization. Only an admitted Qwen/CPU
load starts the existing C++ generation ABI (16 tokens maximum). No resident
reuse: model and context are released by the existing RAII implementation.
Input is fixed. Output is validated as UTF-8 and hashed; semantic quality is
not certified. Resource measurements after generation are recorded, not used
to claim continuous monitoring. Conservative provisional additional peak
budget 1024 MiB plus existing 1536 MiB floor. CPU evidence is inherited from
the pinned prior Blood lab; this run independently tests the actual call.
 
Tests: unauthorized and missing model blocked; actual Android app process
offline generation must succeed or CI fails. ARM64 is build-only.
No durable coordinator journal or live mid-inference pause integration yet;
planner instantiated for one shot, no cooldown persistence. Native JNI
adapter is private to this lab, not a security boundary against code inside
the same app. Model staged by trusted CI; no adversarial same-UID file races
tested. No GPU/NPU inference, production authorization, or V129 changes.

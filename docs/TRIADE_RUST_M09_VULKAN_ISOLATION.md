# M09.H2A — Isolated Vulkan compute in Full OS
Agencia Digital Wataboo. Reuses existing M07 shader/native JNI unchanged;
ARM64 and x86_64 libtriade_accelerator linked to system Vulkan, same
CPU Blood engine untouched. Resource screen explicit probe; check
fresh supervisor snapshot, no Blood residency, zero education budget,
no competing query/diagnostic/transfer; Central op24 applies bounded
RAM >=1024 MiB, thermal <=1, battery >=30% or external power.
Independent Android service :gpu_probe, private same UID separate process,
rechecks actual sample. Messenger UID, message and PID checks, one-shot
driver process, 12s watchdog, 16s parent timeout, unbind on pause/stop.
Watchdog is best effort under OS scheduling; never kill organism process.
Probe receipt includes device type, vendor, ID, API and arithmetic result.
Software emulation is not physical GPU or inference evidence. No new
dangerous permissions, no custom driver, no model loading. UI does not
persist probe evidence or auto-select accelerator. Existing CPU path and
Qualia inference verification unchanged. CI cumulative Android checks
denied resource fixtures, actual shader 20+22=42, distinct process,
pulse advances, no resident model. ARM64 only cross-build until physical
test. Next H2B: real GPU model inference benchmark against CPU.
V129 unchanged. Pending CI.
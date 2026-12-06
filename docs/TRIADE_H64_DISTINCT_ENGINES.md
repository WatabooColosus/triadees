# H6.4.16 — distinct engine identities
Agencia Digital Wataboo. Separate Vulkan ELF SONAME from pinned source,
not binary patching. CPU library naming unchanged; Vulkan excludes CPU
instrumentation JNI. Build gate audits SONAME and JNI NEEDED.
Unified diagnostic manifest prepared with private CPU and Vulkan processes
sharing the app-private lease. Manifest not packaged by this workflow.
Same-package APK, contention and physical execution remain NOT_RUN.
No production activation, no extra permissions. V129 unchanged.
Ruff formatting corrected exactly as requested by CI.

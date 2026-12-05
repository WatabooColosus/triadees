# H6.4.5 — ARM64 benchmark bundle (experimental, not APK)
Agencia Digital Wataboo. Cross-built from pinned llama.cpp revision
8b8de44c287ae2390adbb7a6d7e251f514602c43 and Android NDK 28.2.13676358.
API 28+ ARM64, ELF dependencies and 16 KiB alignment checked.
This standalone distribution is NOT the Android app service and has no
authority to access Central, Bodega, or change the system.

## Physical protocol
1. Obtain the successful workflow artifact and independently verify its
   source revision and GitHub artifact digest, then SHA256SUMS.txt.
2. Use a private executable directory (e.g. Termux home, not shared storage).
   Verify the fixed Qwen GGUF already available; no automatic downloads.
   Do not use a different model, root, custom system drivers or a second
   resident generation model. Explicitly stop active inference first.
3. On a cool device with sufficient RAM, battery and operator consent,
   run CPU first. Run a separate conservative GPU profile only if CPU
   evidence is complete. Start each trial manually and stop on heat,
   low RAM, battery drain, invalid output or crash.

   sh collect_physical_evidence.sh /absolute/model.gguf cpu /absolute/new-cpu-dir
   sh collect_physical_evidence.sh /absolute/model.gguf safe-all /absolute/new-gpu-dir

   safe-12 is an optional independent profile. Do not reuse output directories.
4. On a trusted review host with Python 3, run:
   python3 review_physical_evidence.py /absolute/receipt-dir
   Keep raw failures and hashes. Do not publish private files.
5. Review actual driver, device/build, thermal, battery, GPU offload,
   correctness and latency independently. No automatic recommendation or
   journal import. A shell log does not authenticate physical hardware.
   Compare equivalent model/prompt settings; RSS excludes some GPU memory.

## Gates
Successful cross-build establishes only build, ABI and package integrity.
Runtime on ARM64 device, GPU availability, energy, sustained performance
and app-local provenance remain NOT_RUN. No install or release of V130,
no automatic switching, V129 untouched.

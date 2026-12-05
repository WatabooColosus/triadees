#!/system/bin/sh
# Explicit user-run diagnostic. No install, downloads, root or system changes.
set -eu
cd "$(dirname "$0")"
test "$#" -eq 1 || { echo "Usage: sh run_android_benchmark.sh /absolute/path/model.gguf"; exit 2; }
case "$1" in /*) MODEL="$1";; *) exit 2;; esac
test "$(uname -m)" = aarch64 || { echo "ARM64 required"; exit 2; }
API="$(getprop ro.build.version.sdk)"
case "$API" in ''|*[!0-9]*) echo "Unknown Android API"; exit 2;; esac
test "$API" -ge 28 || { echo "Android API 28 or newer required"; exit 2; }
command -v sha256sum >/dev/null
command -v timeout >/dev/null
sha256sum -c SHA256SUMS.txt
printf '%s  %s\n' 74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db "$MODEL" | sha256sum -c -
test -x ./triade_backend_bench
export LD_LIBRARY_PATH="$PWD"
# Android shell may not expose reliable per-process thermal telemetry.
# This manual one-shot test must be stopped if the device heats up.
# No retry or automatic fallback after failure.
for mode in cpu vulkan; do
  printf 'Starting %s (bounded to 180 seconds)\n' "$mode"
  timeout 180 ./triade_backend_bench "$MODEL" "$mode"
done
echo 'Manual runs finished; inspect Vulkan layer/buffer logs before claiming offload.'

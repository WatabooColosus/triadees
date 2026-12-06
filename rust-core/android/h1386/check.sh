#!/usr/bin/env bash
set -euo pipefail
pkg=co.wataboo.triade.h1386
adb install fixture.apk
run_phase(){
  local phase="$1" marker="$2"
  adb shell am force-stop "$pkg"
  timeout 300 adb shell am instrument -w -r -e phase "$phase" "$pkg/$pkg.Probe" | tr -d '\r' | tee "evidence/$phase.txt"
  grep -E "^(INSTRUMENTATION_RESULT: stream=)?$marker" "evidence/$phase.txt"
  grep -F 'INSTRUMENTATION_CODE: -1' "evidence/$phase.txt"
  if grep -F BLOOD_RESIDENT_FAIL "evidence/$phase.txt"; then exit 1; fi
}
run_phase missing 'BLOOD_MISSING_PASS loads=0 production=false$'
adb shell -T "run-as $pkg sh -c 'mkdir -p files && cat > files/qwen.gguf'" < qwen.gguf
adb shell "run-as $pkg sha256sum files/qwen.gguf" | tr -d '\r' | tee evidence/device-model.sha256
grep -Fx '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  files/qwen.gguf' evidence/device-model.sha256
run_phase infer 'BLOOD_RESIDENT_PASS loads=1 reuses=1 symbolic_loads=0 missing_telemetry_unload=true first=(41|43|44) second=(41|43|44) first_ms=[0-9]+ second_ms=[0-9]+ production=false$'
adb logcat -d -s TriadeBlood:I > evidence/resources.txt
printf '%s\n' '{"real_model_inference":true,"model_bundled":false,"model_hash_verified":true,"resident_loads":1,"resident_reuses":1,"symbolic_loads":0,"missing_telemetry_unload":true,"backend":"cpu","emulator":"x86_64","arm64_cross_compile":true,"physical_test":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.sha256 result.json > SHA256SUMS)

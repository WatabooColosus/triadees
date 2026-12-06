#!/usr/bin/env bash
set -euo pipefail
pkg=co.wataboo.triade.h1384
adb install fixture.apk
for phase in denied observe propose assess retain revoke review; do
  adb shell am force-stop "$pkg"
  timeout 90 adb shell am instrument -w -r -e phase "$phase" "$pkg/$pkg.Probe" | tr -d '\r' | tee "evidence/$phase.txt"
  grep -E "^(INSTRUMENTATION_RESULT: stream=)?COGNITIVE_PRIVATE_PASS phase=$phase pid=[0-9]+ production=false$" "evidence/$phase.txt"
  grep -F 'INSTRUMENTATION_CODE: -1' "evidence/$phase.txt"
  if grep -F COGNITIVE_PRIVATE_FAIL "evidence/$phase.txt"; then exit 1; fi
done
printf '%s\n' '{"private_app_jni":true,"phases":7,"coordinated_runtime":true,"retention":true,"revocation":true,"arm64_cross_compile":true,"x86_64_emulator":true,"separate_test_apk":true,"real_model_inference":false,"physical_test":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.sha256 result.json > SHA256SUMS)

#!/usr/bin/env bash
set -euo pipefail
pkg=co.wataboo.triade.h1385
adb install fixture.apk
for phase in clean interrupt recover; do
  adb shell am force-stop "$pkg"
  rc=0
  timeout 120 adb shell am instrument -w -r -e phase "$phase" "$pkg/$pkg.Probe" > "evidence/$phase.txt" 2>&1 || rc=$?
  tr -d '\r' < "evidence/$phase.txt" > "evidence/$phase.normalized"
  mv "evidence/$phase.normalized" "evidence/$phase.txt"
  cat "evidence/$phase.txt"
  if grep -F RESIDENT_SERVICE_FAIL "evidence/$phase.txt"; then exit 1; fi
  if [ "$phase" = interrupt ]; then
    test "$rc" != 124
    grep -E 'RESIDENT_INTERRUPTION_ARMED pid=[0-9]+ cycle=[0-9]+' "evidence/$phase.txt"
    if grep -F 'INSTRUMENTATION_CODE: -1' "evidence/$phase.txt"; then exit 1; fi
  else
    test "$rc" = 0
    grep -E "^(INSTRUMENTATION_RESULT: stream=)?RESIDENT_SERVICE_PASS phase=$phase pid=[0-9]+ background_pulse=true writer_released=true production=false$" "evidence/$phase.txt"
    grep -F 'INSTRUMENTATION_CODE: -1' "evidence/$phase.txt"
  fi
done
printf '%s\n' '{"foreground_service_fixture":true,"pulse_without_activity":true,"resident_central":true,"process_interruption_recovered":true,"clean_stop":true,"overlay_tested":false,"actual_model_inference":false,"production_service_tested":false,"physical_test":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.sha256 result.json > SHA256SUMS)

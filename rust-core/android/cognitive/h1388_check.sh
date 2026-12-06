#!/usr/bin/env bash
set -euo pipefail
pkg=co.wataboo.triade.cognitivelab
adb install fixture.apk
adb shell locksettings set-pin 2468
adb shell wm dismiss-keyguard
adb shell input keyevent 82
adb shell pm grant "$pkg" android.permission.POST_NOTIFICATIONS
timeout 180 adb shell am instrument -w -r -e phase observability "$pkg/$pkg.CognitiveInstrumentation" | tr -d '\r' | tee evidence/observability.txt
grep -E '^(INSTRUMENTATION_RESULT: stream=)?H1388_OBSERVABILITY_PASS real_counts=true freshness_boundary=true pages=5 lock_clears=true pulse_retained=true stopped_clears=true production=false$' evidence/observability.txt
grep -F 'INSTRUMENTATION_CODE: -1' evidence/observability.txt
for page in 0 1 2 3 4; do
  adb exec-out run-as "$pkg" cat "files/h1388-$page.png" > "evidence/page-$page.png"
  test -s "evidence/page-$page.png"
done
printf '%s\n' '{"native_dashboard":true,"rust_counts":true,"screenshots":5,"session_lock":true,"freshness_boundary":true,"physical_test":false,"model_inference_tested_here":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.png *.sha256 result.json > SHA256SUMS)

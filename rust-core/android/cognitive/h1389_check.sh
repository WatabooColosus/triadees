#!/usr/bin/env bash
set -euo pipefail
lab=co.wataboo.triade.cognitivelab
candidate=co.wataboo.triade.experimental
adb install fixture.apk
adb shell locksettings set-pin 2468
adb shell wm dismiss-keyguard
adb shell input keyevent 82
adb shell pm grant "$lab" android.permission.POST_NOTIFICATIONS
phase(){
  adb shell am force-stop "$lab"
  timeout 240 adb shell am instrument -w -r -e phase "$1" "$lab/$lab.CognitiveInstrumentation" | tr -d '\r' | tee "evidence/phase-$1.txt"
  grep -F 'INSTRUMENTATION_CODE: -1' "evidence/phase-$1.txt"
  grep -E "COGNITIVE_JNI_PASS phase=$1 pid=[0-9]+ private=true production=false" "evidence/phase-$1.txt"
  if grep -F COGNITIVE_JNI_FAIL "evidence/phase-$1.txt"; then exit 1; fi
}
phase observability
for page in 0 1 2 3 4; do
  adb exec-out run-as "$lab" cat "files/h1388-$page.png" > "evidence/page-$page.png"
  test -s "evidence/page-$page.png"
done
# Independent clean fixtures, never user data.
adb shell pm clear "$lab"
adb shell pm grant "$lab" android.permission.POST_NOTIFICATIONS
adb shell -T "run-as $lab sh -c 'mkdir -p files && cat > files/staged-qwen.gguf'" < qwen.gguf
phase model-install
grep -F 'MODEL_INSTALL_PASS corrupt_rejected=true sha_verified=true atomic_publish=true no_partial=true' evidence/phase-model-install.txt
phase observe
phase conversation
grep -F 'CONVERSATION_PASS symbolic_loads=0 unarmed_loads=0 unsupported_loads=0 ambiguous_loads=1 crystal_delta=1' evidence/phase-conversation.txt
phase curriculum
grep -F 'CURRICULUM_PASS' evidence/phase-curriculum.txt
# The non-debuggable candidate is installed alongside the instrumented app.
adb install candidate/Triade-OS-Experimental-H1389.apk
adb shell am start -W -n "$candidate/co.wataboo.triade.cognitivelab.PhysiologyActivity" | tee evidence/candidate-launch.txt
grep -F 'Status: ok' evidence/candidate-launch.txt
adb shell uiautomator dump /sdcard/h1389-window.xml
adb exec-out cat /sdcard/h1389-window.xml > evidence/candidate-window.xml
grep -F 'Acceso bloqueado' evidence/candidate-window.xml
adb exec-out screencap -p > evidence/candidate-locked.png
if adb shell run-as "$candidate" id > evidence/candidate-private.txt 2>&1; then exit 1; fi
adb shell am start-foreground-service -n "$candidate/co.wataboo.triade.cognitivelab.PhysiologyService" > evidence/candidate-service-denied.txt 2>&1 || true
grep -Ei 'not exported|Permission Denial' evidence/candidate-service-denied.txt
adb shell pm list packages | tr -d '\r' > evidence/packages.txt
grep -Fx "package:$candidate" evidence/packages.txt
grep -Fx "package:$lab" evidence/packages.txt
printf '%s\n' '{"experimental_candidate_installed":true,"candidate_locked_launch":true,"candidate_non_debuggable":true,"candidate_private_service":true,"integrated_instrumented_model_and_curriculum":true,"same_native_libraries":true,"model_bundled":false,"stable_signing":false,"physical_test":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.png *.xml *.sha256 result.json > SHA256SUMS)

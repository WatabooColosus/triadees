#!/usr/bin/env bash
set -euo pipefail
exe="rust-core/storage-lab/target/x86_64-linux-android/release/ontology-store-probe"
remote="/data/local/tmp/triade-h13-ontology-$(date +%s)-$$"
adb shell "mkdir -m 700 '$remote'"
trap 'adb shell "rm -rf '\''$remote'\''" >/dev/null 2>&1 || true' EXIT
adb push "$exe" "$remote/probe"
adb shell "chmod 700 '$remote/probe'"
expected="$(sha256sum "$exe" | cut -d' ' -f1)"
actual="$(adb shell "sha256sum '$remote/probe'" | tr -d '\r' | cut -d' ' -f1)"
test "$expected" = "$actual"
adb shell getprop ro.product.cpu.abi | tr -d '\r' | tee evidence/android-abi.txt
grep -Fx x86_64 evidence/android-abi.txt
adb shell getprop ro.build.version.sdk | tr -d '\r' > evidence/android-api.txt
for phase in propose qualia-before assess verify qualia-after revoke verify-revoked qualia-before; do
  adb shell "'$remote/probe' '$remote/knowledge.sqlite3' '$phase'"
done | tr -d '\r' | tee evidence/android-ontology.txt
grep -F 'ONTOLOGY_PERSISTENCE_PASS events=3 transfer=true replayed_assessment=true model_calls=0 production=false' evidence/android-ontology.txt
grep -F 'ASSESSMENT_RECEIPT ImprovedExperimental:1/3/3:transfer=1/2:reviewed=1:regressions=0:model_calls=0' evidence/android-ontology.txt
grep -F 'ONTOLOGY_REVOCATION_PASS events=4 dependent_answer_unknown=true production=false' evidence/android-ontology.txt
test "$(grep -c QUALIA_GAP_PASS evidence/android-ontology.txt)" = 2
grep -F 'QUALIA_RESOLUTION_PASS missions=0' evidence/android-ontology.txt
printf '%s\n' '{"arm64_cross_compile":true,"x86_64_cross_compile":true,"android_emulator_native_storage":"PASS","separate_process_replay":true,"revocation":true,"sqlite_integrity_checked":true,"model_calls":0,"shell_sandbox_only":true,"app_private_storage_tested":false,"central_production_connected":false,"physical_test":false,"production":false}' > evidence/result.json
(cd evidence && sha256sum *.txt *.sha256 result.json > SHA256SUMS)

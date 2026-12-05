#!/system/bin/sh
# H6.4: explicit operator-run collection, NOT hardware attestation or route approval.
# Run from verified ARM64 benchmark bundle; does not install or download anything.
set -eu
umask 077
cd "$(dirname "$0")"
if [ "$#" -ne 3 ]; then
  echo "Usage: sh collect_physical_evidence.sh /absolute/model.gguf cpu|safe-all|safe-12 /absolute/new-output-dir" >&2
  exit 2
fi
MODEL=$1
MODE=$2
OUT=$3
case "$MODEL" in /*) ;; *) exit 2;; esac
case "$OUT" in /*) ;; *) exit 2;; esac
case "$MODE" in cpu|safe-all|safe-12) ;; *) exit 2;; esac
test "$(uname -m)" = aarch64 || { echo "ARM64 required"; exit 2; }
API=$(getprop ro.build.version.sdk)
case "$API" in ''|*[!0-9]*) exit 2;; esac
test "$API" -ge 28
for cmd in sha256sum timeout getprop; do command -v "$cmd" >/dev/null; done
test -x ./triade_backend_bench
sha256sum -c SHA256SUMS.txt
MODEL_HASH=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
printf '%s  %s\n' "$MODEL_HASH" "$MODEL" | sha256sum -c -
# No overwrite; keep earlier receipts and failures. Only fixed public prompts.
mkdir "$OUT"
export LD_LIBRARY_PATH="$PWD"
# Clear inherited Vulkan flags rather than silently changing a benchmark profile.
if env | grep -q '^GGML_VK_'; then
  echo "Unset inherited GGML_VK_* variables before collecting." >&2
  exit 2
fi
if [ "$MODE" != cpu ]; then
  export GGML_VK_DISABLE_FUSION=1 GGML_VK_DISABLE_COOPMAT=1 GGML_VK_DISABLE_F16=1
fi
{
  printf 'schema=h64-raw-v1\nmode=%s\nmodel_sha256=%s\n' "$MODE" "$MODEL_HASH"
  printf 'engine_revision=8b8de44c287ae2390adbb7a6d7e251f514602c43\n'
  printf 'suite_revision=four-v2\ncontext_tokens=1024\napi=%s\nabi=aarch64\n' "$API"
  printf 'device_model=%s\n' "$(getprop ro.product.model)"
  printf 'build_id=%s\n' "$(getprop ro.build.id)"
  printf 'environment=operator-reported-unverified\nroute_approved=false\n'
  printf 'benchmark_sha256='; sha256sum ./triade_backend_bench | cut -d ' ' -f1
  printf 'started_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/metadata.txt"
printf 'case\trepetition\texit_code\n' > "$OUT/trials.tsv"
trap 'echo INTERRUPTED > "$OUT/status.txt"; exit 130' INT TERM
echo INCOMPLETE > "$OUT/status.txt"
for CASE in color arithmetic classification spanish; do
  for REP in 0 1 2; do
    echo "Check temperature, battery and free RAM. $MODE $CASE repetition $REP."
    printf 'Enter RUN to execute one bounded trial; anything else stops: '
    ANSWER=
    if ! read -r ANSWER || [ "$ANSWER" != RUN ]; then
      echo OPERATOR_STOPPED > "$OUT/status.txt"
      exit 1
    fi
    PREFIX="$OUT/$CASE-$REP"
    # Preserve the original stdout, stderr and exit status, even on failure.
    printf '%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$PREFIX.started"
    if timeout 180 ./triade_backend_bench "$MODEL" "$MODE" "$CASE" > "$PREFIX.txt" 2> "$PREFIX.log"; then
      RC=0
    else
      RC=$?
    fi
    printf '%s\t%s\t%s\n' "$CASE" "$REP" "$RC" >> "$OUT/trials.tsv"
    if [ "$RC" -ne 0 ]; then
      echo "Trial failed (exit $RC); logs retained. No automatic retry."
      echo TRIAL_FAILED > "$OUT/status.txt"
      exit 1
    fi
  done
done
echo COLLECTION_COMPLETE_UNREVIEWED > "$OUT/status.txt"
echo "Raw collection complete. Independent semantic, offload and device review required."

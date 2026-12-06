#!/usr/bin/env bash
set -euo pipefail
# Host or ADB runner. The observer must see advancing real heartbeats.
P="$1"; DB="$2"; MODE="$3"
invoke() {
    if [ "$MODE" = android ]; then adb shell "$P" "$DB" "$@" | tr -d '\r'; else "$P" "$DB" "$@"; fi
}
invoke serve > life-service.txt &
worker=$!
trap 'kill "$worker" 2>/dev/null || true' EXIT
first=""
for i in $(seq 1 15); do
    line="$(invoke inspect 2>/dev/null || true)"
    if [[ "$line" =~ ^LIFE_INSPECT\ health=Fresh\ cycle=([0-9]+) ]]; then first="${BASH_REMATCH[1]}"; break; fi
    sleep 1
done
test -n "$first"
for i in $(seq 1 15); do
    line="$(invoke inspect 2>/dev/null || true)"
    if [[ "$line" =~ ^LIFE_INSPECT\ health=Fresh\ cycle=([0-9]+) ]] && [ "${BASH_REMATCH[1]}" -gt "$first" ]; then
        echo "LIFE_ADVANCING_PASS first=$first later=${BASH_REMATCH[1]}" | tee life-observer.txt
        break
    fi
    sleep 1
done
test -s life-observer.txt
wait "$worker"
invoke inspect | tee life-stopped.txt
grep -Fx 'LIFE_INSPECT health=Stopped cycle=6 thermal=unknown runner=not_connected' life-stopped.txt
test "$(grep -c '^LIFE_TICK ' life-service.txt)" = 6
echo LIFE_OBSERVE_ONLY_PASS

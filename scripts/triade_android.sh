#!/data/data/com.termux/files/usr/bin/bash

cd "$HOME/triadees" || exit 1

PY="$HOME/triadees/.venv/bin/python"
LOG="$HOME/triade-logs"
mkdir -p "$LOG"

alive() {
    curl -fsS --max-time 5 \
    http://127.0.0.1:8010/health/live |
    grep -q '"service":"triade-omega"'
}

start() (
    if alive; then
        echo "TRIADE YA ESTA ENCENDIDA"
        exit 0
    fi

    "$PY" - <<'PYTHON'
import runpy

ns = runpy.run_path("scripts/android_watchdog.py")
result = ns["recover"]()

print("ARRANQUE:", result)

if not result.startswith("restart_requested:"):
    raise SystemExit(1)
PYTHON
)

case "${1:-status}" in
    start)
        start
        ;;
    status)
        echo "=== TRIADE ANDROID ==="
        alive && echo "API: ONLINE" || echo "API: OFFLINE"
        pgrep -af 'uvicorn|ollama'
        free -m
        ;;
    logs)
        tail -n 50 "$LOG/api.log"
        ;;
    watch)
        exec "$PY" -u scripts/android_watchdog.py
        ;;
    *)
        echo "Uso: triade start|status|logs|watch"
        ;;
esac

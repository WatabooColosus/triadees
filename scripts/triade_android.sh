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
    exec 9>"$LOG/start.lock"
    flock -n 9 || exit 1

    if alive; then
        echo "TRIADE YA ESTA ENCENDIDA"
        exit 0
    fi

    if pgrep -f 'uvicorn apps[.]single_port_app:app' >/dev/null; then
        echo "API existente o iniciando. No duplicar."
        exit 1
    fi

    "$PY" -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8010)); s.close()' || exit 1

    nohup env TRIADE_DISABLE_BACKGROUND=1 \
        TRIADE_CONTINUOUS_RUNNER=0 \
        "$PY" -m uvicorn apps.single_port_app:app \
        --host 127.0.0.1 --port 8010 --workers 1 \
        >> "$LOG/api.log" 2>&1 < /dev/null 9>&- &

    echo "ARRANQUE SOLICITADO. PID: $!"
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
        exec 8>"$LOG/watch.lock"
        flock -n 8 || exit 1
        failures=0
        while true; do
            if alive; then
                failures=0
            else
                failures=$((failures+1))
                if [ "$failures" -ge 3 ]; then
                    echo "FALLO PERSISTENTE. Revisar logs."
                    exit 1
                fi
                start 8>&-
            fi
            sleep 30
        done
        ;;
    *)
        echo "Uso: triade start|status|logs|watch"
        ;;
esac

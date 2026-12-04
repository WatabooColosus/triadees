#!/data/data/com.termux/files/usr/bin/bash
export TRIADE_ANDROID_BLOOD_LIMITS=1
set -eu

cd "$HOME/triadees"
source .venv/bin/activate

export TRIADE_DISABLE_BACKGROUND=0
export TRIADE_ALWAYS_ON=1
export TRIADE_ALWAYS_ON_MODE=light_background
export TRIADE_ALWAYS_ON_INTERVAL_SECONDS=120
export TRIADE_ALWAYS_ON_SAFE_ONLY=1
export TRIADE_ALWAYS_ON_REQUIRE_OLLAMA=1

export TRIADE_WORKERS_ALWAYS_ON=1
export TRIADE_WORKERS_AUTOSTART=1
export TRIADE_WORKERS_WATCHDOG=1
export TRIADE_WORKER_MODE=light_background

export TRIADE_CONTINUOUS_RUNNER=0
export TRIADE_SLOW_FULL_LOCAL=0

exec python -m uvicorn apps.single_port_app:app \
--host 127.0.0.1 --port 8010 --workers 1

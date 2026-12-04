"""Supervisor independiente de Tríade Android."""

import os
import sys
import json
import time
import fcntl
import socket
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime

HOME = Path.home()
REPO = HOME / "triadees"
STATE = HOME / "triade-watchdog"
STATE.mkdir(exist_ok=True)

PATTERN = (
    r"^[^ ]*python[^ ]* -m uvicorn "
    r"apps[.]single_port_app:app"
)

def decision(api_ok, process_exists, blood_ok,
             resources_ok, failures, attempts):

    if api_ok:
        return "healthy"

    if process_exists:
        return "existing_process"

    if failures < 3:
        return "confirm_failure"

    if not blood_ok:
        return "blood_unavailable"

    if not resources_ok:
        return "resource_protection"

    if attempts >= 3:
        return "restart_limit"

    return "recover"

def self_test():
    cases = [
        ((True, True, True, True, 0, 0), "healthy"),
        ((False, True, True, True, 5, 0), "existing_process"),
        ((False, False, True, True, 1, 0), "confirm_failure"),
        ((False, False, False, True, 3, 0), "blood_unavailable"),
        ((False, False, True, False, 3, 0), "resource_protection"),
        ((False, False, True, True, 3, 3), "restart_limit"),
        ((False, False, True, True, 3, 0), "recover"),
    ]

    for args, expected in cases:
        assert decision(*args) == expected
        print("PASS:", expected)

    print("SELF TEST:", len(cases), "PASS")

def request(port, path):
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}{path}",
            timeout=3
        ) as r:
            return json.load(r)
    except Exception:
        return {}

def api_alive():
    data = request(8010, "/health/live")
    return (
        data.get("status") == "alive"
        and data.get("service") == "triade-omega"
    )

def blood_alive():
    data = request(11434, "/api/version")
    return bool(data.get("version"))

def api_processes():
    p = subprocess.run(
        ["pgrep", "-f", PATTERN],
        capture_output=True, text=True, timeout=5
    )
    if p.returncode not in (0, 1):
        raise RuntimeError("pgrep failed")

    return p.stdout.split()

def resources():
    try:
        code = (
            "import json;"
            "from triade.core.resource_probe "
            "import _android_thermal;"
            "print(json.dumps(_android_thermal()))"
        )

        t = json.loads(subprocess.check_output(
            [str(REPO/".venv/bin/python"), "-c", code],
            cwd=REPO, text=True, timeout=15
        ))

        mem = Path("/proc/meminfo").read_text()
        ram = int(next(
            x.split()[1] for x in mem.splitlines()
            if x.startswith("MemAvailable:")
        )) // 1024

        chip = t.get("temperature_celsius")
        battery = t.get("battery_temperature_celsius")

        ok = (
            chip is not None and chip <= 50
            and battery is not None and battery < 40
            and ram >= 2600
            and t.get("thermal_status") == "ok"
        )

        return ok, {
            "ram_mib": ram,
            "chip": chip,
            "battery": battery
        }

    except Exception:
        return False, {"telemetry": "unknown"}

def lock_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open("a")

    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except BlockingIOError:
        f.close()
        return None

def port_free():
    try:
        with socket.socket() as s:
            s.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_REUSEADDR, 1
            )
            s.bind(("127.0.0.1", 8010))
        return True
    except OSError:
        return False

def record(**data):
    data["time"] = datetime.now().astimezone().isoformat()
    temp = STATE/"status.tmp"
    temp.write_text(json.dumps(data, indent=2))
    os.replace(temp, STATE/"status.json")
    print(json.dumps(data), flush=True)

def recover():
    maintenance = lock_file(
        HOME/"triade-hardware/omega06/maintenance.lock"
    )

    if maintenance is None:
        return "maintenance_active"

    try:
        start = lock_file(HOME/"triade-logs/start.lock")

        if start is None:
            return "another_start_active"

        try:
            if api_alive() or api_processes():
                return "already_started"

            if not port_free():
                return "port_occupied"

            ok, _ = resources()

            if not ok or not blood_alive():
                return "recovery_conditions_changed"

            with (STATE/"api-recovery.log").open("a") as log:
                p = subprocess.Popen(
                    ["bash", "scripts/start_android.sh"],
                    cwd=REPO,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True
                )

            return f"restart_requested:{p.pid}"

        finally:
            start.close()

    finally:
        maintenance.close()

def main():
    # Exclusión con el watchdog antiguo.
    lock = lock_file(HOME/"triade-logs/watch.lock")

    if lock is None:
        raise SystemExit("Otro supervisor activo")

    failures = 0
    attempts = []
    last_restart = 0

    print("OMEGA WATCHDOG V2 ONLINE", flush=True)

    try:
        while True:
            try:
                alive = api_alive()
                blood = blood_alive()
                processes = api_processes()

                failures = 0 if alive else failures + 1

                now = time.monotonic()
                attempts = [
                    t for t in attempts
                    if now-t < 1800
                ]

                ok, telemetry = resources()

                action = decision(
                    alive, bool(processes), blood,
                    ok, failures, len(attempts)
                )

                if action == "recover":
                    if now-last_restart >= 180:
                        action = recover()

                        if action.startswith("restart_requested:"):
                            attempts.append(now)
                            last_restart = now
                    else:
                        action = "restart_cooldown"

                record(
                    api_alive=alive,
                    blood_alive=blood,
                    api_pids=processes,
                    failures=failures,
                    restart_attempts=len(attempts),
                    action=action,
                    resources=telemetry,
                    watchdog_pid=os.getpid()
                )

            except Exception as e:
                record(action="monitor_error",
                       error=type(e).__name__)

            time.sleep(30)

    finally:
        lock.close()

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        main()

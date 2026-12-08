"""PID lock identity validation without trusting PID reuse."""

from __future__ import annotations

import json
import os
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import psutil

from triade.db import sqlite3


@dataclass(frozen=True, slots=True)
class LockInspection:
    status: str
    pid: int | None
    reason: str
    run_ref: str | None = None
    """Run dueño de la autoridad, si el lock lo declara.

    Un lock sin `run_ref` es de una versión anterior: no hay nada que
    comprobar, y se respeta al proceso vivo como siempre.
    """


class RuntimeProcessLock:
    @staticmethod
    def payload(pid: int | None = None, run_ref: str | None = None) -> bytes:
        """Contenido del fichero de lock.

        `run_ref` importa: la autoridad del runtime pertenece a un RUN, no a un
        proceso. Sin él, un lock retenido no se puede distinguir de uno vivo más
        que por si el proceso respira — y en el runtime siempre-activo el
        proceso es `uvicorn`, que respira toda la sesión.
        """
        actual_pid = pid or os.getpid()
        cmdline = RuntimeProcessLock.command_line(actual_pid)
        body: dict[str, object] = {
            "pid": actual_pid,
            "command_line": cmdline,
            "start_time": RuntimeProcessLock.start_time(actual_pid),
            "expected_token": "triade",
            "created_at": datetime.now(UTC).isoformat(),
        }
        if run_ref:
            body["run_ref"] = run_ref
        return json.dumps(body).encode()

    @staticmethod
    def command_line(pid: int) -> str:
        if os.name == "nt":
            try:
                return " ".join(psutil.Process(pid).cmdline())
            except psutil.Error:
                return ""
        try:
            return (
                Path(f"/proc/{pid}/cmdline")
                .read_bytes()
                .replace(b"\0", b" ")
                .decode("utf-8", errors="replace")
            )
        except OSError:
            return ""

    @staticmethod
    def start_time(pid: int) -> int | None:
        """Jiffies-since-boot del proceso (campo 22 de /proc/<pid>/stat).

        El kernel garantiza que un PID reutilizado tiene un starttime
        distinto al del proceso original, incluso si por coincidencia
        cmdline es idéntico. Es la señal de identidad estándar (la misma
        que usa `ps`), a diferencia de un token constante que nunca puede
        distinguir procesos reales entre sí.
        """
        if os.name == "nt":
            try:
                # Stable process creation identity; Windows has no /proc.
                return int(psutil.Process(pid).create_time() * 1_000_000)
            except psutil.Error:
                return None
        try:
            raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
            # El campo "comm" (2do campo) va entre paréntesis y puede
            # contener espacios/paréntesis; los campos numéricos empiezan
            # después del último ")".
            rest = raw[raw.rfind(")") + 2 :].split()
            return int(rest[19])
        except (OSError, IndexError, ValueError):
            return None

    @classmethod
    def inspect(cls, path: Path) -> LockInspection:
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            return LockInspection("invalid", None, f"read_failed:{exc}")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
        if not isinstance(payload, dict):
            try:
                pid = int(raw)
            except ValueError:
                return LockInspection("invalid", None, "unparseable_lock")
            return LockInspection(
                "live" if cls.pid_alive(pid) else "stale",
                pid,
                "legacy_pid_lock" if cls.pid_alive(pid) else "process_missing",
            )
        try:
            pid = int(payload["pid"])
        except (KeyError, TypeError, ValueError):
            return LockInspection("invalid", None, "pid_missing")
        run_ref = payload.get("run_ref")
        owner_run = str(run_ref) if isinstance(run_ref, str) and run_ref else None
        if not cls.pid_alive(pid):
            return LockInspection("stale", pid, "process_missing", owner_run)

        # Señal primaria: starttime del kernel. Si el lock grabó un
        # start_time y no coincide con el del ocupante actual del PID, es
        # con certeza un proceso distinto (PID reutilizado) sin importar si
        # cmdline coincide por coincidencia.
        recorded_start = payload.get("start_time")
        if recorded_start is not None:
            actual_start = cls.start_time(pid)
            try:
                recorded_start_int: int | None = int(recorded_start)
            except (TypeError, ValueError):
                recorded_start_int = None
            if (
                recorded_start_int is not None
                and actual_start is not None
                and recorded_start_int != actual_start
            ):
                return LockInspection(
                    "stale", pid, "process_identity_mismatch", owner_run
                )
            if recorded_start_int is not None and recorded_start_int == actual_start:
                return LockInspection(
                    "live", pid, "process_identity_verified", owner_run
                )

        # Respaldo para locks legacy sin start_time: heurística de cmdline
        # (relajada a propósito — un token constante no puede ser estricto
        # sin producir falsos positivos en procesos legítimos).
        actual = cls.command_line(pid).strip()
        expected = str(payload.get("expected_token") or "").strip()
        recorded = str(payload.get("command_line") or "").strip()
        if not actual:
            if os.name == "nt":
                # A live SYSTEM process may deny command-line access. Lack of
                # permission is not evidence that its legacy lock is stale.
                return LockInspection(
                    "live", pid, "process_identity_unavailable", owner_run
                )
            return LockInspection("stale", pid, "empty_cmdline", owner_run)
        if recorded and recorded != actual and (not expected or expected not in actual):
            return LockInspection("stale", pid, "process_identity_mismatch", owner_run)
        return LockInspection("live", pid, "process_identity_verified", owner_run)

    @staticmethod
    def pid_alive(pid: int) -> bool:
        if os.name == "nt":
            try:
                import psutil

                return bool(psutil.pid_exists(pid))
            except (ImportError, OSError):
                # Fallback for installations without psutil. Windows' kill(pid,
                # 0) is not a portable existence probe and raises WinError 87.
                try:
                    handle = os.open(f"\\\\.\\pipe\\triade-pid-{pid}", os.O_RDONLY)
                    os.close(handle)
                    return True
                except OSError:
                    return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True


def inspect_worker_presence(
    lock_file: str | Path, db_path: str | Path
) -> dict[str, object]:
    """Observe worker presence without recovery, writes or admission decisions."""
    path = Path(lock_file)
    inspection = RuntimeProcessLock.inspect(path)
    # A missing or unreadable process identity is not itself permission to run.
    result: dict[str, object] = {
        "lock_status": inspection.status,
        "reason": inspection.reason,
        "pid": inspection.pid,
        "run_ref": inspection.run_ref,
        "live_leases": None,
        "classification": "unknown",
    }
    try:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
            now = datetime.now(UTC).isoformat()
            row = conn.execute(
                """SELECT COUNT(*) FROM autonomous_tasks
                WHERE status IN ('leased','running')
                  AND (lease_expires_at IS NULL OR lease_expires_at > ?)""",
                (now,),
            ).fetchone()
            result["live_leases"] = int(row[0])
    except (OSError, sqlite3.Error):
        return result
    if inspection.status == "live" or result["live_leases"]:
        result["classification"] = "authority_present"
    elif inspection.status == "stale" and inspection.reason in {
        "process_missing",
        "process_identity_mismatch",
    }:
        result["classification"] = "orphan_candidate"
    return result

"""Cola autónoma con lease atómico, idempotencia y recuperación."""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from triade.db import sqlite3

# El vocabulario vivía aquí, que es donde se escribe. Se movió a
# `task_status.py` para que los demás módulos puedan importarlo en vez de
# redeclararlo —que es lo que venían haciendo, y divergiendo—. Se reexporta con
# los mismos nombres: quien ya lo importaba de aquí no se entera.
from triade.runtime.task_status import (  # noqa: F401
    ACTIVE,
    ALL_STATES,
    TERMINAL,
    TERMINAL_FAILURE,
    TERMINAL_NON_SUCCESS,
    TERMINAL_SUCCESS,
)

if TYPE_CHECKING:
    from triade.runtime.effect_receipt import EffectReceipt

MAX_DISPATCH_DEFERRALS = 20
SQLITE_BUSY_TIMEOUT_SECONDS = 30

LAB_NEURON_SCOPES = frozenset({"synthetic_neuron_plan", "synthetic_worker_education"})


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


class AutonomousTaskStore:
    """Persistencia separada de la cola legacy; nunca reclama con SELECT+UPDATE."""

    def __init__(self, db_path: str | Path = "triade/memory/triade.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        migrations = [
            Path(__file__).resolve().parents[1]
            / "memory/migrations/009_runtime_resilience.sql",
            Path(__file__).resolve().parents[1]
            / "memory/migrations/012_truthful_task_states.sql",
            Path(__file__).resolve().parents[1]
            / "memory/migrations/013_lease_fencing.sql",
        ]
        with closing(self._connect()) as conn:
            for migration in migrations:
                conn.executescript(migration.read_text(encoding="utf-8"))
            self._ensure_fencing_columns(conn)

    @staticmethod
    def _ensure_fencing_columns(conn: sqlite3.Connection) -> None:
        task_columns = {
            str(row[1]) for row in conn.execute("PRAGMA table_info(autonomous_tasks)")
        }
        if "lease_generation" not in task_columns:
            conn.execute(
                "ALTER TABLE autonomous_tasks ADD COLUMN lease_generation INTEGER NOT NULL DEFAULT 0"
            )
        transition_columns = {
            str(row[1])
            for row in conn.execute("PRAGMA table_info(autonomous_task_transitions)")
        }
        if "lease_generation" not in transition_columns:
            conn.execute(
                "ALTER TABLE autonomous_task_transitions ADD COLUMN lease_generation INTEGER NOT NULL DEFAULT 0"
            )

    def _connect(self) -> sqlite3.Connection:
        """Conexión de vida corta. **Ciérrala tú**: `with closing(...)`.

        `with conn:` NO cierra —abre y cierra transacción— así que cada llamada
        dejaba una conexión viva hasta que el recolector se acordara de ella.
        Con `isolation_level=None` esto es autocommit y los commits son
        explícitos, así que `closing()` no cambia una coma de la semántica: sólo
        libera cuando toca.

        Por qué importa: `AutonomousTaskStore()` se construye en el
        `__init__` de `WorkerTaskQueue`, que se construye en el de
        `WorkerLoop`. Cada worker dejaba conexiones SQLite a merced del GC, y
        con concurrencia el recolector puede finalizarlas desde un hilo distinto
        del que las creó. En py3.11 eso se manifestó como
        `Fatal Python error: Segmentation fault` **durante** `Garbage-collecting`
        —con la pila apuntando aquí— de forma intermitente y sólo con
        `TRIADE_WORKER_CONCURRENCY=1`.
        """
        # Seis workers pueden llegar juntos a BEGIN IMMEDIATE. SQLite seguirá
        # teniendo un único escritor, pero en un runner cargado 5 s permitían
        # que uno agotara la espera mientras los demás encadenaban transacciones
        # cortas. Esperar el turno es el contrato correcto; fallar la tarea no.
        conn = sqlite3.connect(
            self.db_path,
            timeout=SQLITE_BUSY_TIMEOUT_SECONDS,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_SECONDS * 1000}")
        return conn

    @staticmethod
    def payload_hash(payload: dict[str, Any]) -> str:
        raw = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
        return hashlib.sha256(raw).hexdigest()

    def enqueue(
        self,
        task_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        priority: int = 50,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        if not idempotency_key.strip():
            raise ValueError("idempotency_key_required")
        now = _iso()
        task_id = f"task-{uuid4().hex}"
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM autonomous_tasks WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                conn.commit()
                return self._decode(existing)
            conn.execute(
                """INSERT INTO autonomous_tasks
                (task_id,task_type,idempotency_key,status,priority,created_at,updated_at,max_attempts,payload_json,payload_hash)
                VALUES(?,?,?,'pending',?,?,?,?,?,?)""",
                (
                    task_id,
                    task_type,
                    idempotency_key,
                    int(priority),
                    now,
                    now,
                    max(1, int(max_attempts)),
                    canonical,
                    self.payload_hash(payload),
                ),
            )
            conn.commit()
        return self.get(task_id) or {}

    def claim(
        self,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        excluded_task_types: set[str] | None = None,
        allowed_task_types: set[str] | None = None,
        required_payload_hash: str | None = None,
        exclude_lab_neuron_scopes: bool = False,
    ) -> dict[str, Any] | None:
        if not worker_id.strip():
            raise ValueError("worker_id_required")
        if allowed_task_types is not None and not allowed_task_types:
            return None
        now = _now()
        expires = _iso(now + timedelta(seconds=max(1, lease_seconds)))
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            exclusions = sorted(excluded_task_types or ())
            exclusion_sql = ""
            params: list[Any] = [_iso(now)]
            if exclusions:
                placeholders = ",".join("?" for _ in exclusions)
                exclusion_sql = f" AND task_type NOT IN ({placeholders})"
                params.extend(exclusions)
            if allowed_task_types is not None:
                allowed = sorted(allowed_task_types)
                placeholders = ",".join("?" for _ in allowed)
                exclusion_sql += f" AND task_type IN ({placeholders})"
                params.extend(allowed)
            if required_payload_hash is not None:
                exclusion_sql += " AND payload_hash=?"
                params.append(required_payload_hash)
            if exclude_lab_neuron_scopes:
                exclusion_sql += (
                    " AND CASE WHEN json_valid(payload_json) "
                    "THEN COALESCE(json_extract(payload_json,'$.scope'),'') "
                    "NOT IN (?,?) ELSE 0 END"
                )
                params.extend(sorted(LAB_NEURON_SCOPES))
            params.append(_iso(now))
            row = conn.execute(
                f"""SELECT task_id FROM autonomous_tasks
                WHERE (status IN ('pending','queued','recovered')
                    OR (status IN ('retry_wait','deferred') AND retry_after<=?))
                AND attempt < max_attempts
                {exclusion_sql}
                ORDER BY (priority - MIN(100, CAST((julianday(?) - julianday(created_at))*1440 AS INTEGER))) ASC,
                created_at ASC LIMIT 1""",
                params,
            ).fetchone()
            if row is None:
                conn.commit()
                return None
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='leased',worker_id=?,lease_acquired_at=?,
                lease_expires_at=?,heartbeat_at=?,attempt=attempt+1,updated_at=?,
                lease_generation=lease_generation+1
                WHERE task_id=? AND status IN ('pending','queued','recovered','retry_wait','deferred')""",
                (worker_id, _iso(now), expires, _iso(now), _iso(now), row["task_id"]),
            ).rowcount
            conn.commit()
        return self.get(str(row["task_id"])) if changed == 1 else None

    def start(self, task_id: str, worker_id: str, lease_generation: int) -> bool:
        return self._owned_update(
            task_id,
            worker_id,
            lease_generation,
            "status='running',heartbeat_at=?,updated_at=?",
            (_iso(), _iso()),
        )

    def claim_task(
        self,
        task_id: str,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        exclude_lab_neuron_scopes: bool = False,
    ) -> dict[str, Any] | None:
        """Reclama una tarea concreta de forma atómica para migración legacy."""
        if not task_id.strip() or not worker_id.strip():
            raise ValueError("task_id_and_worker_id_required")
        now = _now()
        now_iso = _iso(now)
        expires = _iso(now + timedelta(seconds=max(1, lease_seconds)))
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='leased',worker_id=?,lease_acquired_at=?,
                lease_expires_at=?,heartbeat_at=?,attempt=attempt+1,updated_at=?,
                lease_generation=lease_generation+1
                WHERE task_id=?
                  AND (status IN ('pending','queued','recovered')
                    OR (status IN ('retry_wait','deferred') AND retry_after<=?))
                  AND attempt < max_attempts
                  AND CASE WHEN ?=0 THEN 1 WHEN json_valid(payload_json)
                      THEN COALESCE(json_extract(payload_json,'$.scope'),'')
                      NOT IN (?,?) ELSE 0 END""",
                (
                    worker_id,
                    now_iso,
                    expires,
                    now_iso,
                    now_iso,
                    task_id,
                    now_iso,
                    int(exclude_lab_neuron_scopes),
                    *sorted(LAB_NEURON_SCOPES),
                ),
            ).rowcount
            conn.commit()
        return self.get(task_id) if changed == 1 else None

    def renew(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        *,
        lease_seconds: int = 60,
    ) -> bool:
        now = _now()
        renewed = self._owned_update(
            task_id,
            worker_id,
            lease_generation,
            "lease_expires_at=?,heartbeat_at=?,updated_at=?",
            (
                _iso(now + timedelta(seconds=max(1, lease_seconds))),
                _iso(now),
                _iso(now),
            ),
        )
        with closing(self._connect()) as conn:
            conn.execute(
                """INSERT INTO autonomous_lease_heartbeats
                (task_id,worker_id,lease_generation,renewed,created_at) VALUES(?,?,?,?,?)""",
                (task_id, worker_id, lease_generation, int(renewed), _iso(now)),
            )
        return renewed

    def complete(
        self, task_id: str, worker_id: str, lease_generation: int, result_ref: str
    ) -> bool:
        if not result_ref.strip():
            raise ValueError("completed_requires_result_ref")
        if not Path(result_ref).is_file():
            return False
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "completed", result_ref=result_ref
        )

    def prepare_completion(
        self, task_id: str, worker_id: str, lease_generation: int, result_ref: str
    ) -> bool:
        return self._transition(
            task_id,
            worker_id,
            lease_generation,
            "completion_uncertain",
            reason="artifact_publication_pending",
            result_ref=result_ref,
        )

    @staticmethod
    def _verify_published_bundle(
        task: dict[str, Any], worker_id: str, lease_generation: int, result_ref: str
    ) -> bool:
        try:
            from triade.runtime.task_artifacts import CanonicalTaskArtifacts

            if (
                not worker_id
                or task["worker_id"] != worker_id
                or task["lease_generation"] != lease_generation
                or task["result_ref"] != result_ref
            ):
                return False
            result = Path(result_ref)
            artifacts = CanonicalTaskArtifacts(
                result.parent.parent.parent,
                task["task_id"],
                attempt=int(task["attempt"]),
            )
            if result.resolve() != (artifacts.path / "result.json").resolve():
                return False
            artifacts.verify_completion(
                artifacts.path, task, worker_id, lease_generation
            )
            return True
        except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
            return False

    def _verified_completion_bundle(
        self, task_id: str, worker_id: str, lease_generation: int, result_ref: str
    ) -> bool:
        task = self.get(task_id)
        return (
            task is not None
            and task["status"] == "completion_uncertain"
            and self._verify_published_bundle(
                task, worker_id, lease_generation, result_ref
            )
        )

    def finalize_completion(
        self, task_id: str, worker_id: str, lease_generation: int, result_ref: str
    ) -> bool:
        if not self._verified_completion_bundle(
            task_id, worker_id, lease_generation, result_ref
        ):
            return False
        now = _iso()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='completed',updated_at=?,
                lease_expires_at=NULL,heartbeat_at=NULL,last_error=NULL
                WHERE task_id=? AND worker_id=? AND lease_generation=?
                AND status='completion_uncertain' AND result_ref=?""",
                (now, task_id, worker_id, lease_generation, result_ref),
            ).rowcount
            if changed == 1:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,result_ref,created_at)
                    VALUES(?,?,?,'completion_uncertain','completed','artifacts_published',?,?)""",
                    (task_id, worker_id, lease_generation, result_ref, now),
                )
            conn.commit()
        return changed == 1

    def reconcile_uncertain_completions(self) -> dict[str, int]:
        """Resuelve `completion_uncertain`: o completa, o cierra diciendo por qué.

        Lo que hacía antes era contar las irresolubles (`failed += 1`) y dejarlas
        donde estaban. Como nada más las tocaba, se acumulaban indefinidamente:
        la auditoría en vivo del 2026-07-31 encontró 12, la más antigua de 20
        horas atrás. `completion_uncertain` no es terminal ni activo — es limbo —
        y como la monitorización lo cuenta entre las tareas vivas, el sistema
        **afirmaba actividad que no existía**.

        Sin artefacto no se reintenta: no sabemos si el efecto llegó a aplicarse,
        y repetir un `goal_safe_command` podría aplicarlo dos veces. Se cierra
        como `dead_letter` con la razón explícita, y la decisión de reencolar
        queda en manos de un humano que pueda mirar el caso.
        """
        completed = 0
        dead_lettered = 0
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """SELECT task_id,worker_id,lease_generation,result_ref
                FROM autonomous_tasks WHERE status='completion_uncertain'"""
            ).fetchall()
        for row in rows:
            ref = str(row["result_ref"] or "")
            task_id = str(row["task_id"])
            worker_id = str(row["worker_id"] or "")
            generation = int(row["lease_generation"])
            if ref and Path(ref).is_file():
                if self.finalize_completion(task_id, worker_id, generation, ref):
                    completed += 1
                    continue
                # Do not retry an effect whose publication cannot be verified.
                reason = "uncertain_invalid_artifact:completion_bundle_not_verified"
            else:
                reason = "uncertain_without_artifact:no_evidence_of_completion"
            dead_lettered += int(
                self._close_uncertain_without_artifact(
                    task_id, worker_id, generation, reason=reason
                )
            )
        with closing(self._connect()) as conn:
            still_uncertain = int(
                conn.execute(
                    "SELECT COUNT(*) FROM autonomous_tasks "
                    "WHERE status='completion_uncertain'"
                ).fetchone()[0]
            )
        return {
            "completed": completed,
            "still_uncertain": still_uncertain,
            "dead_lettered": dead_lettered,
        }

    def _close_uncertain_without_artifact(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        *,
        reason: str = "uncertain_without_artifact:no_evidence_of_completion",
    ) -> bool:
        now = _iso()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='dead_letter',
                last_error=COALESCE(last_error||'; ','')||?,
                lease_expires_at=NULL,updated_at=?
                WHERE task_id=? AND status='completion_uncertain'
                AND COALESCE(worker_id,'')=? AND lease_generation=?""",
                (reason, now, task_id, worker_id, lease_generation),
            ).rowcount
            if changed == 1:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,?,?,'completion_uncertain','dead_letter',?,?)""",
                    (task_id, worker_id, lease_generation, reason, now),
                )
            conn.commit()
        return changed == 1

    def block(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "blocked", reason=reason
        )

    def skip(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "skipped", reason=reason
        )

    def mark_dry_run(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "dry_run", reason=reason
        )

    def cancel(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "cancelled", reason=reason
        )

    def mark_observed(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "observed", reason=reason
        )

    def start_live(self, task_id: str, worker_id: str, lease_generation: int) -> bool:
        """Start only an unexpired, not-yet-started reservation."""
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _iso()
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='running',heartbeat_at=?,updated_at=?
                WHERE task_id=? AND worker_id=? AND lease_generation=?
                AND status='leased' AND lease_expires_at>?""",
                (now, now, task_id, worker_id, lease_generation, now),
            ).rowcount
            conn.commit()
        return changed == 1

    def recover_expired_observation(self) -> str | None:
        """Recover at most one expired synthetic pulse, not other task classes."""
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _iso()
            row = conn.execute(
                """SELECT task_id,worker_id,lease_generation,status,attempt,max_attempts
                FROM autonomous_tasks WHERE task_type='pulse_check'
                AND payload_hash=? AND payload_json=?
                AND status IN ('leased','running') AND lease_expires_at<=?
                ORDER BY lease_expires_at,task_id LIMIT 1""",
                (
                    self.payload_hash({"scope": "synthetic_lab"}),
                    json.dumps({"scope": "synthetic_lab"}, sort_keys=True),
                    now,
                ),
            ).fetchone()
            if row is None:
                conn.commit()
                return None
            status = (
                "recovered" if row["attempt"] < row["max_attempts"] else "dead_letter"
            )
            reason = "expired_synthetic_observation"
            conn.execute(
                """UPDATE autonomous_tasks SET status=?,worker_id=NULL,
                lease_acquired_at=NULL,lease_expires_at=NULL,heartbeat_at=NULL,
                last_error=?,updated_at=? WHERE task_id=?""",
                (status, reason, now, row["task_id"]),
            )
            conn.execute(
                """INSERT INTO autonomous_task_transitions
                (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (
                    row["task_id"],
                    row["worker_id"],
                    row["lease_generation"],
                    row["status"],
                    status,
                    reason,
                    now,
                ),
            )
            conn.commit()
            return str(row["task_id"])

    def mark_observed_live(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        reason: str,
        *,
        heartbeat_ram_mib: float | None = None,
        observation_record: dict[str, Any] | None = None,
    ) -> bool:
        """Record an observation only while the exact running lease is live."""
        encoded = None
        if observation_record is not None:
            encoded = json.dumps(observation_record, sort_keys=True, allow_nan=False)
            if len(encoded.encode("utf-8")) > 65536:
                raise ValueError("observation record exceeds budget")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _iso()
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='observed',last_error=?,
                updated_at=?,lease_expires_at=NULL,heartbeat_at=NULL
                WHERE task_id=? AND worker_id=? AND lease_generation=?
                AND status='running' AND lease_expires_at>?""",
                (reason, now, task_id, worker_id, lease_generation, now),
            ).rowcount
            if changed == 1:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,?,?,'running','observed',?,?)""",
                    (task_id, worker_id, lease_generation, reason, now),
                )
                if encoded is not None:
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS autonomous_observation_receipts (
                        task_id TEXT PRIMARY KEY, lease_generation INTEGER NOT NULL,
                        record_json TEXT NOT NULL, record_sha256 TEXT NOT NULL)"""
                    )
                    conn.execute(
                        """INSERT INTO autonomous_observation_receipts
                        (task_id,lease_generation,record_json,record_sha256)
                        VALUES(?,?,?,?)""",
                        (
                            task_id,
                            lease_generation,
                            encoded,
                            hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
                        ),
                    )
                if heartbeat_ram_mib is not None:
                    from triade.runtime.live_heartbeat import LiveHeartbeat

                    LiveHeartbeat.record_observation(conn, heartbeat_ram_mib)
            conn.commit()
        return changed == 1

    def mark_timeout(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        reason: str,
        *,
        retryable: bool = True,
    ) -> bool:
        if retryable:
            outcome = self.fail(
                task_id, worker_id, lease_generation, f"timeout:{reason}"
            )
            return outcome.get("status") in {"retry_wait", "dead_letter"}
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "timeout", reason=reason
        )

    def mark_lease_lost(
        self, task_id: str, worker_id: str, lease_generation: int, reason: str
    ) -> bool:
        return self._terminal_transition(
            task_id, worker_id, lease_generation, "lease_lost", reason=reason
        )

    def defer(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        reason: str,
        *,
        delay_seconds: int = 30,
    ) -> bool:
        retry_after = _iso(_now() + timedelta(seconds=max(0, delay_seconds)))
        return self._transition(
            task_id,
            worker_id,
            lease_generation,
            "deferred",
            reason=reason,
            retry_after=retry_after,
        )

    def defer_unstarted(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        reason: str,
        *,
        delay_seconds: int = 5,
    ) -> bool:
        """Devuelve a la cola una tarea arrendada que nunca llegó a ejecutarse.

        `claim()` incrementa `attempt` al arrendar, y `defer()` deja ese intento
        consumido. Para una tarea que **corrió** eso es correcto: el intento
        existió. Pero cuando se rechaza el despacho —carril lleno, clave de
        exclusión tomada, backpressure— la tarea no ha hecho absolutamente nada.
        Contar ese intento gastaría los tres disponibles por el mero hecho de
        haber esperado turno, y mataría la tarea sin haberla intentado jamás.

        Por eso aquí se descuenta el intento al devolverla. La distinción
        importa más cuanto más concurrencia hay: con varios carriles compitiendo,
        los rechazos por turno son normales y no deben parecer fracasos.
        """
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            clock = _now()
            now = _iso(clock)
            retry_after = _iso(clock + timedelta(seconds=max(0, delay_seconds)))
            current = conn.execute(
                """SELECT status,attempt FROM autonomous_tasks
                WHERE task_id=? AND worker_id=? AND lease_generation=?
                AND lease_expires_at>?""",
                (task_id, worker_id, lease_generation, now),
            ).fetchone()
            if current is None or str(current["status"]) != "leased":
                # Si ya está 'running' es que alguien la arrancó: no se toca.
                conn.commit()
                return False
            guarded_livelock = reason.startswith(("concurrency:", "exclusive:"))
            deferrals = int(
                conn.execute(
                    """SELECT COUNT(*) FROM autonomous_task_transitions
                    WHERE task_id=? AND to_status='deferred' AND reason=?""",
                    (task_id, reason),
                ).fetchone()[0]
            )
            # La presión de CPU/RAM es una condición externa transitoria. No es
            # livelock del dispatcher y nunca debe convertir trabajo no iniciado
            # en dead letter. El guard queda reservado a una contención lógica
            # repetida del mismo carril/clave.
            if guarded_livelock and deferrals >= MAX_DISPATCH_DEFERRALS:
                changed = conn.execute(
                    """UPDATE autonomous_tasks SET status='dead_letter',
                    last_error='dispatch_livelock_guard',lease_expires_at=NULL,updated_at=?
                    WHERE task_id=? AND worker_id=? AND lease_generation=? AND status='leased'""",
                    (now, task_id, worker_id, lease_generation),
                ).rowcount
                if changed == 1:
                    conn.execute(
                        """INSERT INTO autonomous_task_transitions
                        (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                        VALUES(?,?,?,'leased','dead_letter','dispatch_livelock_guard',?)""",
                        (task_id, worker_id, lease_generation, now),
                    )
                conn.commit()
                return changed == 1
            previous = str(current["status"])
            changed = conn.execute(
                """UPDATE autonomous_tasks
                SET status='deferred',retry_after=?,last_error=?,
                    attempt=MAX(0,attempt-1),lease_expires_at=NULL,updated_at=?
                WHERE task_id=? AND worker_id=? AND lease_generation=? AND status='leased'""",
                (retry_after, reason, now, task_id, worker_id, lease_generation),
            ).rowcount
            if changed == 1:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,?,?,?,'deferred',?,?)""",
                    (task_id, worker_id, lease_generation, previous, reason, now),
                )
            conn.commit()
        return changed == 1

    def recover_dispatch_dead_letter(self, task_id: str, *, reason: str) -> bool:
        """Reabre sólo una dead letter creada por el guard de despacho.

        No es un bypass genérico: errores del handler y tareas agotadas siguen
        cerrados. Sirve para reparar una clasificación de backpressure como
        livelock después de corregir la política, conservando toda la historia.
        """
        now = _iso()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT lease_generation,last_error FROM autonomous_tasks WHERE task_id=? AND status='dead_letter'",
                (task_id,),
            ).fetchone()
            if row is None or str(row["last_error"]) != "dispatch_livelock_guard":
                conn.commit()
                return False
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='recovered',attempt=0,
                retry_after=NULL,last_error=?,worker_id=NULL,lease_acquired_at=NULL,
                lease_expires_at=NULL,heartbeat_at=NULL,updated_at=?
                WHERE task_id=? AND status='dead_letter'""",
                (reason, now, task_id),
            ).rowcount
            if changed:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,NULL,?,'dead_letter','recovered',?,?)""",
                    (task_id, int(row["lease_generation"]), reason, now),
                )
            conn.commit()
        return changed == 1

    def reconcile_verified_effect_dead_letter(
        self, task_id: str, receipt: EffectReceipt
    ) -> bool:
        """Cierra un falso fallo cuando el efecto ya tiene postcondición real.

        Está limitado al error histórico de recibo ausente. No reejecuta una
        mutación ya aplicada y sólo acepta un ``EffectReceipt`` validado por su
        propio contrato, preservando la transición dead_letter -> completed.
        """
        # Keep the real Pydantic receipt contract at the mutation boundary.
        # Read-only queue initialization does not require the API dependency.
        from triade.runtime.effect_receipt import EffectReceipt

        if not isinstance(receipt, EffectReceipt):
            return False
        if not receipt.verified or receipt.postcondition.get("passed") is not True:
            return False
        now = _iso()
        result_ref = receipt.evidence_refs[0]
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """SELECT lease_generation,last_error FROM autonomous_tasks
                WHERE task_id=? AND status='dead_letter'""",
                (task_id,),
            ).fetchone()
            receipt_error = "El handler afirmó un efecto sin recibo verificable"
            historical_receipt_failure = bool(
                row
                and conn.execute(
                    """SELECT 1 FROM autonomous_task_transitions
                    WHERE task_id=? AND to_status='retry_wait' AND reason=? LIMIT 1""",
                    (task_id, receipt_error),
                ).fetchone()
            )
            if row is None or (
                str(row["last_error"]) != receipt_error
                and not (
                    str(row["last_error"]) == "expired_lease_attempts_exhausted"
                    and historical_receipt_failure
                )
            ):
                conn.commit()
                return False
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status='completed',result_ref=?,
                last_error=NULL,retry_after=NULL,worker_id=NULL,lease_acquired_at=NULL,
                lease_expires_at=NULL,heartbeat_at=NULL,updated_at=?
                WHERE task_id=? AND status='dead_letter'""",
                (result_ref, now, task_id),
            ).rowcount
            if changed:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,NULL,?,'dead_letter','completed',?,?)""",
                    (
                        task_id,
                        int(row["lease_generation"]),
                        "verified_effect_receipt_reconciliation",
                        now,
                    ),
                )
            conn.commit()
        return changed == 1

    def fail(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        error: str,
        *,
        base_delay_seconds: int = 30,
    ) -> dict[str, Any]:
        task = self.get(task_id)
        if (
            not task
            or task.get("worker_id") != worker_id
            or int(task.get("lease_generation") or -1) != lease_generation
        ):
            return {"status": "not_owner"}
        dead = int(task["attempt"]) >= int(task["max_attempts"])
        status = "dead_letter" if dead else "retry_wait"
        retry = (
            None
            if dead
            else _iso(
                _now()
                + timedelta(
                    seconds=base_delay_seconds * (2 ** max(0, int(task["attempt"]) - 1))
                )
            )
        )
        transitioned = self._transition(
            task_id,
            worker_id,
            lease_generation,
            status,
            reason=error[:2000],
            retry_after=retry,
        )
        if not transitioned:
            return {"status": "not_owner"}
        return self.get(task_id) or {}

    def _terminal_transition(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        status: str,
        *,
        reason: str | None = None,
        result_ref: str | None = None,
    ) -> bool:
        if status not in TERMINAL:
            raise ValueError(f"unknown_terminal_status:{status}")
        return self._transition(
            task_id,
            worker_id,
            lease_generation,
            status,
            reason=reason,
            result_ref=result_ref,
        )

    def _transition(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        status: str,
        *,
        reason: str | None = None,
        result_ref: str | None = None,
        retry_after: str | None = None,
    ) -> bool:
        if status not in ALL_STATES:
            raise ValueError(f"unknown_status:{status}")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _iso()
            current = conn.execute(
                """SELECT status FROM autonomous_tasks
                WHERE task_id=? AND worker_id=? AND lease_generation=?
                AND lease_expires_at>?""",
                (task_id, worker_id, lease_generation, now),
            ).fetchone()
            if current is None or str(current["status"]) not in {"leased", "running"}:
                conn.commit()
                return False
            previous = str(current["status"])
            changed = conn.execute(
                """UPDATE autonomous_tasks SET status=?,retry_after=?,last_error=?,result_ref=?,
                lease_expires_at=NULL,updated_at=? WHERE task_id=? AND worker_id=?
                AND lease_generation=? AND status IN ('leased','running')""",
                (
                    status,
                    retry_after,
                    reason,
                    result_ref,
                    now,
                    task_id,
                    worker_id,
                    lease_generation,
                ),
            ).rowcount
            if changed == 1:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,result_ref,created_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (
                        task_id,
                        worker_id,
                        lease_generation,
                        previous,
                        status,
                        reason,
                        result_ref,
                        now,
                    ),
                )
            conn.commit()
        return changed == 1

    def recover_expired(self) -> list[str]:
        """Devuelve a la cola las tareas cuyo lease venció.

        `recovered` es un estado **activo**: la tarea vuelve a estar en juego.
        Pero `claim_next_task` exige `attempt < max_attempts`, así que una tarea
        que agotó los intentos y aterriza aquí ya no la puede tomar nadie —y, al
        seguir contando como activa, bloquea `enqueue()` por dedup de
        `(task_type, payload_hash)` para siempre—.

        Eso paró los backups: el 2026-08-03 un `encrypted_backup` acabó en
        `recovered` con 3/3 intentos. Su payload es estable, así que cada ciclo
        del planificador volvía a proponerlo, el dedup encontraba el atascado y
        devolvía ese en lugar de encolar uno nuevo. Cuatro días y medio sin una
        sola copia, sin que nada fallara a la vista. A `pulse_check` le pasó lo
        mismo por la misma razón: payload estable.

        Con los intentos agotados el destino correcto es `dead_letter`, que es
        terminal y sí se ve. Recuperar sin mirar los intentos convertía un fallo
        en un bloqueo silencioso.
        """
        now = _iso()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            # Barrido de las que ya quedaron atascadas antes de esta regla. Son
            # inalcanzables por definición —`claim_next_task` las descarta—, así
            # que darlas por terminadas no pierde trabajo: lo que hace es soltar
            # el dedup que tenía secuestrado a su `task_type`. Sin esto, las 8
            # tareas del 2026-08-03 seguirían bloqueando `encrypted_backup` y
            # `pulse_check` para siempre.
            conn.execute(
                """UPDATE autonomous_tasks SET status='dead_letter',
                last_error='expired_lease_attempts_exhausted',updated_at=?
                WHERE status='recovered' AND attempt>=max_attempts""",
                (now,),
            )
            rows = conn.execute(
                """SELECT task_id, attempt, max_attempts FROM autonomous_tasks
                WHERE status IN ('leased','running') AND lease_expires_at<=?""",
                (now,),
            ).fetchall()
            reclaimable = [
                str(row["task_id"])
                for row in rows
                if int(row["attempt"] or 0) < int(row["max_attempts"] or 0)
            ]
            exhausted = [
                str(row["task_id"])
                for row in rows
                if int(row["attempt"] or 0) >= int(row["max_attempts"] or 0)
            ]
            if reclaimable:
                placeholders = ",".join("?" for _ in reclaimable)
                conn.execute(
                    f"""UPDATE autonomous_tasks SET status='recovered',worker_id=NULL,lease_acquired_at=NULL,
                    lease_expires_at=NULL,heartbeat_at=NULL,last_error='expired_lease_recovered',updated_at=?
                    WHERE task_id IN ({placeholders})""",
                    (now, *reclaimable),
                )
            if exhausted:
                placeholders = ",".join("?" for _ in exhausted)
                conn.execute(
                    f"""UPDATE autonomous_tasks SET status='dead_letter',worker_id=NULL,lease_acquired_at=NULL,
                    lease_expires_at=NULL,heartbeat_at=NULL,
                    last_error='expired_lease_attempts_exhausted',updated_at=?
                    WHERE task_id IN ({placeholders})""",
                    (now, *exhausted),
                )
            conn.commit()
        return [str(row["task_id"]) for row in rows]

    def recover_orphaned_tasks(
        self,
        lock_file: Path | None = None,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Recupera tareas huérfanas de autonomous_tasks tras reinicio del worker.

        Tratamiento por estado:
        - leased: → recovered si lock stale/inexistente o lease expirado
        - running: completed con conjunto canónico verificado; dead_letter sin evidencia
        - retry_wait: preserva status, attempt, retry_after, last_error
        - deferred: preserva status, retry_after
        - completion_uncertain: reconcilia artifacts existentes; mantiene si ambiguo

        Nunca:
        - resetea attempt a 0
        - borra last_error
        - convierte retry_wait/deferred a pending
        - toca tareas con propietario vivo
        """
        now = now or datetime.now(UTC)
        now_iso = _iso(now)

        result: dict[str, Any] = {
            "leased_recovered": 0,
            "running_recovered": 0,
            "running_uncertain": 0,
            "retry_wait_preserved": 0,
            "deferred_preserved": 0,
            "uncertain_completed": 0,
            "uncertain_quarantined": 0,
            "fencing_invalidated": 0,
        }

        # ── 1. Verificar propietario vivo ──────────────────────────
        if lock_file and lock_file.exists():
            from triade.runtime.process_lock import RuntimeProcessLock

            inspection = RuntimeProcessLock.inspect(lock_file)
            if inspection.status == "live":
                return {"status": "live_owner", "pid": inspection.pid, **result}

        # ── 2. Reconciliar completion_uncertain existentes ──────────
        reconciled = self.reconcile_uncertain_completions()
        result["uncertain_completed"] = reconciled["completed"]
        # "Cuarentenadas" son ahora las que se cerraron como `dead_letter` por no
        # tener artefacto. Antes esta cifra contaba las que se quedaban en limbo,
        # que es precisamente lo que ya no ocurre.
        result["uncertain_quarantined"] = reconciled["dead_lettered"]

        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")

            def _record(
                task_id: str,
                worker_id: str | None,
                lease_gen: int,
                from_st: str,
                to_st: str,
                reason: str,
            ) -> None:
                conn.execute(
                    """INSERT INTO autonomous_task_transitions
                    (task_id,worker_id,lease_generation,from_status,to_status,reason,created_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    (task_id, worker_id, lease_gen, from_st, to_st, reason, now_iso),
                )

            # ── 3. leased ──────────────────────────────────────────
            for row in conn.execute(
                """SELECT task_id,worker_id,lease_generation,lease_expires_at,attempt,
                         max_attempts,last_error,heartbeat_at
                 FROM autonomous_tasks WHERE status='leased'"""
            ).fetchall():
                tid = str(row["task_id"])
                wid = str(row["worker_id"]) if row["worker_id"] else None
                lgen = int(row["lease_generation"])
                expires = row["lease_expires_at"]
                expired = expires and expires <= now_iso

                if not expired:
                    conn.commit()
                    return {
                        "status": "live_lease",
                        "lease_expires_at": expires,
                        **result,
                    }

                # Mismo motivo que en `recover_expired`: sin intentos, `recovered`
                # es una vía muerta que además bloquea el dedup de su tipo.
                agotada = int(row["attempt"] or 0) >= int(row["max_attempts"] or 0)
                destino = "dead_letter" if agotada else "recovered"
                conn.execute(
                    f"""UPDATE autonomous_tasks SET status='{destino}',
                    worker_id=NULL,lease_acquired_at=NULL,lease_expires_at=NULL,
                    heartbeat_at=NULL,updated_at=?
                    WHERE task_id=? AND status='leased'""",
                    (now_iso, tid),
                )
                _record(
                    tid,
                    wid,
                    lgen,
                    "leased",
                    destino,
                    "orphaned_lease_attempts_exhausted"
                    if agotada
                    else "orphaned_lease_recovered",
                )
                result["leased_recovered"] += 1
                result["fencing_invalidated"] += 1

            # ── 4. running ─────────────────────────────────────────
            for row in conn.execute(
                """SELECT * FROM autonomous_tasks WHERE status='running'"""
            ).fetchall():
                tid = str(row["task_id"])
                wid = str(row["worker_id"]) if row["worker_id"] else None
                lgen = int(row["lease_generation"])
                expires = row["lease_expires_at"]
                expired = expires and expires <= now_iso

                if not expired:
                    conn.commit()
                    return {
                        "status": "live_lease",
                        "lease_expires_at": expires,
                        **result,
                    }

                ref = str(row["result_ref"] or "")
                has_artifact = bool(ref and Path(ref).is_file())
                verified = has_artifact and self._verify_published_bundle(
                    self._decode(row), wid or "", lgen, ref
                )

                if verified:
                    conn.execute(
                        """UPDATE autonomous_tasks SET status='completed',
                        lease_expires_at=NULL,updated_at=?
                        WHERE task_id=? AND status='running' AND result_ref=?""",
                        (now_iso, tid, ref),
                    )
                    _record(
                        tid,
                        wid,
                        lgen,
                        "running",
                        "completed",
                        "canonical_bundle_verified_during_recovery",
                    )
                    result["running_recovered"] += 1
                else:
                    reason = (
                        "recovery:invalid_completion_bundle"
                        if has_artifact
                        else "recovery:no_artifact_found"
                    )
                    conn.execute(
                        """UPDATE autonomous_tasks SET status='dead_letter',
                        last_error=COALESCE(last_error||'; ','')||?,
                        lease_expires_at=NULL,updated_at=?
                        WHERE task_id=? AND status='running'""",
                        (reason, now_iso, tid),
                    )
                    _record(tid, wid, lgen, "running", "dead_letter", reason)
                    result["running_uncertain"] += 1
                    result["uncertain_quarantined"] += 1
                result["fencing_invalidated"] += 1

            # ── 5. retry_wait: preservar, solo limpiar owner ───────
            for row in conn.execute(
                """SELECT task_id,worker_id,lease_generation,attempt,
                         retry_after,last_error
                 FROM autonomous_tasks WHERE status='retry_wait'"""
            ).fetchall():
                tid = str(row["task_id"])
                wid = str(row["worker_id"]) if row["worker_id"] else None
                lgen = int(row["lease_generation"])
                if wid:
                    conn.execute(
                        """UPDATE autonomous_tasks SET worker_id=NULL,
                        lease_acquired_at=NULL,lease_expires_at=NULL,
                        heartbeat_at=NULL,updated_at=?
                        WHERE task_id=? AND status='retry_wait'""",
                        (now_iso, tid),
                    )
                    _record(
                        tid,
                        wid,
                        lgen,
                        "retry_wait",
                        "retry_wait",
                        "stale_ownership_cleaned",
                    )
                result["retry_wait_preserved"] += 1

            # ── 6. deferred: preservar, solo limpiar owner ────────
            for row in conn.execute(
                """SELECT task_id,worker_id,lease_generation,
                         retry_after,last_error
                 FROM autonomous_tasks WHERE status='deferred'"""
            ).fetchall():
                tid = str(row["task_id"])
                wid = str(row["worker_id"]) if row["worker_id"] else None
                lgen = int(row["lease_generation"])
                if wid:
                    conn.execute(
                        """UPDATE autonomous_tasks SET worker_id=NULL,
                        lease_acquired_at=NULL,lease_expires_at=NULL,
                        heartbeat_at=NULL,updated_at=?
                        WHERE task_id=? AND status='deferred'""",
                        (now_iso, tid),
                    )
                    _record(
                        tid,
                        wid,
                        lgen,
                        "deferred",
                        "deferred",
                        "stale_ownership_cleaned",
                    )
                result["deferred_preserved"] += 1

            # ── 7. completion_uncertain restantes (no reconciliables) ──
            for row in conn.execute(
                """SELECT task_id,worker_id,lease_generation,result_ref
                 FROM autonomous_tasks WHERE status='completion_uncertain'"""
            ).fetchall():
                ref = str(row["result_ref"] or "")
                if not ref or not Path(ref).is_file():
                    result["uncertain_quarantined"] += 1

            conn.commit()

        result["status"] = "recovered"
        return result

    def get(self, task_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM autonomous_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return self._decode(row) if row else None

    def _owned_update(
        self,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        assignment: str,
        values: tuple[Any, ...],
    ) -> bool:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                f"UPDATE autonomous_tasks SET {assignment} WHERE task_id=? AND worker_id=? AND lease_generation=? AND status IN ('leased','running') AND lease_expires_at>?",
                (*values, task_id, worker_id, lease_generation, _iso()),
            ).rowcount
            conn.commit()
        return changed == 1

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json") or "{}")
        return item

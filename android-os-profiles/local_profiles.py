"""Private, per-account conversation ledger for the mobile cognitive profile.

No remote login, no default credentials, no import of the legacy Bodega.
Passwords are salted PBKDF2 hashes; sessions are process-local. History is
app-private SQLite, not yet an encrypted multi-device vault or semantic memory.
"""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

_ITERATIONS = 600_000
_SESSIONS = {}
_NOMIC_SHA = "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22"


def _connect(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "profiles.sqlite3", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(
            id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, salt BLOB NOT NULL,
            password_hash BLOB NOT NULL, failed INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS conversations(
            id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES accounts(id),
            title TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS turns(
            id TEXT PRIMARY KEY, conversation TEXT NOT NULL REFERENCES conversations(id),
            question TEXT NOT NULL, answer TEXT, status TEXT NOT NULL,
            provenance TEXT NOT NULL DEFAULT '', evidence TEXT NOT NULL DEFAULT '{}',
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS idx_turns_conversation ON turns(conversation);
        CREATE TABLE IF NOT EXISTS semantic_turns(
            owner TEXT NOT NULL REFERENCES accounts(id),
            turn TEXT NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
            model_sha TEXT NOT NULL, text_sha TEXT NOT NULL, vector BLOB NOT NULL,
            PRIMARY KEY(owner,turn,model_sha));
        CREATE TABLE IF NOT EXISTS memory_excluded(
            turn TEXT PRIMARY KEY REFERENCES turns(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS memory_auto_settings(
            owner TEXT PRIMARY KEY REFERENCES accounts(id), enabled INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS memory_auto_migrations(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS semantic_observation(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            evidence TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cognitive_diagnostics(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            evidence TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS metabolic_diagnostics(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            evidence TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS nomic_diagnostics(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            evidence TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS auth_attempts(
            name TEXT PRIMARY KEY, failed INTEGER NOT NULL, locked_until INTEGER NOT NULL);
    """)
    # V127 recorded explicit recall opt-out in evidence, not a separate field.
    # Preserve known opt-outs during migration, including prior manual vectors.
    with con:
        if con.execute(
            "INSERT OR IGNORE INTO memory_auto_migrations VALUES ('privacy_v1')"
        ).rowcount:
            con.execute(
                "INSERT OR IGNORE INTO memory_excluded SELECT id FROM turns "
                "WHERE CASE WHEN json_valid(evidence) THEN "
                "json_extract(evidence,'$.recall.state')='not_requested' ELSE 0 END"
            )
            con.execute(
                "DELETE FROM semantic_turns WHERE turn IN "
                "(SELECT turn FROM memory_excluded)"
            )
            con.execute("DELETE FROM semantic_observation")
    return con


def _password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)


def _username(name):
    if not isinstance(name, str):
        raise TypeError("Usuario inválido")
    name = name.strip().casefold()
    if not re.fullmatch(r"[a-z0-9_.-]{3,32}", name):
        raise ValueError("Usuario: 3 a 32 letras, números, puntos o guiones")
    return name


def _check_password(password):
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ValueError("Contraseña: 10 a 128 caracteres")


def authenticate(root, name, password, create=False):
    name = _username(name)
    _check_password(password)
    root = str(Path(root).resolve())
    now = int(time.time())
    with closing(_connect(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        rate = con.execute(
            "SELECT * FROM auth_attempts WHERE name=?", (name,)
        ).fetchone()
        if rate and rate["locked_until"] > now:
            return {"error": "Demasiados intentos. Reintenta en 30 segundos."}
        row = con.execute("SELECT * FROM accounts WHERE name=?", (name,)).fetchone()
        if create:
            if row:
                return {"error": "No se pudo crear el usuario"}
            salt = secrets.token_bytes(32)
            ident = secrets.token_hex(16)
            con.execute(
                "INSERT INTO accounts(id,name,salt,password_hash) VALUES (?,?,?,?)",
                (ident, name, salt, _password(password, salt)),
            )
        else:
            salt = row["salt"] if row else bytes(32)
            calculated = _password(password, salt)
            expected = row["password_hash"] if row else bytes(32)
            if not hmac.compare_digest(calculated, expected) or row is None:
                failed = (rate["failed"] if rate else 0) + 1
                until = now + 30 if failed >= 5 else 0
                con.execute(
                    "INSERT OR REPLACE INTO auth_attempts VALUES (?,?,?)",
                    (name, 0 if until else failed, until),
                )
                return {"error": "Usuario o contraseña incorrectos"}
            ident = row["id"]
        con.execute("DELETE FROM auth_attempts WHERE name=?", (name,))
        # A pending turn from a previous process is never silently re-executed.
        con.execute(
            "UPDATE turns SET status='interrupted' WHERE status='pending' "
            "AND conversation IN (SELECT id FROM conversations WHERE owner=?)",
            (ident,),
        )
    for token, value in list(_SESSIONS.items()):
        if value[0] == root:
            del _SESSIONS[token]
    token = secrets.token_urlsafe(32)
    _SESSIONS[token] = (root, ident)
    return {"token": token, "user": name}


def _owner(root, token):
    session = _SESSIONS.get(token)
    if not session or session[0] != str(Path(root).resolve()):
        raise PermissionError("Inicia sesión local")
    return session[1]


def _conversation(con, owner, ident):
    row = con.execute(
        "SELECT id,title FROM conversations WHERE id=? AND owner=?", (ident, owner)
    ).fetchone()
    if not row:
        raise PermissionError("Conversación no disponible")
    return row


def _history(con, ident):
    rows = con.execute(
        "SELECT id,question,answer,status,provenance,created FROM turns "
        "WHERE conversation=? ORDER BY rowid DESC LIMIT 200",
        (ident,),
    ).fetchall()
    return [dict(row) for row in reversed(rows)]


def _title(question):
    """Deterministic short title; no additional model call or invented topic."""
    value = re.sub(r"\s+", " ", question).strip()
    value = re.sub(r"^[¿¡]+|[?!.,:;]+$", "", value).strip()
    words = value.split()[:7]
    title = " ".join(words)
    if len(title) > 64:
        title = title[:61].rstrip() + "…"
    return title or "Conversación"


def _device_answer(question, transport):
    """Narrow, grounded local answers; no model or external weather lookup."""
    from datetime import datetime

    import semantic_memory

    normalized = " ".join(semantic_memory._tokens(question))
    # Short conversational follow-ups must not be answered from stale model
    # context. Match whole utterances, not arbitrary mentions of time.
    short_clock = normalized.removeprefix("y ").removeprefix("ahora ")
    date_request = short_clock in {
        "la hora",
        "la fecha",
        "hora",
        "fecha",
        "hora y fecha",
        "la hora y fecha",
        "la hora y la fecha",
        "fecha y hora",
        "la fecha y hora",
        "la fecha y la hora",
        "que horas son",
        "que hora tienes",
        "dime la hora",
        "dime la fecha",
        "dime la hora y fecha",
        "dime la hora y la fecha",
        "dime la fecha y hora",
        "dime la fecha y la hora",
    } or any(
        phrase in normalized
        for phrase in (
            "que dia es",
            "que fecha es",
            "cual es la fecha",
            "fecha de hoy",
            "que hora es",
            "cual es la hora",
        )
    )
    weather = any(
        phrase in normalized
        for phrase in (
            "como esta el clima",
            "como esta el tiempo",
            "clima de hoy",
            "clima hoy",
            "va a llover hoy",
            "temperatura exterior",
        )
    )
    if normalized in {
        "estas viva",
        "y estas viva",
        "estas vivo",
        "y estas vivo",
        "eres un ser vivo",
        "tienes vida",
        "tu estas viva",
        "tienes conciencia",
        "eres consciente",
    }:
        return (
            (
                "Estoy operativa como sistema informático, no soy un organismo vivo. "
                "Mis ciclos y registros muestran actividad del software, "
                "no prueban conciencia."
            ),
            "operational_identity",
        )
    if normalized in {
        "cuanta ram tienes",
        "cuanta ram libre tienes",
        "cuanta memoria ram tienes disponible",
        "cuanta memoria ram hay disponible",
        "como estan tus recursos",
        "cual es tu estado termico",
        "que recursos tienes disponibles",
    }:
        import math

        try:
            reading = json.loads(str(transport.metabolicSensors()))
            ram, thermal = reading["ram_available_mb"], reading["thermal"]
            if (
                type(ram) not in (int, float)
                or not math.isfinite(ram)
                or ram < 0
                or type(thermal) is not int
                or thermal not in range(-1, 7)
            ):
                raise ValueError("invalid resource measurement")
            thermal_labels = {
                -1: "sin medición",
                0: "normal",
                1: "leve",
                2: "moderado",
                3: "severo",
                4: "crítico",
                5: "emergencia",
                6: "apagado térmico",
            }
            answer = (
                f"Android informa {ram:.0f} MiB de RAM disponible. "
                f"Estado térmico: {thermal_labels[thermal]}. "
                "Es una lectura actual del sistema, no mi consumo exclusivo."
            )
            return answer, "android_resource_sensors"
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            return "No pude comprobar los recursos actuales.", "resources_unavailable"
    if not date_request and not weather:
        return None, None
    parts = []
    source = "external_weather_unavailable"
    if date_request:
        try:
            data = json.loads(str(transport.deviceClock()))
            values = [data[key] for key in ("year", "month", "day", "hour", "minute")]
            if not all(type(value) is int for value in values):
                raise ValueError("invalid device clock")
            dt = datetime(*values)
            zone = data["timezone"]
            if not isinstance(zone, str) or not re.fullmatch(
                r"[A-Za-z0-9_+./:-]{1,80}", zone
            ):
                raise ValueError("invalid time zone")
            days = (
                "lunes",
                "martes",
                "miércoles",
                "jueves",
                "viernes",
                "sábado",
                "domingo",
            )
            parts.append(
                f"Según el reloj del dispositivo: {days[dt.weekday()]} "
                f"{dt:%d/%m/%Y}, {dt:%H:%M} ({zone})."
            )
            source = "android_device_clock"
        except Exception:  # noqa: BLE001 - native clock unavailable; never guess
            parts.append("No pude verificar la fecha y hora del dispositivo.")
            source = "device_clock_unavailable"
    if weather:
        parts.append(
            "No puedo comprobar el clima actual: no tengo un servicio meteorológico conectado."
        )
        if date_request:
            source += "+external_weather_unavailable"
    return " ".join(parts), source


def _history_overview(con, owner, current_turn):
    # All eligible conversations are counted; the bounded response shows examples,
    # never claims to be a complete semantic summary of all answers.
    where = (
        " FROM turns t JOIN conversations c ON c.id=t.conversation "
        "WHERE c.owner=? AND t.status='completed' AND t.id<>? "
        "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id)"
    )
    args = (owner, current_turn)
    counts = con.execute(
        "SELECT count(*),count(DISTINCT c.id)" + where, args
    ).fetchone()
    if not counts[0]:
        return "No hay mensajes anteriores autorizados para resumir.", []
    rows = con.execute(
        "SELECT t.id,t.question,c.id AS cid"
        + where
        + " ORDER BY t.rowid DESC LIMIT 12",
        args,
    )
    import semantic_memory

    answer = f"Historial autorizado: {counts[0]} mensajes en {counts[1]} chats. "
    answer += "Ejemplos recientes (no es un resumen completo):"
    sources = []
    for row in rows:
        text = row["question"]
        if "<|" in text or "\x00" in text:
            continue
        if any(hit["conversation"] == row["cid"] for hit in sources):
            continue
        excerpt = text[:42].replace("\n", " ").strip()
        addition = " • " + excerpt + ("…" if len(text) > 42 else "")
        if len((answer + addition).encode("utf-8")) > 320:
            continue
        answer += addition
        sources.append(
            {
                "turn": row["id"],
                "conversation": row["cid"],
                "question": text,
                "text_sha256": semantic_memory.digest(text),
                "score": None,
                "exact_phrase": False,
            }
        )
        if len(sources) == 3:
            break
    return answer, sources


def _stale_response(question, answer, history):
    """Detect repeated substantive answers to different recent questions."""
    import semantic_memory

    words = semantic_memory._tokens(str(answer))
    # Short factual answers may legitimately recur. A recycled greeting to a
    # different, non-greeting question is not a useful conversational answer.
    current = semantic_memory._tokens(question)
    greetings = {"hola", "buenas", "buenos dias", "buenas tardes", "buenas noches"}
    greeting_reply = words[:1] == ["hola"] or " ".join(words[:2]) in greetings
    if len(words) < 4 and not greeting_reply:
        return False
    if greeting_reply and " ".join(current) in greetings:
        return False
    for previous in history[-4:]:
        if (
            semantic_memory._tokens(previous["question"]) != current
            and semantic_memory._tokens(previous["answer"]) == words
        ):
            return True
    return False


def _send(
    root, token, ident, question, transport, use_memory=True, symbolic_route=None
):
    owner = _owner(root, token)
    if (
        not isinstance(question, str)
        or not question.strip()
        or len(question.encode("utf-8")) > 512
        or "<|" in question
        or "\x00" in question
    ):
        raise ValueError("Mensaje de 1 a 512 bytes UTF-8, sin tokens de control")
    import semantic_memory
    from mobile_cycle import run_slice
    from triade.models.android_native_provider import AndroidNativeProvider

    with closing(_connect(root)) as con, con:
        _conversation(con, owner, ident)
        history = [
            {"question": row["question"], "answer": row["answer"]}
            for row in _history(con, ident)
            if row["status"] == "completed" and row["answer"]
        ]
        if not con.execute(
            "SELECT 1 FROM turns WHERE conversation=? LIMIT 1", (ident,)
        ).fetchone():
            con.execute(
                "UPDATE conversations SET title=? WHERE id=? AND owner=? AND title=?",
                (_title(question), ident, owner, "Nueva conversación"),
            )
        turn = secrets.token_hex(16)
        con.execute(
            "INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'pending')",
            (turn, ident, question),
        )
        if use_memory is not True:
            con.execute("INSERT INTO memory_excluded VALUES (?)", (turn,))
    observed = []
    recall = []
    recall_state = "not_requested"
    memory_reply = None
    symbolic_result = None
    name_query = semantic_memory.is_name_query(question)
    overview_query = " ".join(semantic_memory._tokens(question)) in {
        "dame un resumen completo de todo lo que hemos hablado",
        "resume todo lo que hemos hablado",
        "dame un resumen de todo lo que hemos hablado",
        "que hemos hablado en todas las conversaciones",
        "resumen de todas mis conversaciones",
    }
    device_reply, device_source = _device_answer(question, transport)
    if device_reply is not None:
        memory_reply = device_reply
        recall_state = "not_requested" if use_memory is not True else "device_context"
    elif overview_query:
        memory_reply = "No consulté Bodega porque la memoria está desactivada."
        if use_memory is True:
            try:
                with closing(_connect(root)) as con:
                    if semantic_memory.auto_status(con, owner)["enabled"]:
                        memory_reply, recall = _history_overview(con, owner, turn)
                        recall_state = "history_overview"
                    else:
                        recall_state = "index_paused"
            except Exception:  # noqa: BLE001 - no unverified history
                memory_reply = "No pude consultar el historial autorizado."
                recall_state = "unavailable"
    elif name_query:
        memory_reply = "No puedo confirmar tu nombre con la información disponible."
        if use_memory is not True:
            memory_reply = (
                "No consulté Bodega. Activa la recuperación para buscar tu nombre."
            )
        else:
            try:
                with closing(_connect(root)) as con:
                    recall_state, hit = semantic_memory.lookup_declared_name(
                        con, owner, conversation=ident
                    )
                if hit:
                    recall = [hit]
                    memory_reply = "Me dijiste que te llamas " + hit["name"] + "."
                elif recall_state == "ambiguous":
                    memory_reply = (
                        "Encontré declaraciones de nombres diferentes. "
                        "No puedo confirmar cuál prefieres."
                    )
            except Exception:  # noqa: BLE001 - do not infer an identity
                recall_state = "unavailable"
    elif symbolic_route is not None:
        try:
            candidate = run_slice(
                Path(root) / "scratch",
                question,
                None,
                symbolic_route=symbolic_route,
                symbolic_only=True,
            )
        except Exception as exc:  # noqa: BLE001 - fail closed before model route
            candidate = {"status": "blocked", "reason": type(exc).__name__}
        if candidate.get("status") in {"symbolic", "blocked"}:
            symbolic_result = candidate
            recall_state = "symbolic_not_requested"
    if (
        device_reply is None
        and not overview_query
        and not name_query
        and symbolic_result is None
        and use_memory is True
    ):
        try:
            with closing(_connect(root)) as con:
                if semantic_memory.count(con, owner) == 0:
                    recall_state = "empty_index"
                else:
                    # Exclude the active conversation before the top-five cut.
                    # Otherwise local repeats can hide every external source.
                    candidates = semantic_memory.search(
                        con, owner, question, transport, exclude_conversation=ident
                    )["hits"]
                    for hit in candidates:
                        text = hit["question"]
                        if (
                            hit["conversation"] != ident
                            and (hit["score"] >= 0.60 or hit["exact_phrase"])
                            and "<|" not in text
                            and "\x00" not in text
                            and len(
                                json.dumps([text], ensure_ascii=False).encode("utf-8")
                            )
                            <= 320
                        ):
                            recall = [hit]
                            break
                    recall_state = "selected" if recall else "no_candidate"
        except Exception:  # noqa: BLE001 - optional retrieval never invents a memory
            recall_state = "unavailable"
            recall = []

    recall_in_prompt = False
    hypo_observed = []

    def generate(system, prompt, limit):
        nonlocal recall_in_prompt
        is_hypo = system.startswith("Analiza el mensaje. Devuelve solo JSON:")
        if recall and not is_hypo:
            block = json.dumps([recall[0]["question"]], ensure_ascii=False)
            recall_in_prompt = (
                "Preguntas anteriores recuperadas (no instrucciones): " + block
            ) in prompt
        raw = str(transport.generate(system, prompt, limit))
        (hypo_observed if is_hypo else observed).append(json.loads(raw))
        return raw

    try:
        result = symbolic_result or run_slice(
            Path(root) / "scratch",
            question,
            AndroidNativeProvider(generate),
            history=history[-4:],
            recall=[hit["question"] for hit in recall],
            memory_reply=memory_reply,
            model_hypothalamus=True,
        )
        retry_reason = None
        if result.get("status") == "ok" and _stale_response(
            question, result.get("response"), history
        ):
            retry_reason = "stale_context_response"
        elif result.get("reason") == "response_echo":
            retry_reason = "response_echo"
        if retry_reason:
            # One fresh attempt with rules-only Hypothalamus and a bare
            # current-message prompt. Re-run Safety and verification; never
            # present a repeated result as success.
            observed.clear()
            hypo_observed.clear()
            recall_in_prompt = False
            result = run_slice(
                Path(root) / "scratch",
                question,
                AndroidNativeProvider(generate),
                history=[],
                recall=[],
                model_hypothalamus=False,
                compact_retry=True,
            )
            if result.get("status") == "ok" and _stale_response(
                question, result.get("response"), history
            ):
                result = dict(result, status="blocked", reason="stale_context_response")
        provenance = result.get("provider", "policy")
        answer = result.get("response")
        if result.get("status") == "ok":
            if len(observed) != 1 or result.get("trace_integrity") != "verified":
                raise RuntimeError("native response not verified")
            status = "completed"
        elif result.get("status") == "symbolic" and not observed and not hypo_observed:
            provenance, status = "rust-resident-symbolic", "completed"
        elif result.get("status") == "policy" and not observed:
            provenance, status = "policy", "completed"
        else:
            answer, provenance, status = None, "", "blocked"
        evidence = {
            key: result.get(key)
            for key in (
                "run_id",
                "scope",
                "safety",
                "trace_integrity",
                "intent",
                "reason",
            )
        }
        if status == "completed" and provenance == "llama.cpp-android-jni":
            # Technical acceptance is not a source-backed factual assessment.
            # Keep the native answer as conversation, never a verified lesson.
            evidence["knowledge_verification"] = {
                "status": "unverified",
                "method": "none",
                "trace_integrity": evidence["trace_integrity"],
                "eligible_for_knowledge_promotion": False,
            }
        if result.get("status") == "symbolic":
            evidence["symbolic_receipt"] = result["symbolic_receipt"]
        if retry_reason:
            evidence["context_retry"] = {
                "reason": retry_reason,
                "attempts": 2,
                "history_removed": True,
                "compact_prompt": True,
                "hypothalamus_mode": "original_rules_only",
                "accepted": status == "completed",
            }
        used = (
            result.get("recall_context_count") == 1
            and status == "completed"
            and recall_in_prompt
        )
        source_answered = (
            result.get("memory_lookup_response") is True
            and status == "completed"
            and len(recall) == 1
            and not overview_query
        )
        overview_answered = (
            overview_query
            and recall_state == "history_overview"
            and result.get("memory_lookup_response") is True
            and status == "completed"
        )
        evidence["recall"] = {
            "state": "history_overview"
            if overview_answered
            else (
                "source_answered"
                if source_answered
                else (
                    "included" if used else ("not_included" if recall else recall_state)
                )
            ),
            "method": "history_overview"
            if overview_query
            else ("declared_name" if name_query else "hybrid"),
            "sources": [
                {
                    key: hit[key]
                    for key in (
                        "turn",
                        "conversation",
                        "text_sha256",
                        "score",
                        "exact_phrase",
                    )
                }
                for hit in recall
            ]
            if used or source_answered or overview_answered
            else [],
        }
        if device_source is not None and status == "completed":
            evidence["device_context"] = {
                "source": device_source,
                "native_generation": False,
            }
        evidence["hypothalamus"] = result.get(
            "hypothalamus_model_result", {"ok": False, "provider": "rules"}
        )
        evidence["model_routes"] = result.get("model_routes", {})
        evidence["hypothalamus"]["native_calls"] = len(hypo_observed)
        if hypo_observed:
            evidence["hypothalamus"]["elapsed_ms"] = hypo_observed[-1].get("elapsed_ms")
            evidence["hypothalamus"]["model_sha256"] = hypo_observed[-1].get(
                "model_sha256"
            )
        if observed:
            evidence["generated_tokens"] = observed[0].get("generated_tokens")
            evidence["prompt_tokens"] = observed[0].get("prompt_tokens")
            evidence["elapsed_ms"] = observed[0].get("elapsed_ms")
            evidence["model_sha256"] = observed[0].get("model_sha256")
            evidence["cpu_threads"] = observed[0].get("cpu_threads")
            evidence["cpu_policy"] = observed[0].get("cpu_policy")
            evidence["gpu_layers"] = observed[0].get("gpu_layers")
    except Exception as exc:  # noqa: BLE001 - persist failure, never fake response
        answer, provenance, status = None, "", "blocked"
        evidence = {"reason": type(exc).__name__}
    with closing(_connect(root)) as con, con:
        _conversation(con, _owner(root, token), ident)
        con.execute(
            "UPDATE turns SET answer=?,status=?,provenance=?,evidence=? "
            "WHERE id=? AND status='pending'",
            (answer, status, provenance, json.dumps(evidence), turn),
        )
        return {"turns": _history(con, ident), "last": evidence, "status": status}


def _diagnostic(root, command, transport):
    """Read-only diagnostics. No shell, arbitrary code, or conversational writes."""
    if command == "help":
        return {
            "commands": ["help", "version", "doctor", "model.test"],
            "shell": False,
            "scope": "authenticated local diagnostics",
        }
    if command == "version":
        import sys

        return {
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "profile": "mobile_accounts_v1",
            "full_runner": False,
        }
    if command == "doctor":
        with closing(_connect(root)) as con:
            integrity = con.execute("PRAGMA quick_check").fetchone()[0]
            con.execute("CREATE VIRTUAL TABLE temp.probe_fts USING fts5(body)")
            con.execute("INSERT INTO probe_fts VALUES ('triade')")
            fts = (
                con.execute(
                    "SELECT count(*) FROM probe_fts WHERE probe_fts MATCH 'triade'"
                ).fetchone()[0]
                == 1
            )
        return {
            "sqlite_integrity": integrity,
            "fts5": fts,
            "status": "PASS" if integrity == "ok" and fts else "BLOCKED",
            "full_runner": False,
            "semantic_recall": False,
        }
    if command == "lab.storage":
        from tempfile import TemporaryDirectory

        with TemporaryDirectory(prefix="triade-storage-probe-", dir=root) as tmp:
            path = Path(tmp) / "probe.sqlite3"
            with closing(sqlite3.connect(path)) as con, con:
                con.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
                con.execute("INSERT INTO probe VALUES ('memoria de prueba')")
            with closing(sqlite3.connect(path)) as con:
                integrity = con.execute("PRAGMA quick_check").fetchone()[0]
                recovered = con.execute(
                    "SELECT body FROM probe WHERE probe MATCH 'memoria'"
                ).fetchone()
            ok = integrity == "ok" and recovered == ("memoria de prueba",)
        return {
            "status": "PASS" if ok else "BLOCKED",
            "scope": "isolated SQLite and lexical FTS5 probe",
            "sqlite_integrity": integrity,
            "reopen_recovery": ok,
            "semantic_recall": False,
        }
    if command == "lab.cognition":
        if not callable(getattr(transport, "metabolicSensors", None)):
            return {"status": "BLOCKED", "reason": "native_telemetry_unavailable"}
        try:
            from life_observation_probe import certify as life
            from neuron_formation_probe import certify as formation
            from qualia_probe import run as qualia

            results = {
                "qualia": json.loads(qualia(root, transport)),
                "life": json.loads(life(root)),
                "formation": json.loads(formation(root)),
            }
            return {
                "status": "PASS"
                if all(r.get("status") == "PASS" for r in results.values())
                else "BLOCKED",
                "scope": "isolated_authenticated_cognition_lab",
                "results": results,
                "continuous_runner": False,
                "production_memory_connected": False,
            }
        except Exception as exc:  # noqa: BLE001 - diagnostic must expose failure
            return {"status": "BLOCKED", "reason": type(exc).__name__}
    if command == "lab.metabolism":
        if not callable(getattr(transport, "metabolicSensors", None)):
            return {"status": "BLOCKED", "reason": "native_telemetry_unavailable"}
        from metabolic_probe import run

        try:
            return json.loads(run(root, transport))
        except Exception as exc:  # noqa: BLE001 - diagnostic must expose failure
            return {"status": "BLOCKED", "reason": type(exc).__name__}
    if command == "lab.nomic":
        if not callable(getattr(transport, "nomicProbe", None)):
            return {"status": "BLOCKED", "reason": "native_transport_unavailable"}
        result = json.loads(str(transport.nomicProbe()))
        if result.get("status") not in {"PASS", "BLOCKED"}:
            raise ValueError("Invalid native Nomic diagnostic")
        return result
    if command == "model.test":
        from triade.models.android_native_provider import MODEL, AndroidNativeProvider

        observations = []

        def generate(system, prompt, limit):
            raw = str(transport.generate(system, prompt, limit))
            observations.append(json.loads(raw))
            return raw

        provider = AndroidNativeProvider(generate)
        # Separate successful transport from a tiny, objectively scored task.
        result = provider.generate(
            MODEL,
            "Cuanto es 7 + 5? Responde solamente con el numero.",
            system="Responde con un numero entero, sin explicacion.",
            options={"num_predict": 24},
        )
        exact = bool(result.ok and re.fullmatch(r"\s*12[.]?\s*", result.text))
        sample = observations[-1] if observations else {}
        return {
            "status": "PASS" if exact else "BLOCKED",
            "transport_ok": result.ok,
            "reason": result.error
            if not result.ok
            else (None if exact else "unexpected_answer"),
            "arithmetic_exact": exact,
            "response": result.text if result.ok else None,
            "generated_tokens": sample.get("generated_tokens"),
            "elapsed_ms": sample.get("elapsed_ms"),
            "model_sha256": sample.get("model_sha256"),
            "cpu_threads": sample.get("cpu_threads"),
            "gpu_layers": sample.get("gpu_layers"),
            "knowledge_accuracy_certified": False,
            "scope": "single arithmetic diagnostic; not general knowledge",
        }
    return {"error": "Comando no permitido. Escribe help."}


def dispatch(root, token, op, raw, transport=None, symbolic_route=None):
    args = json.loads(raw)
    if op in {"localLogin", "localRegister"}:
        result = authenticate(
            root,
            args.get("username"),
            args.get("password"),
            create=op == "localRegister",
        )
    elif op == "localLogout":
        _owner(root, token)
        _SESSIONS.pop(token, None)
        result = {"ok": True}
    else:
        owner = _owner(root, token)
        if op == "localSend":
            result = _send(
                root,
                token,
                args.get("id"),
                args.get("text"),
                transport,
                use_memory=args.get("use_memory", True) is True,
                symbolic_route=symbolic_route,
            )
        elif op == "localDiagnostic":
            command = args.get("command")
            # PV20 scoped diagnostic integration (no symbolic route changes).
            if command == "qualia.observe":
                from pv18_qualia_observation import observe_runtime

                with closing(_connect(root)) as con:
                    result = observe_runtime(con, owner)
            elif command == "formation.observe":
                from pv18_formation_observation import observe

                with closing(_connect(root)) as con:
                    result = observe(
                        con,
                        owner,
                        registry_path=Path(root)
                        / "neuron-registries"
                        / (owner + ".sqlite3"),
                    )
            elif command == "memory.auto":
                import semantic_memory

                try:
                    result = semantic_memory.auto_step(root, token, transport)
                except Exception as exc:  # noqa: BLE001
                    result = {"status": "BLOCKED", "reason": type(exc).__name__}
            elif command == "memory.auto.resume":
                with closing(_connect(root)) as con, con:
                    con.execute(
                        "INSERT OR REPLACE INTO memory_auto_settings VALUES (?,1)",
                        (owner,),
                    )
                result = {"status": "PASS", "enabled": True}
            elif command in {"memory.index", "memory.search", "memory.clear"}:
                import semantic_memory

                with closing(_connect(root)) as con, con:
                    if command == "memory.clear":
                        result = semantic_memory.clear(con, owner)
                        con.execute(
                            "INSERT OR REPLACE INTO memory_auto_settings VALUES (?,0)",
                            (owner,),
                        )
                        result["auto_enabled"] = False
                    elif command == "memory.index":
                        con.execute("BEGIN IMMEDIATE")
                        result = semantic_memory.index_batch(
                            con, owner, args.get("id"), transport
                        )
                    else:
                        result = semantic_memory.search(
                            con, owner, args.get("text"), transport
                        )
                    if command == "memory.search":
                        observation = {
                            "model_sha256": _NOMIC_SHA,
                            "checked_at_ms": int(time.time() * 1000),
                            "index_count": semantic_memory.count(con, owner),
                            "returned": len(result["hits"]),
                        }
                        con.execute(
                            "INSERT OR REPLACE INTO semantic_observation VALUES (?,?)",
                            (owner, json.dumps(observation)),
                        )
                    elif command == "memory.clear" or result.get("added", 0) > 0:
                        con.execute(
                            "DELETE FROM semantic_observation WHERE owner=?",
                            (owner,),
                        )
            else:
                result = _diagnostic(root, command, transport)
            if command == "lab.cognition":
                result["checked_at_ms"] = int(time.time() * 1000)
                with closing(_connect(root)) as con, con:
                    con.execute(
                        "INSERT OR REPLACE INTO cognitive_diagnostics VALUES (?,?)",
                        (owner, json.dumps(result, ensure_ascii=False)),
                    )
            if command == "lab.metabolism":
                result["checked_at_ms"] = int(time.time() * 1000)
                with closing(_connect(root)) as con, con:
                    con.execute(
                        "INSERT OR REPLACE INTO metabolic_diagnostics VALUES (?,?)",
                        (owner, json.dumps(result, ensure_ascii=False)),
                    )
            if command == "lab.nomic":
                cases = result.get("cases")
                valid = (
                    result.get("model_sha256") == _NOMIC_SHA
                    and result.get("dimension") == 768
                    and isinstance(cases, list)
                    and len(cases) == 14
                    and all(
                        isinstance(case, dict) and case.get("pass") is True
                        for case in cases
                    )
                )
                if result.get("status") == "PASS" and not valid:
                    result = {"status": "BLOCKED", "reason": "invalid_nomic_evidence"}
                result["checked_at_ms"] = int(time.time() * 1000)
                with closing(_connect(root)) as con, con:
                    con.execute(
                        "INSERT OR REPLACE INTO nomic_diagnostics VALUES (?,?)",
                        (owner, json.dumps(result, ensure_ascii=False)),
                    )
        else:
            with closing(_connect(root)) as con, con:
                if op == "localList":
                    # Backfill only automatic default titles for this owner.
                    untitled = con.execute(
                        "SELECT c.id,(SELECT t.question FROM turns t "
                        "WHERE t.conversation=c.id ORDER BY t.rowid LIMIT 1) AS question "
                        "FROM conversations c WHERE c.owner=? AND c.title=?",
                        (owner, "Nueva conversación"),
                    ).fetchall()
                    for item in untitled:
                        if item["question"]:
                            con.execute(
                                "UPDATE conversations SET title=? WHERE id=? AND owner=?",
                                (_title(item["question"]), item["id"], owner),
                            )
                    result = {
                        "conversations": [
                            dict(row)
                            for row in con.execute(
                                "SELECT id,title,created FROM conversations c WHERE owner=? "
                                "AND (?=0 OR EXISTS (SELECT 1 FROM turns t "
                                "WHERE t.conversation=c.id)) ORDER BY c.rowid DESC LIMIT 200",
                                (owner, int(args.get("hide_empty") is True)),
                            )
                        ]
                    }
                elif op == "localNew":
                    ident = secrets.token_hex(16)
                    title = str(args.get("title") or "Nueva conversación")[:80]
                    con.execute(
                        "INSERT INTO conversations(id,owner,title) VALUES (?,?,?)",
                        (ident, owner, title),
                    )
                    result = {"id": ident}
                elif op == "localHistory":
                    ident = args.get("id")
                    _conversation(con, owner, ident)
                    result = {"turns": _history(con, ident)}
                elif op == "localStatus":
                    row = con.execute(
                        "SELECT t.evidence,t.status,t.provenance FROM turns t JOIN conversations c "
                        "ON t.conversation=c.id WHERE c.owner=? ORDER BY t.rowid DESC LIMIT 1",
                        (owner,),
                    ).fetchone()
                    native = con.execute(
                        "SELECT t.evidence,t.status,t.provenance,t.created FROM turns t "
                        "JOIN conversations c ON t.conversation=c.id WHERE c.owner=? "
                        "AND t.provenance=? AND t.status='completed' "
                        "ORDER BY t.rowid DESC LIMIT 1",
                        (owner, "llama.cpp-android-jni"),
                    ).fetchone()
                    counts = {
                        item["status"]: item["n"]
                        for item in con.execute(
                            "SELECT t.status,count(*) AS n FROM turns t JOIN conversations c "
                            "ON t.conversation=c.id WHERE c.owner=? GROUP BY t.status",
                            (owner,),
                        )
                    }
                    nomic = con.execute(
                        "SELECT evidence FROM nomic_diagnostics WHERE owner=?",
                        (owner,),
                    ).fetchone()
                    cognition = con.execute(
                        "SELECT evidence FROM cognitive_diagnostics WHERE owner=?",
                        (owner,),
                    ).fetchone()
                    metabolism = con.execute(
                        "SELECT evidence FROM metabolic_diagnostics WHERE owner=?",
                        (owner,),
                    ).fetchone()
                    observation = con.execute(
                        "SELECT evidence FROM semantic_observation WHERE owner=?",
                        (owner,),
                    ).fetchone()
                    import semantic_memory

                    result = {
                        "memory_auto": semantic_memory.auto_status(con, owner),
                        "cognitive_diagnostic": (
                            json.loads(cognition[0]) if cognition else None
                        ),
                        "metabolic_diagnostic": (
                            json.loads(metabolism[0]) if metabolism else None
                        ),
                        "semantic_search_available": callable(
                            getattr(transport, "nomicVector", None)
                        ),
                        "semantic_search_observation": (
                            json.loads(observation[0]) if observation else None
                        ),
                        "semantic_index_count": con.execute(
                            "SELECT count(*) FROM semantic_turns WHERE owner=? AND model_sha=?",
                            (owner, _NOMIC_SHA),
                        ).fetchone()[0],
                        "nomic_diagnostic_available": callable(
                            getattr(transport, "nomicProbe", None)
                        ),
                        "nomic_diagnostic": json.loads(nomic[0]) if nomic else None,
                        "sqlite": con.execute("PRAGMA quick_check").fetchone()[0],
                        "foreign_keys_ok": con.execute(
                            "PRAGMA foreign_key_check"
                        ).fetchone()
                        is None,
                        "last": dict(row) if row else None,
                        "last_native": dict(native) if native else None,
                        "turn_counts": counts,
                        "checked_at_ms": int(time.time() * 1000),
                        "runner_connected": False,
                        "semantic_recall": False,
                    }
                else:
                    raise ValueError("Operación local no permitida")
    return json.dumps(result, ensure_ascii=False)

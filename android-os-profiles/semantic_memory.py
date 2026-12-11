"""Per-account semantic search and bounded auto-indexing of user-authored turns.

No generated answers indexed, no network, no index of explicitly excluded turns.
"""

import hashlib
import json
import math
import re
import struct
import unicodedata
from contextlib import closing

MODEL_SHA = "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22"
DIM = 768
CAP = 8192  # Explicit experimental storage quota, not a retrieval cutoff.
BATCH = 8


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unit(values):
    if not isinstance(values, (tuple, list)) or len(values) != DIM:
        raise ValueError("invalid vector dimension")
    vector = tuple(float(x) for x in values)
    if not all(math.isfinite(x) for x in vector):
        raise ValueError("nonfinite vector")
    norm = math.hypot(*vector)
    if not math.isfinite(norm) or abs(norm - 1) > 0.001:
        raise ValueError("invalid normalized vector")
    return vector


def embed(transport, role, text):
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 512:
        raise ValueError("input must contain 1 to 512 UTF-8 bytes")
    result = json.loads(str(transport.nomicVector(role, text)))
    if result.get("status") != "PASS" or result.get("model_sha256") != MODEL_SHA:
        raise ValueError("native embedding not verified")
    return unit(result.get("vector"))


def count(con, owner):
    return con.execute(
        "SELECT count(*) FROM semantic_turns WHERE owner=? AND model_sha=?",
        (owner, MODEL_SHA),
    ).fetchone()[0]


def index_batch(con, owner, cid, transport):
    if not con.execute(
        "SELECT 1 FROM conversations WHERE owner=? AND id=?", (owner, cid)
    ).fetchone():
        raise PermissionError("conversation unavailable")
    available = max(0, CAP - count(con, owner))
    rows = con.execute(
        "SELECT t.id,t.question FROM turns t JOIN conversations c "
        "ON c.id=t.conversation WHERE c.owner=? AND c.id=? "
        "AND t.status='completed' AND NOT EXISTS (SELECT 1 FROM memory_excluded e "
        "WHERE e.turn=t.id) AND NOT EXISTS (SELECT 1 FROM semantic_turns s "
        "WHERE s.owner=c.owner AND s.turn=t.id AND s.model_sha=?) "
        "AND length(CAST(t.question AS BLOB)) BETWEEN 1 AND 512 "
        "AND length(trim(t.question))>0 ORDER BY t.rowid DESC LIMIT ?",
        (owner, cid, MODEL_SHA, min(BATCH, available)),
    ).fetchall()
    vectors = [
        (
            owner,
            row["id"],
            MODEL_SHA,
            digest(row["question"]),
            struct.pack("<768f", *embed(transport, "document", row["question"])),
        )
        for row in rows
    ]
    con.executemany("INSERT OR IGNORE INTO semantic_turns VALUES (?,?,?,?,?)", vectors)
    return {
        "status": "PASS",
        "added": len(vectors),
        "total": count(con, owner),
        "capacity": CAP,
        "scope": "explicit indexing of user questions only",
    }


def _tokens(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", normalized)


def exact_phrase(query, document):
    """Token-boundary match, not substring or proof of factual truth."""
    q, d = _tokens(query), _tokens(document)
    if not q or not any(len(word) >= 4 for word in q):
        return False
    return any(d[i : i + len(q)] == q for i in range(len(d) - len(q) + 1))


def is_name_query(text):
    return " ".join(_tokens(text)) in {
        "como te dije que me llamo",
        "como te dije que me llamaba",
        "como me llamo",
        "dime como me llamo",
        "dime mi nombre",
        "dime cual es mi nombre",
        "cual es mi nombre",
        "recuerdas mi nombre",
        "recuerdas como me llamo",
        "recuerdas como me llamaba",
        "yo te dije mi nombre recuerdalo",
        "te dije mi nombre recuerdalo",
        "recuerda mi nombre",
        "puedes recordar como me llamo",
        "te acuerdas como me llamo",
        "sabes como me llamo",
        "te acuerdas de mi nombre",
    }


def _declared_name(text):
    # Narrow first-person introduction, not a quotation or question.
    match = re.fullmatch(
        r"\s*(?i:(?:yo\s*)?me llamo|mi nombre es)\s+"
        r"([^\W\d_]+(?: [^\W\d_]+){0,2}?)"
        r"(?:[, .!]*\s+(?i:mucho gusto|un gusto|encantado|encantada))?"
        r"[.! ]*",
        text,
    )
    if not match:
        return None
    name = match.group(1)
    if not all(word[0].isupper() for word in name.split()):
        return None
    if " ".join(_tokens(name)) in {"nadie", "no", "si", "no se", "desconocido"}:
        return None
    return name if len(name.encode("utf-8")) <= 80 else None


def lookup_declared_name(con, owner, *, conversation=None):
    # The current conversation can use completed, non-excluded declarations
    # directly. Cross-conversation recall still requires the authorized index.
    if conversation is not None:
        rows = con.execute(
            "SELECT t.id AS turn,t.question,c.id FROM turns t "
            "JOIN conversations c ON c.id=t.conversation "
            "WHERE c.owner=? AND c.id=? AND t.status='completed' "
            "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) "
            "ORDER BY t.rowid DESC LIMIT 32",
            (owner, conversation),
        )
        local = _collect_declared_names(
            {**dict(row), "text_sha": digest(row["question"])} for row in rows
        )
        if local[0] != "no_candidate":
            return local
    return _lookup_indexed_name(con, owner)


def _lookup_indexed_name(con, owner):
    rows = con.execute(
        "SELECT s.turn,s.text_sha,t.question,c.id FROM semantic_turns s "
        "JOIN turns t ON t.id=s.turn JOIN conversations c ON c.id=t.conversation "
        "WHERE s.owner=? AND c.owner=? AND s.model_sha=? AND t.status='completed' "
        "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) "
        "ORDER BY t.rowid DESC",
        (owner, owner, MODEL_SHA),
    )
    return _collect_declared_names(rows)


def _collect_declared_names(rows):
    found = {}
    for row in rows:
        text = row["question"]
        if digest(text) != row["text_sha"] or "<|" in text or "\x00" in text:
            continue
        name = _declared_name(text)
        if name:
            found.setdefault(
                " ".join(_tokens(name)),
                {
                    "name": name,
                    "turn": row["turn"],
                    "conversation": row["id"],
                    "question": text,
                    "text_sha256": row["text_sha"],
                    "score": None,
                    "exact_phrase": False,
                },
            )
            if len(found) > 1:
                return "ambiguous", None
    if len(found) == 1:
        return "selected", next(iter(found.values()))
    return ("ambiguous" if found else "no_candidate"), None


def search(con, owner, text, transport, *, exclude_conversation=None):
    query = embed(transport, "query", text)
    rows = con.execute(
        "SELECT s.turn,s.text_sha,s.vector,t.question,c.id,c.title FROM semantic_turns s "
        "JOIN turns t ON t.id=s.turn JOIN conversations c ON c.id=t.conversation "
        "WHERE s.owner=? AND c.owner=? AND s.model_sha=? AND t.status='completed' "
        "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) "
        "AND (? IS NULL OR c.id<>?)",
        (owner, owner, MODEL_SHA, exclude_conversation, exclude_conversation),
    )
    hits = []
    for row in rows:
        if digest(row["question"]) != row["text_sha"]:
            continue
        vector = unit(struct.unpack("<768f", row["vector"]))
        score = max(-1.0, min(1.0, math.fsum(a * b for a, b in zip(query, vector))))
        hits.append(
            {
                "turn": row["turn"],
                "conversation": row["id"],
                "title": row["title"],
                "question": row["question"],
                "score": score,
                "exact_phrase": exact_phrase(text, row["question"]),
                "text_sha256": row["text_sha"],
            }
        )
        # Keep only the best five while streaming the SQLite cursor.
        # This preserves exact ranking and bounds Python result memory.
        hits.sort(key=lambda hit: (not hit["exact_phrase"], -hit["score"], hit["turn"]))
        del hits[5:]
    return {
        "status": "PASS",
        "hits": hits,
        "scope": "exact token phrase and semantic similarity, not factual verification",
    }


def clear(con, owner):
    deleted = con.execute("DELETE FROM semantic_turns WHERE owner=?", (owner,)).rowcount
    return {"status": "PASS", "deleted": deleted}


def auto_status(con, owner):
    setting = con.execute(
        "SELECT enabled FROM memory_auto_settings WHERE owner=?", (owner,)
    ).fetchone()
    eligible = con.execute(
        "SELECT count(*) FROM turns t JOIN conversations c ON c.id=t.conversation "
        "WHERE c.owner=? AND t.status='completed' AND NOT EXISTS "
        "(SELECT 1 FROM memory_excluded e WHERE e.turn=t.id)",
        (owner,),
    ).fetchone()[0]
    deferred = con.execute(
        "SELECT count(*) FROM turns t JOIN conversations c ON c.id=t.conversation "
        "WHERE c.owner=? AND t.status='completed' AND NOT EXISTS "
        "(SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) AND NOT EXISTS "
        "(SELECT 1 FROM semantic_turns s WHERE s.owner=c.owner AND s.turn=t.id "
        "AND s.model_sha=?) AND "
        "(length(CAST(t.question AS BLOB)) NOT BETWEEN 1 AND 512 "
        "OR length(trim(t.question))=0)",
        (owner, MODEL_SHA),
    ).fetchone()[0]
    indexed = count(con, owner)
    return {
        "enabled": setting is None or setting[0] == 1,
        "eligible": eligible,
        "indexed": indexed,
        "pending": max(0, eligible - indexed),
        "deferred": deferred,
        "indexable_pending": max(0, eligible - indexed - deferred),
        "capacity": CAP,
        "scope": "authenticated_foreground_idle",
    }


def _index_resource_reason(transport):
    if not callable(getattr(transport, "metabolicSensors", None)):
        return "telemetry_unavailable"
    try:
        reading = json.loads(str(transport.metabolicSensors()))
    except (ValueError, TypeError, RuntimeError, OSError):
        return "telemetry_unavailable"
    if not isinstance(reading, dict):
        return "telemetry_unavailable"
    ram = reading.get("ram_available_mb")
    thermal = reading.get("thermal")
    if (
        type(ram) not in (int, float)
        or not math.isfinite(ram)
        or ram < 1536
        or type(thermal) is not int
        or not 0 <= thermal < 3
    ):
        return "resource_limits"
    return None


def auto_step(root, token, transport, permit=None):
    # No write transaction held during model execution. Revalidate owner,
    # consent and source text after embedding, before committing one vector.
    from local_profiles import _connect, _owner

    owner = _owner(root, token)
    if permit is not None and not permit.allowed():
        return {"status": "PAUSED", "reason": "authorization_changed"}
    with closing(_connect(root)) as con:
        state = auto_status(con, owner)
        if not state["enabled"]:
            return {**state, "status": "PAUSED", "reason": "index_paused"}
        if state["pending"] == 0:
            return {**state, "status": "PASS", "added": 0}
        if state["indexable_pending"] == 0:
            return {
                **state,
                "status": "BLOCKED",
                "reason": "deferred_input_requires_segmentation",
            }
        if state["indexed"] >= CAP:
            return {**state, "status": "BLOCKED", "reason": "index_capacity"}
        row = con.execute(
            "SELECT t.id,t.question FROM turns t JOIN conversations c "
            "ON c.id=t.conversation WHERE c.owner=? AND t.status='completed' "
            "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) "
            "AND NOT EXISTS (SELECT 1 FROM semantic_turns s WHERE s.owner=c.owner "
            "AND s.turn=t.id AND s.model_sha=?) "
            "AND length(CAST(t.question AS BLOB)) BETWEEN 1 AND 512 "
            "AND length(trim(t.question))>0 ORDER BY t.rowid LIMIT 1",
            (owner, MODEL_SHA),
        ).fetchone()
    if row is None:
        return {**state, "status": "BLOCKED", "reason": "pending_unavailable"}
    reason = _index_resource_reason(transport)
    if reason is not None:
        return {**state, "status": "BLOCKED", "reason": reason}
    if permit is not None and not permit.allowed():
        return {"status": "PAUSED", "reason": "authorization_changed"}
    text = row["question"]
    vector = struct.pack("<768f", *embed(transport, "document", text))
    if permit is not None and not permit.allowed():
        return {"status": "PAUSED", "reason": "authorization_changed"}
    reason = _index_resource_reason(transport)
    if reason is not None:
        return {**state, "status": "PAUSED", "reason": "post_embed_" + reason}
    with closing(_connect(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        if (
            (permit is not None and not permit.allowed())
            or _owner(root, token) != owner
            or not auto_status(con, owner)["enabled"]
        ):
            return {"status": "PAUSED", "reason": "authorization_changed"}
        current = con.execute(
            "SELECT t.question FROM turns t JOIN conversations c "
            "ON c.id=t.conversation WHERE c.owner=? AND t.id=? "
            "AND t.status='completed' AND NOT EXISTS "
            "(SELECT 1 FROM memory_excluded e WHERE e.turn=t.id)",
            (owner, row["id"]),
        ).fetchone()
        if current is None or current[0] != text or count(con, owner) >= CAP:
            return {"status": "BLOCKED", "reason": "source_changed_or_capacity"}
        added = con.execute(
            "INSERT OR IGNORE INTO semantic_turns VALUES (?,?,?,?,?)",
            (owner, row["id"], MODEL_SHA, digest(text), vector),
        ).rowcount
        if added:
            con.execute("DELETE FROM semantic_observation WHERE owner=?", (owner,))
        return {**auto_status(con, owner), "status": "PASS", "added": added}


def resident_step_json(root, token, transport, permit):
    """One bounded, account-scoped step; no question text in service evidence."""
    if permit is None or not permit.allowed():
        return json.dumps({"status": "PAUSED", "reason": "authorization_changed"})
    try:
        result = auto_step(root, token, transport, permit)
    except PermissionError:
        result = {"status": "PAUSED", "reason": "session_revoked"}
    return json.dumps({**result, "scope": "authenticated_resident_idle"})

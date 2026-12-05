"""Google-bound identities and offline unlock for the Android profile.

Only the trusted native authentication adapter may invoke enroll_verified.
Never expose it through a WebView bridge or accept identity claims from JS.
A Google/Firebase SDK success is required before calling it in production.
This module does not itself verify Google tokens or make network requests.
"""

import hashlib
import hmac
import json
import re
import secrets
import time
from contextlib import closing
from pathlib import Path

from local_profiles import _SESSIONS, _check_password, _connect, _password


def _db(root):
    con = _connect(root)
    con.execute("""
        CREATE TABLE IF NOT EXISTS verified_google_identities(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            project TEXT NOT NULL,
            firebase_uid TEXT NOT NULL,
            google_sub TEXT NOT NULL,
            email TEXT NOT NULL,
            validated_at INTEGER NOT NULL,
            UNIQUE(project, google_sub),
            UNIQUE(project, firebase_uid)
        )
    """)
    con.commit()
    return con


def _session(root, owner, email):
    root = str(Path(root).resolve())
    for token, value in list(_SESSIONS.items()):
        if value[0] == root:
            del _SESSIONS[token]
    token = secrets.token_urlsafe(32)
    _SESSIONS[token] = (root, owner)
    return {"token": token, "user": email, "identity": "google_verified"}


def _recover(con, owner):
    con.execute(
        "UPDATE turns SET status='interrupted' WHERE status='pending' "
        "AND conversation IN (SELECT id FROM conversations WHERE owner=?)",
        (owner,),
    )


def enroll_verified(root, project, uid, sub, email, offline_password):
    """Trusted native call after Firebase server authentication.

    Fresh, successful Google authentication may enroll/reset the local unlock
    phrase. Existing profiles are matched by immutable IDs, never by email.
    The native UI must obtain explicit consent before enrollment/reset.
    """
    if not all(
        isinstance(x, str) and 0 < len(x) <= 256 for x in (project, uid, sub, email)
    ):
        raise ValueError("invalid verified identity")
    if "@" not in email:
        raise ValueError("invalid email")
    _check_password(offline_password)
    now = int(time.time())
    salt = secrets.token_bytes(32)
    digest = _password(offline_password, salt)
    with closing(_db(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT * FROM verified_google_identities "
            "WHERE project=? AND (firebase_uid=? OR google_sub=?)",
            (project, uid, sub),
        ).fetchall()
        if row:
            if (
                len(row) != 1
                or row[0]["firebase_uid"] != uid
                or row[0]["google_sub"] != sub
            ):
                raise PermissionError("identity collision; no account merge")
            owner = row[0]["owner"]
            con.execute(
                "UPDATE verified_google_identities SET email=?,validated_at=? WHERE owner=?",
                (email, now, owner),
            )
            con.execute(
                "UPDATE accounts SET salt=?,password_hash=? WHERE id=?",
                (salt, digest, owner),
            )
        else:
            owner = secrets.token_hex(16)
            # Reserved internal name cannot be created through ordinary local registration.
            name = (
                "google:" + hashlib.sha256((project + "\0" + sub).encode()).hexdigest()
            )
            con.execute(
                "INSERT INTO accounts(id,name,salt,password_hash) VALUES (?,?,?,?)",
                (owner, name, salt, digest),
            )
            con.execute(
                "INSERT INTO verified_google_identities VALUES (?,?,?,?,?,?)",
                (owner, project, uid, sub, email, now),
            )
        con.execute("DELETE FROM auth_attempts WHERE name=?", ("google:" + owner,))
        _recover(con, owner)
    return _session(root, owner, email)


def list_profiles(root, project):
    """Local opaque IDs and display email; no hashes, tokens or chat content."""
    with closing(_db(root)) as con:
        rows = con.execute(
            "SELECT owner,email,validated_at FROM verified_google_identities "
            "WHERE project=? ORDER BY email",
            (project,),
        )
        return [dict(r) for r in rows]


def unlock(root, project, owner, offline_password):
    """Offline access is a local unlock, not a fresh Google validation."""
    _check_password(offline_password)
    now = int(time.time())
    rate_key = "google:" + str(owner)
    with closing(_db(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT g.email,g.validated_at,a.salt,a.password_hash "
            "FROM verified_google_identities g JOIN accounts a ON g.owner=a.id "
            "WHERE g.project=? AND g.owner=?",
            (project, owner),
        ).fetchone()
        if not row:
            return {"error": "Cuenta no registrada en este dispositivo"}
        rate = con.execute(
            "SELECT * FROM auth_attempts WHERE name=?",
            (rate_key,),
        ).fetchone()
        if rate and rate["locked_until"] > now:
            return {"error": "Demasiados intentos; reintenta en 30 segundos"}
        # Require revalidation after 30 days (or if the system clock went backwards).
        if not 0 <= now - row["validated_at"] <= 30 * 86400:
            return {"error": "Se requiere validar nuevamente con Google"}
        if not hmac.compare_digest(
            _password(offline_password, row["salt"]), row["password_hash"]
        ):
            failed = (rate["failed"] if rate else 0) + 1
            con.execute(
                "INSERT OR REPLACE INTO auth_attempts VALUES (?,?,?)",
                (
                    rate_key,
                    0 if failed >= 5 else failed,
                    now + 30 if failed >= 5 else 0,
                ),
            )
            return {"error": "Clave local incorrecta"}
        con.execute("DELETE FROM auth_attempts WHERE name=?", (rate_key,))
        _recover(con, owner)
    result = _session(root, owner, row["email"])
    result["identity"] = "google_registered_offline"
    return result


def enroll_json(root, project, uid, sub, email, offline_password):
    return json.dumps(
        enroll_verified(root, project, uid, sub, email, offline_password),
        ensure_ascii=False,
    )


def list_json(root, project):
    return json.dumps({"profiles": list_profiles(root, project)}, ensure_ascii=False)


def unlock_json(root, project, owner, offline_password):
    return json.dumps(
        unlock(root, project, owner, offline_password), ensure_ascii=False
    )


def _admin_allowed(email, expected_hash):
    """A missing/invalid allowlist fails closed; Google verification is separate."""
    if not isinstance(expected_hash, str) or not re.fullmatch(
        r"[a-f0-9]{64}", expected_hash
    ):
        raise PermissionError("Administrador no configurado")
    actual = hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()
    if not hmac.compare_digest(actual, expected_hash):
        raise PermissionError("Cuenta no autorizada para Tríade")


def enroll_admin_json(root, project, uid, sub, email, offline_password, expected_hash):
    _admin_allowed(email, expected_hash)
    with closing(_db(root)) as con:
        previous = con.execute(
            "SELECT firebase_uid,google_sub FROM verified_google_identities WHERE project=?",
            (project,),
        ).fetchall()
        # No first-user-wins fallback, no silent replacement of a pinned identity.
        if previous and any(
            row["firebase_uid"] != uid or row["google_sub"] != sub for row in previous
        ):
            raise PermissionError(
                "Identidad administradora distinta; migración requerida"
            )
    return enroll_json(root, project, uid, sub, email, offline_password)


def list_admin_json(root, project, expected_hash):
    profiles = []
    for item in list_profiles(root, project):
        try:
            _admin_allowed(item["email"], expected_hash)
        except PermissionError:
            continue
        profiles.append(item)
    return json.dumps({"profiles": profiles}, ensure_ascii=False)


def unlock_admin_json(root, project, owner, offline_password, expected_hash):
    matching = [item for item in list_profiles(root, project) if item["owner"] == owner]
    if len(matching) != 1:
        raise PermissionError("Cuenta administradora no registrada")
    _admin_allowed(matching[0]["email"], expected_hash)
    return unlock_json(root, project, owner, offline_password)


def _continuity_db(root):
    con = _db(root)
    con.execute("""
        CREATE TABLE IF NOT EXISTS admin_continuity(
            owner TEXT PRIMARY KEY REFERENCES accounts(id),
            digest TEXT NOT NULL UNIQUE,
            issued_at INTEGER NOT NULL
        )
    """)
    con.commit()
    return con


def _ticket_digest(ticket):
    if not isinstance(ticket, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket):
        raise PermissionError("Credencial de continuidad inválida")
    return hashlib.sha256(ticket.encode()).hexdigest()


def remember_admin_json(root, token, project, expected_hash):
    """Native only: mint a device-stored opaque credential after authentication."""
    from local_profiles import _owner

    owner = _owner(root, token)
    ticket = secrets.token_urlsafe(32)
    with closing(_continuity_db(root)) as con, con:
        row = con.execute(
            "SELECT email,validated_at FROM verified_google_identities "
            "WHERE owner=? AND project=?",
            (owner, project),
        ).fetchone()
        if row is None:
            raise PermissionError("Identidad no registrada")
        _admin_allowed(row["email"], expected_hash)
        now = int(time.time())
        if not 0 <= now - row["validated_at"] <= 30 * 86400:
            raise PermissionError("Revalidación Google requerida")
        con.execute(
            "INSERT OR REPLACE INTO admin_continuity VALUES (?,?,?)",
            (owner, _ticket_digest(ticket), now),
        )
    return json.dumps({"ticket": ticket})


def resume_admin_json(root, ticket, project, expected_hash):
    """No password or token from WebView; require native vault possession."""
    with closing(_continuity_db(root)) as con, con:
        row = con.execute(
            "SELECT g.owner,g.email,g.validated_at,c.issued_at "
            "FROM admin_continuity c JOIN verified_google_identities g ON c.owner=g.owner "
            "WHERE c.digest=? AND g.project=?",
            (_ticket_digest(ticket), project),
        ).fetchone()
        if row is None:
            raise PermissionError("Sesión revocada")
        _admin_allowed(row["email"], expected_hash)
        now = int(time.time())
        if not 0 <= now - row["validated_at"] <= 30 * 86400:
            raise PermissionError("Revalidación Google requerida")
        if not row["validated_at"] <= row["issued_at"] <= now:
            raise PermissionError("Cronología de sesión inválida")
        _recover(con, row["owner"])
    return json.dumps(_session(root, row["owner"], row["email"]), ensure_ascii=False)


def revoke_admin_json(root, token):
    from local_profiles import _owner

    owner = _owner(root, token)
    with closing(_continuity_db(root)) as con, con:
        con.execute("DELETE FROM admin_continuity WHERE owner=?", (owner,))
    return json.dumps({"ok": True})


def revalidate_admin_json(root, project, uid, sub, email, expected_hash):
    """Fresh online SDK verification: registered administrator does not enroll again."""
    _admin_allowed(email, expected_hash)
    with closing(_continuity_db(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT owner FROM verified_google_identities WHERE project=? "
            "AND firebase_uid=? AND google_sub=?",
            (project, uid, sub),
        ).fetchone()
        if row is None:
            return json.dumps({"registered": False})
        con.execute(
            "UPDATE verified_google_identities SET email=?,validated_at=? WHERE owner=?",
            (email, int(time.time()), row["owner"]),
        )
        con.execute("DELETE FROM admin_continuity WHERE owner=?", (row["owner"],))
        _recover(con, row["owner"])
    result = _session(root, row["owner"], email)
    result["registered"] = True
    return json.dumps(result, ensure_ascii=False)

"""Memoria semántica persistente · Tríade Ω 1.9A/1.9E/1.9F.

Almacena documentos y vectores; desde 1.9E protege el estado gobernado de un
documento para que una reingestión no degrade silenciosamente memoria aprobada.
1.9F: capa de compatibilidad, delete CRUD, list_documents consistente.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar
from uuid import uuid4

from triade.db import sqlite3


@dataclass(slots=True)
class SemanticDocument:
    document_id: str
    content: str
    normalized_content: str
    content_hash: str
    domain: str = "general"
    source_type: str = "manual"
    source_ref: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    status: str = "candidate"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SemanticEmbedding:
    document_id: str
    embedding_model: str
    vector: list[float]
    dimensions: int
    vector_norm: float
    status: str = "stored"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SemanticMemoryStore:
    VALID_DOCUMENT_STATUSES: ClassVar = {
        "candidate",
        "experimental",
        "stable",
        "rejected",
        # Un hecho que fue cierto y dejó de serlo. No se borra: `stable` no
        # está en su estado, así que deja de influir solo —
        # `DEFAULT_INFLUENCE_STATUSES` es lista blanca— y `superseded_by`
        # dice quién ocupó su lugar. Es olvido reversible: para deshacerlo
        # basta devolverle el estado.
        "superseded",
    }

    def __init__(
        self,
        db_path: str | Path = "triade/memory/triade.db",
        migration_path: str | Path | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.migration_path = (
            Path(migration_path)
            if migration_path is not None
            else Path(__file__).resolve().parent
            / "migrations"
            / "001_9A_semantic_memory.sql"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        if not self.migration_path.exists():
            raise FileNotFoundError(
                f"No existe migración semántica: {self.migration_path}"
            )
        with self._connect() as conn:
            conn.executescript(self.migration_path.read_text(encoding="utf-8"))
            self._migrate_supersession(conn)

    @staticmethod
    def _migrate_supersession(conn: sqlite3.Connection) -> None:
        """Añade las columnas de sustitución si faltan.

        Se hace aquí y no en un `.sql` nuevo porque la base viva no tiene tabla
        `schema_migrations`: cada subsistema reejecuta su propio fichero en cada
        arranque, y un `ALTER TABLE ADD COLUMN` crudo falla con «duplicate
        column name» la segunda vez. Comprobar con `PRAGMA` antes de añadir es
        el idioma que este repositorio ya usa para el mismo problema en
        `LearningPipeline._migrate_learning_queue`.
        """
        columnas = {
            fila["name"]
            for fila in conn.execute("PRAGMA table_info(semantic_documents)").fetchall()
        }
        for nombre, ddl in (
            ("superseded_by", "TEXT"),
            ("superseded_at", "TEXT"),
        ):
            if nombre not in columnas:
                conn.execute(
                    f"ALTER TABLE semantic_documents ADD COLUMN {nombre} {ddl}"
                )

    def upsert_document(
        self,
        content: str,
        domain: str = "general",
        source_type: str = "manual",
        source_ref: str | None = None,
        metadata: dict[str, Any] | None = None,
        status: str = "candidate",
        document_id: str | None = None,
    ) -> SemanticDocument:

        normalized = self.normalize_content(content)
        if not normalized:
            raise ValueError("El contenido semántico no puede estar vacío.")

        requested_status = status.strip().lower()
        if requested_status not in self.VALID_DOCUMENT_STATUSES:
            raise ValueError(f"Estado semántico inválido: {requested_status}")

        content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        requested_id = document_id or f"sem-{uuid4().hex[:16]}"
        metadata = metadata or {}
        effective_status = requested_status

        with self._connect() as conn:
            duplicate = conn.execute(
                "SELECT document_id, status FROM semantic_documents WHERE content_hash = ? LIMIT 1",
                (content_hash,),
            ).fetchone()

            current = conn.execute(
                "SELECT document_id, content_hash, status FROM semantic_documents WHERE document_id = ? LIMIT 1",
                (requested_id,),
            ).fetchone()

            if duplicate and duplicate["document_id"] != requested_id:
                requested_id = str(duplicate["document_id"])
                effective_status = str(duplicate["status"] or "candidate")
            elif current:
                current_status = str(current["status"] or "candidate")
                if (
                    str(current["content_hash"]) != content_hash
                    and current_status != "candidate"
                ):
                    raise ValueError(
                        "No se puede sobrescribir contenido de una memoria gobernada; cree un nuevo documento candidato."
                    )
                effective_status = current_status

            conn.execute(
                """
                INSERT INTO semantic_documents
                (document_id, content, normalized_content, content_hash, domain, source_type,
                 source_ref, metadata, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    content = excluded.content,
                    normalized_content = excluded.normalized_content,
                    content_hash = excluded.content_hash,
                    domain = excluded.domain,
                    source_type = excluded.source_type,
                    source_ref = excluded.source_ref,
                    metadata = excluded.metadata,
                    status = excluded.status,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    requested_id,
                    content,
                    normalized,
                    content_hash,
                    domain.strip() or "general",
                    source_type.strip() or "manual",
                    source_ref,
                    json.dumps(metadata, ensure_ascii=False),
                    effective_status,
                ),
            )

        return SemanticDocument(
            document_id=requested_id,
            content=content,
            normalized_content=normalized,
            content_hash=content_hash,
            domain=domain.strip() or "general",
            source_type=source_type.strip() or "manual",
            source_ref=source_ref,
            metadata=metadata,
            status=effective_status,
        )

    def store_embedding(
        self,
        document_id: str,
        embedding_model: str,
        vector: Iterable[float],
        status: str = "stored",
    ) -> SemanticEmbedding:
        values = [float(v) for v in vector]
        if not values:
            raise ValueError("El vector de embedding no puede estar vacío.")

        norm = math.sqrt(sum(v * v for v in values))
        if norm <= 0:
            raise ValueError("El vector de embedding no puede tener norma cero.")

        with self._connect() as conn:
            exists = conn.execute(
                "SELECT document_id FROM semantic_documents WHERE document_id = ?",
                (document_id,),
            ).fetchone()
            if not exists:
                raise KeyError(f"No existe documento semántico: {document_id}")

            conn.execute(
                """
                INSERT INTO semantic_embeddings
                (document_id, embedding_model, vector_json, dimensions, vector_norm, status)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id, embedding_model) DO UPDATE SET
                    vector_json = excluded.vector_json,
                    dimensions = excluded.dimensions,
                    vector_norm = excluded.vector_norm,
                    status = excluded.status,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    document_id,
                    embedding_model.strip(),
                    json.dumps(values),
                    len(values),
                    norm,
                    status,
                ),
            )

        return SemanticEmbedding(
            document_id,
            embedding_model.strip(),
            values,
            len(values),
            round(norm, 8),
            status,
        )

    def delete_document(self, document_id: str) -> bool:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM semantic_governance_events WHERE document_id = ?",
                (document_id,),
            )
            conn.execute(
                "DELETE FROM semantic_embeddings WHERE document_id = ?", (document_id,)
            )
            cursor = conn.execute(
                "DELETE FROM semantic_documents WHERE document_id = ?", (document_id,)
            )
            return cursor.rowcount > 0

    def supersede(
        self, old_document_id: str, new_document_id: str, *, at: str | None = None
    ) -> bool:
        """Retira un hecho consolidado porque otro lo sustituye.

        No borra. `delete_document` existe justo al lado y aquí sería lo
        equivocado: un hecho que fue cierto y dejó de serlo es información —
        cuándo dejó de valer y qué ocupó su lugar—, y borrarlo hace imposible
        auditar por qué la memoria dice hoy otra cosa que ayer.

        Devolverle el estado `stable` deshace la operación por completo, que es
        lo que hace reversible al olvido.
        """
        if old_document_id == new_document_id:
            raise ValueError("Un documento no puede sustituirse a sí mismo.")
        momento = at or datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE semantic_documents SET status = 'superseded', "
                "superseded_by = ?, superseded_at = ?, updated_at = ? "
                "WHERE document_id = ? AND status != 'superseded'",
                (new_document_id, momento, momento, old_document_id),
            )
            return cursor.rowcount > 0

    def delete_embedding(
        self, document_id: str, embedding_model: str | None = None
    ) -> int:
        with self._connect() as conn:
            if embedding_model:
                cursor = conn.execute(
                    "DELETE FROM semantic_embeddings WHERE document_id = ? AND embedding_model = ?",
                    (document_id, embedding_model),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM semantic_embeddings WHERE document_id = ?",
                    (document_id,),
                )
            return cursor.rowcount

    # =========================
    # 1.9F COMPATIBILITY LAYER
    # =========================

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM semantic_documents WHERE document_id=?",
                (document_id,),
            ).fetchone()
        return self._decode_document(dict(row)) if row else None

    def list_documents(self, limit: int | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if limit is None:
                rows = conn.execute(
                    "SELECT * FROM semantic_documents ORDER BY id DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM semantic_documents ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [self._decode_document(dict(row)) for row in rows]

    def list_embeddings(self, document_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if document_id:
                rows = conn.execute(
                    "SELECT * FROM semantic_embeddings WHERE document_id=?",
                    (document_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM semantic_embeddings").fetchall()
        return [self._decode_embedding(dict(row)) for row in rows]

    @contextmanager
    def stream_embeddings(
        self, batch_size: int = 32
    ) -> Iterator[Iterator[dict[str, Any]]]:
        """Bound decoded rows and close the cursor even on interrupted search."""
        if type(batch_size) is not int or not 1 <= batch_size <= 256:
            raise ValueError("embedding batch size must be in 1..256")
        with self._connect() as conn:
            cursor = conn.execute("SELECT * FROM semantic_embeddings ORDER BY id")

            def rows():
                while batch := cursor.fetchmany(batch_size):
                    for row in batch:
                        yield self._decode_embedding(dict(row))

            try:
                yield rows()
            finally:
                cursor.close()

    @staticmethod
    def _decode_document(row: dict[str, Any]) -> dict[str, Any]:
        raw = row.get("metadata")
        try:
            row["metadata"] = json.loads(raw) if raw else {}
        except (json.JSONDecodeError, TypeError):
            row["metadata"] = {}
        return row

    @staticmethod
    def _decode_embedding(row: dict[str, Any]) -> dict[str, Any]:
        raw = row.get("vector_json")
        try:
            row["vector"] = [float(value) for value in json.loads(raw)] if raw else []
        except (json.JSONDecodeError, TypeError, ValueError):
            row["vector"] = []
        return row

    def doctor(self) -> dict[str, Any]:
        with self._connect() as conn:
            documents = conn.execute(
                "SELECT COUNT(*) AS c FROM semantic_documents"
            ).fetchone()["c"]
            embeddings = conn.execute(
                "SELECT COUNT(*) AS c FROM semantic_embeddings"
            ).fetchone()["c"]

            docs_without_emb = conn.execute("""
                SELECT COUNT(*) as c
                FROM semantic_documents d
                LEFT JOIN semantic_embeddings e
                ON d.document_id = e.document_id
                WHERE e.document_id IS NULL
            """).fetchone()["c"]

        return {
            "status": "ok",
            "mode": "semantic-store-1.9F",
            "documents": documents,
            "embeddings": embeddings,
            "documents_without_embedding": docs_without_emb,
            "embedding_generation": (
                "pending_1.9B" if docs_without_emb > 0 else "available_1.9B"
            ),
        }

    @staticmethod
    def normalize_content(content: str) -> str:
        return " ".join(str(content).strip().split())

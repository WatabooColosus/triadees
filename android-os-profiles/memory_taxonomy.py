"""Conservative multi-label suggestions, not assertions or personality profiling."""

import hashlib
import re
import unicodedata

VERSION = "taxonomy-1"
MAX_BYTES = 65536

# Stable category identifiers and explicit Spanish lexical evidence.
# No inferred identity, emotions, diagnosis, protected traits or permissions.
TAXONOMY = {
    "identity.preferences": ("prefiero", "me gusta", "mi nombre"),
    "knowledge.concepts": ("concepto", "definición", "explica", "cómo funciona"),
    "experience.observation": ("observé", "experimenté", "ocurrió"),
    "projects.missions": ("proyecto", "misión", "tarea", "repositorio"),
    "goals.needs": ("objetivo", "necesito", "quiero", "meta"),
    "learning.errors": ("error", "fallo", "aprendí", "corregir"),
    "entities.neurons": ("neurona", "nodo", "entidad"),
    "relations.connections": ("relación", "conexión", "vínculo", "interconexión"),
}


def _normalize(value):
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    )


def classify(text):
    """Return reproducible category candidates with offsets into exact source."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("nonempty source required")
    raw = text.encode("utf-8")
    if len(raw) > MAX_BYTES or "\x00" in text or "<|" in text:
        raise ValueError("source policy")
    # Normalize tokens separately so Unicode expansions never corrupt offsets.
    tokens = list(re.finditer(r"[^\W_]+", text))
    words = [_normalize(token.group()) for token in tokens]
    candidates = []
    for category, phrases in TAXONOMY.items():
        evidence = []
        for phrase in phrases:
            target = _normalize(phrase).split()
            for idx in range(len(words) - len(target) + 1):
                if words[idx : idx + len(target)] != target:
                    continue
                start = tokens[idx].start()
                end = tokens[idx + len(target) - 1].end()
                evidence.append({"start": start, "end": end, "text": text[start:end]})
                if len(evidence) >= 8:
                    break
            if len(evidence) >= 8:
                break
        if evidence:
            candidates.append({"category": category, "evidence": evidence})
    return {
        "version": VERSION,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "status": "CANDIDATES" if candidates else "UNCLASSIFIED",
        "candidates": candidates,
        "verified_facts": False,
        "learning_promoted": False,
    }

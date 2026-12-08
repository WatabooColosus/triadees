"""Freeze educational evidence identity without asserting source authenticity."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from urllib.parse import urlsplit

_ALLOWED_SOURCES = {
    "repo",
    "document",
    "web",
    "node",
    "tool",
    "conversation",
    "qualia_bus",
}


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def freeze_materials(materials: list[dict[str, Any]]) -> dict[str, Any]:
    """Bind full content, source reference, type and domain, not just a preview."""
    if not 1 <= len(materials) <= 5:
        raise ValueError("material count outside bounds")
    records = []
    hosts: set[str] = set()
    seen: set[str] = set()
    for item in materials:
        ident = str(item["candidate_id"])
        content = str(item["content"])
        source = str(item["source_ref"])
        source_type = str(item["source_type"])
        if (
            not ident.strip()
            or ident in seen
            or not source.strip()
            or source_type not in _ALLOWED_SOURCES
            or not content.strip()
        ):
            raise ValueError("invalid material provenance")
        seen.add(ident)
        try:
            url = urlsplit(source)
            if (
                url.scheme in {"https", "http"}
                and url.hostname
                and url.username is None
                and url.password is None
            ):
                hosts.add(url.hostname.lower().rstrip("."))
        except ValueError:
            pass
        records.append(
            {
                "candidate_id": ident,
                "content_sha256": _sha(content),
                "source_ref_sha256": _sha(source),
                "source_type": source_type,
                "domain": str(item["domain"]),
            }
        )
    manifest = {
        "version": "lesson-material-v1",
        "materials": records,
        "primary_web_host_count": len(hosts),
        "source_authenticity_verified": False,
        "source_independence_verified": False,
        "external_freshness_verified": False,
        "promotion_allowed": False,
    }
    return {
        **manifest,
        "sha256": _sha(json.dumps(manifest, sort_keys=True, separators=(",", ":"))),
    }


def compare_materials(frozen: Any, current: dict[str, Any]) -> dict[str, Any]:
    """Legacy lessons remain explicitly unbound; changed manifests are stale."""
    if frozen is None:
        status = "legacy_unbound"
    elif frozen == current:
        status = "matches_prepared_snapshot"
    else:
        status = "changed"
    return {
        "status": status,
        "manifest": current,
        "preparation_integrity_verified": status == "matches_prepared_snapshot",
        "source_authenticity_verified": False,
        "source_independence_verified": False,
        "external_freshness_verified": False,
        "promotion_allowed": False,
    }

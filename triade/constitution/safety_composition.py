"""Compose constitutional restrictions without weakening an existing Safety veto."""

from collections.abc import Iterable

from triade.core.contracts import SafetyPacket


def apply_constitution_veto(safety: SafetyPacket, articles: Iterable[int]) -> str:
    """Return the constitutional action and preserve stricter existing controls.

    Sandbox-only and human approval are independent restrictions. The current
    single-status execution contract cannot express both, so their intersection
    is blocked rather than silently dropping either restriction.
    """
    violations = set(articles)
    if not violations:
        return "allow"
    if (
        safety.status == "blocked"
        or violations.intersection({1, 3, 6})
        or (2 in violations and safety.status == "sandbox_only")
    ):
        safety.status = "blocked"
        safety.human_approval_required = False
        return "block"
    if 2 in violations:
        safety.status = "requires_human_approval"
        safety.human_approval_required = True
        return "require_human_approval"
    # Unknown or newly introduced violations must not silently authorize work.
    safety.status = "blocked"
    safety.human_approval_required = False
    return "block"

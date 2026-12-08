"""Static mobile portability inventory. No imports of inspected modules."""

import ast
import json
import sys
from pathlib import Path

ROOTS = (
    "triade.core.runner",
    "triade.workers.worker_loop",
    "triade.runtime.event_scheduler",
    "triade.runtime.task_leases",
)


def module_name(path):
    parts = list(Path(path).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def import_edges(tree, package, available):
    """Resolve explicit local imports, including relative submodule imports."""
    found = set()
    external = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parent = package.split(".")
                base = parent[: len(parent) - node.level + 1]
                if node.module:
                    base.extend(node.module.split("."))
                name = ".".join(base)
            else:
                name = node.module or ""
            names = [name]
            names.extend(
                name + "." + item.name
                for item in node.names
                if name + "." + item.name in available
            )
        else:
            continue
        for name in names:
            if name == "triade" or name.startswith("triade."):
                found.add(name)
            elif name and name.split(".")[0] not in sys.stdlib_module_names:
                external.add(name)
    return found, external


def inventory(source, mobile):
    source, mobile = Path(source).resolve(), Path(mobile).resolve()
    files = {
        module_name(path.relative_to(source)): path
        for path in sorted((source / "triade").rglob("*.py"))
    }
    packaged = {
        module_name(path.relative_to(mobile))
        for path in (mobile / "triade").rglob("*.py")
    }
    if not files or not packaged:
        raise ValueError("source and actual generated mobile package required")
    seen = set()
    missing_source = set()
    external = set()
    frontier = list(ROOTS)
    edges = {}
    while frontier:
        name = frontier.pop()
        if name in seen:
            continue
        seen.add(name)
        path = files.get(name)
        if path is None:
            missing_source.add(name)
            continue
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        local, third_party = import_edges(
            ast.parse(path.read_text(encoding="utf-8")), package, files
        )
        # Parent package initializers may also introduce dependencies.
        for index in range(1, len(name.split("."))):
            parent = ".".join(name.split(".")[:index])
            if parent in files:
                local.add(parent)
        edges[name] = sorted(local)
        external.update(third_party)
        frontier.extend(sorted(local - seen))
    return {
        "scope": "static_source_import_inventory",
        "roots": {
            name: {
                "packaged": name in packaged,
                "direct_dependencies": edges.get(name, []),
                "direct_missing_from_mobile": sorted(
                    set(edges.get(name, [])) - packaged
                ),
            }
            for name in ROOTS
        },
        "reachable_source_modules": len(edges),
        "missing_from_mobile": sorted(set(edges) - packaged),
        "unresolved_source_imports": sorted(missing_source),
        "third_party_imports": sorted(external),
        "limitations": [
            "Includes conditional and function-local imports; not a minimal closure.",
            "Does not resolve dynamic imports, native dependencies or data files.",
            "Source package initializers can differ from transformed mobile copies.",
        ],
        "runner_connected": False,
        "runtime_import_verified": False,
        "execution_authorized": False,
        "production_activated": False,
    }


if __name__ == "__main__":
    print(json.dumps(inventory(sys.argv[1], sys.argv[2]), indent=2, sort_keys=True))

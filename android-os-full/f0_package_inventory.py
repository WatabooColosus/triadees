"""Read-only inventory of the generated Android subset, not runtime admission."""

import ast
import hashlib
import json
import sys
from pathlib import Path

ENTRYPOINTS = (
    "triade/workers/worker_loop.py",
    "triade/workers/scheduler.py",
    "triade/workers/task_queue.py",
    "triade/core/runner.py",
)


def module_path(root, name):
    path = root.joinpath(*name.split("."))
    for candidate in (path.with_suffix(".py"), path / "__init__.py"):
        if candidate.is_file():
            return candidate.relative_to(root).as_posix()
    return None


def references(root, relative):
    """Enumerate direct static imports, including conditional and lazy imports."""
    tree = ast.parse((root / relative).read_text(encoding="utf-8"))
    package = relative.split("/")[:-1]
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = package[: len(package) - node.level + 1] if node.level else []
            if node.module:
                parts.extend(node.module.split("."))
            name = ".".join(parts)
            if name:
                names.add(name)
                for alias in node.names:
                    child = name + "." + alias.name
                    if module_path(root, child):
                        names.add(child)
    return sorted(names)


def inventory(source, packaged):
    manifest = json.loads((packaged / "mobile_sources.json").read_text())
    for relative, receipt in manifest.items():
        target = (packaged / relative).resolve()
        if not target.is_relative_to(packaged) or not target.is_file():
            raise ValueError("missing or foreign package file: " + relative)
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != receipt["packaged_sha256"]:
            raise ValueError("packaged source hash mismatch: " + relative)
    selected = set(manifest)
    core = {
        path.relative_to(source).as_posix()
        for path in (source / "triade").rglob("*")
        if path.is_file() and path.suffix in (".py", ".sql")
    }
    result = {
        "scope": "static_generated_android_package_inventory",
        "execution_authorized": False,
        "full_runner_certified": False,
        "source_files": len(core),
        "canonical_packaged_files": len(core & selected),
        "canonical_not_selected": sorted(core - selected),
        "verified_manifest_files": len(selected),
        "entrypoints": {},
    }
    for relative in ENTRYPOINTS:
        present, absent, external = set(), set(), set()
        for name in references(source, relative):
            if name == "triade" or name.startswith("triade."):
                resolved = module_path(source, name)
                if resolved is not None:
                    (present if resolved in selected else absent).add(resolved)
                else:
                    absent.add("unresolved:" + name)
            else:
                external.add(name)
        result["entrypoints"][relative] = {
            "selected": relative in selected,
            "direct_static_present": sorted(present),
            "direct_static_not_selected": sorted(absent),
            "other_static_imports": sorted(external),
        }
    return result


def main():
    source, packaged = (Path(arg).resolve() for arg in sys.argv[1:])
    result = inventory(source, packaged)
    # Expected V149-style probe package boundary; fail if silently expanded.
    runner = result["entrypoints"]["triade/core/runner.py"]
    worker = result["entrypoints"]["triade/workers/worker_loop.py"]
    if not runner["selected"] or worker["selected"]:
        raise ValueError("unexpected Runner/WorkerLoop package boundary")
    if "triade/runtime/task_leases.py" not in worker["direct_static_present"]:
        raise ValueError("canonical task lease dependency missing")
    if (
        "triade/runtime/atomic_completion.py"
        not in worker["direct_static_not_selected"]
    ):
        raise ValueError("review atomic completion integration before expansion")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

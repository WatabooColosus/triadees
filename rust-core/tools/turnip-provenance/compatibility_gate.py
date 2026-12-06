"""H7.3F.5: offline diagnostic triage; never authorizes loading a driver."""

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

SOURCE_RUN = 47602619047
NDK = "28.2.13676358"
MAX_REPORT = 16 * 1024 * 1024
LIB = re.compile(r"[A-Za-z0-9_.+-]+\.so\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def triage(report):
    require(isinstance(report, dict), "report object")
    require(
        report.get("source_run") == SOURCE_RUN
        and report.get("ndk_revision") == NDK
        and report.get("api") == 34
        and report.get("source_kind") == "rejected_build_readelf_text_not_binary",
        "unexpected evidence identity",
    )
    require(
        report.get("audit_only") is True
        and all(
            report.get(k) is False
            for k in ("load_authorized", "physical", "production")
        ),
        "invalid authority flags",
    )
    deps, imports = report.get("dependencies"), report.get("imports")
    require(isinstance(deps, dict) and 0 < len(deps) <= 32, "dependency inventory")
    require(isinstance(imports, list) and 0 < len(imports) <= 50000, "import inventory")
    public, blocked = set(), set()
    for name, entry in deps.items():
        require(LIB.fullmatch(name) and isinstance(entry, dict), "dependency entry")
        api, stub = entry.get("ndk_public_min_api"), entry.get("api34_stub_present")
        require(
            (api is None or type(api) is int and api > 0) and type(stub) is bool,
            "dependency metadata",
        )
        candidate = api is not None and api <= 34 and stub
        require(
            entry.get("status")
            == ("PUBLIC_NDK_CANDIDATE" if candidate else "NOT_VERIFIED_PUBLIC_API34"),
            "dependency classification mismatch",
        )
        (public if candidate else blocked).add(name)
    unresolved = {"GLOBAL": [], "WEAK": []}
    seen = set()
    for item in imports:
        require(isinstance(item, dict), "import entry")
        name, bind = item.get("symbol"), item.get("binding")
        providers = item.get("candidate_direct_public_providers")
        require(
            isinstance(name, str)
            and 0 < len(name) <= 4096
            and name.isascii()
            and all(33 <= ord(c) <= 126 for c in name)
            and bind in unresolved,
            "symbol or binding",
        )
        require((name, bind) not in seen, "duplicate import")
        seen.add((name, bind))
        require(
            isinstance(providers, list)
            and all(isinstance(p, str) for p in providers)
            and len(providers) == len(set(providers))
            and set(providers) <= public,
            "invalid public provider",
        )
        if not providers:
            unresolved[bind].append(name)
    require(
        type(report.get("unmatched_strong_imports")) is int
        and report["unmatched_strong_imports"] == len(unresolved["GLOBAL"]),
        "count mismatch",
    )
    return {
        "public_candidates": sorted(public),
        "blocked_dependencies": sorted(blocked),
        "unmatched_strong_imports": sorted(unresolved["GLOBAL"]),
        "unmatched_weak_imports": sorted(unresolved["WEAK"]),
        "required_next": [
            "review_source_and_symbol_versions",
            "verify_transitive_dependencies",
            "audit_exact_binary",
            "review_license",
            "validate_on_device",
        ],
        "status": "BLOCKED" if blocked or unresolved["GLOBAL"] else "REVIEW_REQUIRED",
        "load_authorized": False,
        "physical": False,
        "production": False,
    }


def read_report(path, expected_sha):
    require(re.fullmatch("[0-9a-f]{64}", expected_sha), "invalid expected digest")
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_REPORT + 1)
    require(0 < len(raw) <= MAX_REPORT, "report size")
    require(hashlib.sha256(raw).hexdigest() == expected_sha, "report digest mismatch")
    return triage(json.loads(raw, object_pairs_hook=unique_object))


def fixture():
    return {
        "source_run": SOURCE_RUN,
        "ndk_revision": NDK,
        "api": 34,
        "source_kind": "rejected_build_readelf_text_not_binary",
        "audit_only": True,
        "load_authorized": False,
        "physical": False,
        "production": False,
        "dependencies": {
            "libc.so": {
                "ndk_public_min_api": 1,
                "api34_stub_present": True,
                "status": "PUBLIC_NDK_CANDIDATE",
            },
            "libhardware.so": {
                "ndk_public_min_api": None,
                "api34_stub_present": False,
                "status": "NOT_VERIFIED_PUBLIC_API34",
            },
        },
        "imports": [
            {
                "symbol": "test_symbol@V1",
                "binding": "GLOBAL",
                "candidate_direct_public_providers": [],
            }
        ],
        "unmatched_strong_imports": 1,
    }


class Contract(unittest.TestCase):
    def test_blocked(self):
        result = triage(fixture())
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["blocked_dependencies"], ["libhardware.so"])
        self.assertFalse(result["load_authorized"])

    def test_clean_is_not_authorized(self):
        r = fixture()
        del r["dependencies"]["libhardware.so"]
        r["imports"][0]["candidate_direct_public_providers"] = ["libc.so"]
        r["unmatched_strong_imports"] = 0
        self.assertEqual(triage(r)["status"], "REVIEW_REQUIRED")
        self.assertFalse(triage(r)["load_authorized"])

    def test_private_provider_denied(self):
        r = fixture()
        r["imports"][0]["candidate_direct_public_providers"] = ["libhardware.so"]
        with self.assertRaises(ValueError):
            triage(r)

    def test_authority_denied(self):
        r = fixture()
        r["load_authorized"] = True
        with self.assertRaises(ValueError):
            triage(r)

    def test_count_denied(self):
        r = fixture()
        r["unmatched_strong_imports"] = 0
        with self.assertRaises(ValueError):
            triage(r)

    def test_duplicate_json_denied(self):
        with self.assertRaises(ValueError):
            json.loads('{"x":1,"x":2}', object_pairs_hook=unique_object)

    def test_digest(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "report.json"
            raw = json.dumps(fixture()).encode()
            p.write_bytes(raw)
            self.assertEqual(
                read_report(p, hashlib.sha256(raw).hexdigest())["status"], "BLOCKED"
            )
            with self.assertRaises(ValueError):
                read_report(p, "0" * 64)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    else:
        try:
            require(len(sys.argv) == 3, "usage: compatibility_gate.py REPORT SHA256")
            print(json.dumps(read_report(sys.argv[1], sys.argv[2]), sort_keys=True))
        except (OSError, ValueError, TypeError) as exc:
            print(f"COMPATIBILITY_EVIDENCE_DENIED: {exc}", file=sys.stderr)
            sys.exit(2)

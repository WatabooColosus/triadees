import unittest

from upgrade_compatibility import compare


class UpgradeTest(unittest.TestCase):
    def test_conservative_upgrade(self):
        old = {
            "package": "co.wataboo.triade.multimotor.experimental",
            "version_code": 2,
            "package_checks": "PASS",
            "certificate_sha256": "a" * 64,
            "apk_sha256": "b" * 64,
        }
        new = dict(old, version_code=3, apk_sha256="c" * 64)
        self.assertEqual(compare(old, old), "ALREADY_INSTALLED")
        self.assertEqual(compare(old, new), "BLOCKED_MIGRATION")
        self.assertEqual(
            compare(old, new, migration_tested=True),
            "COMPATIBLE_FOR_OWNER_REVIEW",
        )
        cases = (
            (dict(new, package_checks="FAIL"), "BLOCKED_UNVERIFIED"),
            (dict(new, version_code=True), "BLOCKED_UNVERIFIED"),
            (dict(new, package="co.other.app"), "BLOCKED_PACKAGE"),
            (dict(new, certificate_sha256="d" * 64), "BLOCKED_SIGNER"),
            (dict(new, version_code=2), "BLOCKED_VERSION"),
            (dict(new, version_code=1), "BLOCKED_VERSION"),
            (dict(new, apk_sha256=old["apk_sha256"]), "BLOCKED_INCONSISTENT"),
        )
        for candidate, result in cases:
            with self.subTest(result=result):
                self.assertEqual(
                    compare(old, candidate, migration_tested=True), result
                )


if __name__ == "__main__":
    unittest.main()

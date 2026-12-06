"""Advisory upgrade compatibility for independently verified APK receipts."""

import re


def valid_receipt(receipt):
    if not isinstance(receipt, dict):
        return False
    version = receipt.get("version_code")
    package = receipt.get("package")
    return (
        receipt.get("package_checks") == "PASS"
        and type(version) is int
        and 0 < version <= 2100000000
        and isinstance(package, str)
        and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.]{2,127}", package) is not None
        and all(
            isinstance(receipt.get(key), str)
            and re.fullmatch(r"[a-f0-9]{64}", receipt[key]) is not None
            for key in ("apk_sha256", "certificate_sha256")
        )
    )


def compare(installed, candidate, *, migration_tested=False):
    """Only compare trusted, independently verified inputs.

    A compatible result is not permission to install. This function does
    not authenticate JSON, verify migration evidence or contact a device.
    Rotated signing lineages are deliberately unsupported.
    """
    if not valid_receipt(installed) or not valid_receipt(candidate):
        return "BLOCKED_UNVERIFIED"
    if installed["package"] != candidate["package"]:
        return "BLOCKED_PACKAGE"
    if installed["certificate_sha256"] != candidate["certificate_sha256"]:
        return "BLOCKED_SIGNER"
    if installed["apk_sha256"] == candidate["apk_sha256"]:
        if installed["version_code"] == candidate["version_code"]:
            return "ALREADY_INSTALLED"
        return "BLOCKED_INCONSISTENT"
    if candidate["version_code"] <= installed["version_code"]:
        return "BLOCKED_VERSION"
    if migration_tested is not True:
        return "BLOCKED_MIGRATION"
    return "COMPATIBLE_FOR_OWNER_REVIEW"

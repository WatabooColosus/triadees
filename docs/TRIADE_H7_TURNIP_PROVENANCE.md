# H7.3C — offline driver provenance gate
Agencia Digital Wataboo. H7.3B 47600112617 PASS. Offline host tool
verifies allowlist metadata, exact SHA256 and byte size, regular file
without final symlink/hardlink, ARM64 shared ELF, bounded headers,
16 KiB aligned non-WX segments, non-executable stack if declared.
Repository catalog is intentionally empty. Only reviewed changes to
trusted source may add an entry; a downloaded driver cannot self-approve.
Source revision and license field are assertions from that trusted
catalog, not independent build provenance proof. No signed catalog,
dependency/SONAME audit, loader integration or post-audit path protection
yet. No load authorization even on audit success. Synthetic test ELF is
not executable or an actual Mesa driver. API 29–35 conservative lab range.
Next verify actual pinned Mesa source/build and license evidence, binary
dependencies, private staging and exact bytes at load; do not promote
before security and physical tests. No production changes.

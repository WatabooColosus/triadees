# M04 verified independent model store laboratory

Migrates the original VerifiedModelStore contract to a separate Rust crate.
Pinned Qwen and Nomic identities and size limits are reused. The streaming
import verifies SHA-256 and byte limits before publication; syncs the file;
uses an atomic no-clobber hard link with content-addressed names; removes
partials on ordinary error; verifies again on acquisition. Concurrent
imports may reuse the same valid object. A corrupted existing target is
rejected, not overwritten. Tests include stream failure and retry, corruption,
oversize, empty source, tampering and concurrent import.

Only the host laboratory is tested here; CI downloads an actual Qwen file
and the Rust executable independently verifies and imports it. The application
does not download models yet. The root must be private and controlled by a
trusted adapter. No protection against a hostile process mutating the root
between checks, no boot-time cleanup of crash leftovers, no Android filesystem
or permission gate, no quota/free-space policy, no manifest signatures,
no download resume, no model role routing, and no production integration.
Hard-link support and directory sync must be certified on Android. Lockfile
generated in CI is bootstrap evidence pending exact commit. No V129 database,
model assets or user files touched.

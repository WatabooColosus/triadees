# H7.2E — OpenCL isolated JNI cross-build
Agencia Digital Wataboo. In-process preflight requires a unique available
GPU, exact printable Adreno name/driver, compiler and 64 correct compute
values before inference. Existing ordinary probe behavior is preserved.
Fixed safe-12 JNI checks bounded engine logs against preflight identity,
rejects missing/contradictory offload and returns nine metrics only on
valid native output; semantic validation remains caller responsibility.
Elapsed includes preflight; CPU/Vulkan timing comparisons need a matching
measurement boundary. Native link permits unresolved transitive vendor
symbols, not direct unresolved JNI symbols; vendor runtime is not shipped.
The admission-only service remains fail-closed, no manifest/production
change, no Android runtime or physical inference claim. Next stage
fixture with actual JNI loading, negative unavailable behavior, and
authorization-safe receipts. No new permissions. V129 intact.

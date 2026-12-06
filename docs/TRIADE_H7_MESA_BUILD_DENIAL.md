# H7.3F.2 — Real ARM64 build, admission denied

Agencia Digital Wataboo. Source run 47602619047, commit
263e3db7463fecc14336ba319fd7c2c43ef5f271. Verified GitHub artifact
15967519662 ZIP SHA256
774002677ebddac50db128ff25be63ca81e3b61c8cc051ad9762c48b48fe3cd8.
Downloaded archive hash matched. Build log: [681/681] link succeeded;
13/13 audit fixture tests passed; offline binary audit returned exit 2.
Reported driver SHA256
731cefbce072a118a45e2187d0a2c180570e66cf798367df7a7e8b9e39c3b423,
size 16199400 bytes. The archive contains metadata, not driver bytes.

The actual ELF report contains DT_RUNPATH (0x1d) with
$ORIGIN/../../android_stub. DT_NEEDED includes libcutils.so,
libhardware.so, libnativewindow.so and libsync.so in addition to
libc.so, libm.so, libdl.so, liblog.so and libz.so.
These first four are outside the current conservative dependency policy.
Do not broaden the allowlist or bundle platform stub libraries.
libnativewindow is an NDK library, but adding it alone does not solve
the other dependencies. Meson installation may remove build RUNPATH,
but must not be interpreted as evidence of dependency compatibility.
Android private library visibility and exact imported symbols need
separate review. The original build used a compile-only downgrade of
C++ narrowing errors; additional warnings appeared in tu_knl_kgsl.cc.
No claim that those conversions are safe.

Decision: keep Turnip denied, retain CPU/system Vulkan as existing
experimental paths, continue independent accelerator work. Next
Turnip step: compare installed ELF (no loading), identify dependency
ownership and actual public ABI, evaluate supported upstream packaging
without granting private library access. No driver distributed,
no root, no global driver replacement, no physical verification.
V129 and H6.4 package unchanged. Bodega deferred.

Evidence:
https://github.com/WatabooColosus/triadees/actions/runs/47602619047
https://github.com/WatabooColosus/triadees/actions/runs/47602619047/artifacts/15967519662

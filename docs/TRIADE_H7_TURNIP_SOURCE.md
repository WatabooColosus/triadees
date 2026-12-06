# H7.3A — Turnip integration boundary
Agencia Digital Wataboo. OpenCL runtime negative certification
47598883174 PASS. ARM64 fixture artifact15965344235, physical NOT_RUN.
Turnip is a Vulkan driver, not an independent model format or new
hardware. Upstream libadrenotools 8fae8ce254dfc1344527e05301e43f37dea2df80
and its exact gitlink aa3975893d83ef1bc84c321ec60c65fbf1287887
are reviewed as experimental dependencies. CI compiles in isolation
and retains ELF metadata only, no binary distribution or execution.
Upstream uses internal linker hooks; security and Android version
compatibility must be reviewed before any integration. No file redirect,
GPU turbo, global driver changes or privileged access are authorized.
Pinned llama.cpp 8b8de44c287ae2390adbb7a6d7e251f514602c43 Vulkan backend
initializes dispatcher with vkGetInstanceProcAddr from linked loader.
A successful independent loader open does not prove llama.cpp uses it.
Next: define explicit driver dispatch contract, provenance and hash of
a compatible Mesa build, private scope, fail closed on stock fallback,
and verify Vulkan device driver properties and compute before inference.
No driver downloaded or installed on owner hardware; no new permissions.
V129 and b82594f certified candidate unchanged. Bodega remains deferred.
References:
https://github.com/bylaws/libadrenotools/tree/8fae8ce254dfc1344527e05301e43f37dea2df80
https://github.com/ggml-org/llama.cpp/tree/8b8de44c287ae2390adbb7a6d7e251f514602c43

# H2D.1 — OpenCL compute availability
Standalone public OpenCL 1.2 loader probe, fixed name libOpenCL.so on
Android. No private vendor path or namespace workaround. Host software
PoCL CPU computes 64 integer outputs 42..105, strict GPU path rejects
CPU-only device. ARM64 API28 build, 16KiB alignment, no required OpenCL
link dependency. No inference, no physical GPU proof, no product change.
App integration later needs optional uses-native-library libOpenCL.so
(required=false) for target SDK31+, device vendor must expose it.
https://developer.android.com/guide/topics/manifest/uses-native-library-element
https://registry.khronos.org/OpenCL/specs/unified/html/OpenCL_API.html
Manual standalone test requires user consent, private executable path,
timeout and adequate resources. Shell visibility is not evidence of
APK namespace access. No automatic invocation. No driver download.
Cumulative candidate 47579740157 passed including separate Vulkan shader
process and software tools, artifact 15958396703. Model inference remains
CPU in candidate. Multi-case regression 47580654218 pending.
V129 unchanged.

## H2D.1 compilation incident
Run 47580852883 failed in host compilation (GCC changes-meaning for
function pointer members and misleading-indentation in cleanup).
Qualify decltype against the global C API, brace cleanup branches,
and mark argv unused only in Android build. Retain -Werror, all
64 expected results and CPU-only negative test. No deployment or
additional engine. Revalidation pending.

# H7.3B — explicit Turnip dispatch contract
Agencia Digital Wataboo. H7.3A 47599434067 PASS.
Observation uses caller-supplied live instance and PFN_vkGetInstanceProcAddr
only. Reject missing symbols, multiple devices, CPU/software, stock Qualcomm,
non-Adreno vendor, pre-1.2 API, inconsistent properties and no compute queue.
Requires driverID VK_DRIVER_ID_MESA_TURNIP (18), vendor 0x5143 and integrated
GPU. Conservative profile; legitimate alternative configurations may be denied.
Names are bounded; identity reported by driver is not cryptographic proof.
Caller must separately ensure instance API >=1.2, pinned driver provenance,
same actual dispatch in inference, correct compute and physical observations.
No driver loading, no linker hooks, no system changes, no JNI or APK changes.
Host synthetic dispatch tests and cross-build only. No libvulkan direct link.
References: https://docs.vulkan.org/spec/latest/chapters/devsandqueues.html
https://chromium.googlesource.com/external/github.com/Mesa3D/mesa/+/5a37340689d08f5246ebbb6834aab57aaaa2f713/src/freedreno/vulkan/tu_device.cc

# H7.2H — translated ABI regression
Agencia Digital Wataboo. Run47598538669 passed APK packaging and failed
negative x86 fixture assertion before service dispatch: SUPPORTED_ABIS
contained arm64-v8a. Java-only x86 emulator can advertise translated ABI.
Use process os.arch plus is64Bit and advertised ABI for conservative
admission, deny unknown or x86 process even if ARM64 declared.
This is not native hardware attestation and translated ARM64 process
might still report aarch64; physical identity/offload tests remain required.
Host nine boundary cases and actual monitored negative service test.
No changes to ARM64 binaries or certified APK. Physical NOT_RUN.

package co.wataboo.triade.cognitivelab;

/** Conservative Java process ABI screen, not hardware attestation. */
final class OpenClProcessAbi {
    private OpenClProcessAbi() {}
    static boolean nativeArm64(String arch, boolean is64Bit, String[] abis) {
        if (!is64Bit || (!"aarch64".equals(arch) && !"arm64".equals(arch)) || abis == null)
            return false;
        for (String abi:abis) if ("arm64-v8a".equals(abi)) return true;
        return false;
    }
}

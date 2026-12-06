package co.wataboo.triade.cognitivelab;

public final class OpenClProcessAbiTest {
    private static void check(boolean condition) {
        if (!condition) throw new AssertionError("ABI gate");
    }
    public static void main(String[] args) {
        String[] translated={"x86_64","arm64-v8a"};
        check(!OpenClProcessAbi.nativeArm64("x86_64",true,translated));
        check(!OpenClProcessAbi.nativeArm64("amd64",true,translated));
        check(!OpenClProcessAbi.nativeArm64("aarch64",false,translated));
        check(!OpenClProcessAbi.nativeArm64("aarch64",true,new String[]{"x86_64"}));
        check(!OpenClProcessAbi.nativeArm64("",true,translated));
        check(!OpenClProcessAbi.nativeArm64(null,true,translated));
        check(!OpenClProcessAbi.nativeArm64("aarch64",true,null));
        check(OpenClProcessAbi.nativeArm64("aarch64",true,new String[]{"arm64-v8a"}));
        check(OpenClProcessAbi.nativeArm64("arm64",true,new String[]{"arm64-v8a"}));
        System.out.println("H7_OPENCL_ABI_GATE_PASS cases=9 synthetic=true");
    }
}

package co.wataboo.triade.cognitivelab;

/** Admission-only private fixture. No native entrypoint until identity contract is wired. */
public final class IsolatedOpenClService extends IsolatedInferenceService {
    @Override protected String backendName() { return "opencl-safe-12"; }
    @Override protected int metricsCount() { return 9; }
    @Override protected byte[] generate(byte[] path, int testCase, long[] metrics) {
        // Fail closed: no native call and no CPU fallback.
        metrics[0] = -11;
        return null;
    }
}

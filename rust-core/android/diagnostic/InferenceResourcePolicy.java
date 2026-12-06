package co.wataboo.triade.cognitivelab;

/** Pure conservative resource policy. No authority to dispatch or select a motor. */
final class InferenceResourcePolicy {
    enum Decision { ALLOW, STALE, INVALID, LOW_MEMORY, THERMAL, BATTERY }

    private InferenceResourcePolicy() {}

    static Decision evaluate(long now, long sampled, long ramMib, int thermal,
                             int battery, int plugged, boolean low, boolean active) {
        if (now < 0 || sampled < 0 || sampled > now || ramMib < 0
                || thermal < 0 || thermal > 6 || battery < 0 || battery > 100
                || (plugged != 0 && plugged != 1)) return Decision.INVALID;
        if (now - sampled > 5000) return Decision.STALE;
        if (low || ramMib < (active ? 1024 : 2048)) return Decision.LOW_MEMORY;
        if (thermal > 1) return Decision.THERMAL;
        if (plugged == 0 && battery < 30) return Decision.BATTERY;
        return Decision.ALLOW;
    }
}

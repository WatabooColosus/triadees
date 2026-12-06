package co.wataboo.triade.cognitivelab;

import static co.wataboo.triade.cognitivelab.InferenceResourcePolicy.Decision.*;

public final class InferenceResourcePolicyTest {
    private static void expect(InferenceResourcePolicy.Decision actual,
                               InferenceResourcePolicy.Decision expected) {
        if (actual != expected) throw new AssertionError(actual + " != " + expected);
    }
    private static InferenceResourcePolicy.Decision test(long now,long sampled,long ram,
            int thermal,int battery,int plugged,boolean low,boolean active) {
        return InferenceResourcePolicy.evaluate(now,sampled,ram,thermal,battery,plugged,low,active);
    }
    public static void main(String[] args) {
        expect(test(100,100,2048,1,30,0,false,false),ALLOW);
        expect(test(100,100,2047,1,30,0,false,false),LOW_MEMORY);
        expect(test(100,100,1024,1,30,0,false,true),ALLOW);
        expect(test(100,100,1023,1,30,0,false,true),LOW_MEMORY);
        expect(test(100,100,4096,1,90,1,true,true),LOW_MEMORY);
        expect(test(100,100,4096,2,90,1,false,true),THERMAL);
        expect(test(100,100,4096,1,29,0,false,true),BATTERY);
        expect(test(100,100,4096,1,29,1,false,true),ALLOW);
        expect(test(5101,100,4096,1,90,1,false,true),STALE);
        expect(test(5100,100,4096,1,90,1,false,true),ALLOW);
        expect(test(100,101,4096,1,90,1,false,true),INVALID);
        expect(test(100,100,4096,-1,90,1,false,true),INVALID);
        expect(test(100,100,4096,1,101,1,false,true),INVALID);
        expect(test(100,100,4096,1,90,-1,false,true),INVALID);
        expect(test(100,100,-1,1,90,1,false,true),INVALID);
        System.out.println("H64_RESOURCE_POLICY_PASS checks=15 host=true physical=false production=false");
    }
}

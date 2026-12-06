package co.wataboo.triade.cognitivelab;
public final class DiagnosticBatchWireTest {
    public static void main(String[] args){
        DiagnosticBatchWire b=new DiagnosticBatchWire(false,"fixture");
        b.completed(0,1,new long[]{0,12,1,100,512000,0},new byte[]{98,108,117,101});
        b.workerLost(true);
        if(b.canContinue()||!b.snapshot().equals("h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\t626c7565\nT"))
            throw new AssertionError("wire");
        System.out.println("H64_DIAGNOSTIC_WIRE_JAVA_PASS synthetic=true");
    }
}

package co.wataboo.triade.cognitivelab;
public final class DiagnosticReceiptGateTest {
    static DiagnosticReceiptGate gate(boolean gpu){return new DiagnosticReceiptGate(100,10,22,0,500,400,gpu);}
    static final long[] CPU={0,12,1,100,512000,0};
    static final long[] GPU={0,12,1,100,512000,12,12,25,1048576};
    static boolean accept(DiagnosticReceiptGate g,int uid,int nonce,int pid,long session,long now,String backend,
        boolean physical,boolean route,int samples,long[] m){
        return g.accept(uid,2,0,nonce,pid,session,now,backend,"COMPLETED",physical,route,samples,m,new byte[]{98});
    }
    static void require(boolean b){if(!b)throw new AssertionError();}
    public static void main(String[] args){
        DiagnosticReceiptGate c=gate(false);
        require(!accept(c,101,22,11,500,100,"cpu",false,false,1,CPU));
        require(!accept(c,100,23,11,500,100,"cpu",false,false,1,CPU));
        require(!accept(c,100,22,10,500,100,"cpu",false,false,1,CPU));
        require(!accept(c,100,22,11,501,100,"cpu",false,false,1,CPU));
        require(!accept(c,100,22,11,500,400,"cpu",false,false,1,CPU));
        require(!accept(c,100,22,11,500,100,"cpu",true,false,1,CPU));
        require(!accept(c,100,22,11,500,100,"cpu",false,true,1,CPU));
        require(!accept(c,100,22,11,500,100,"cpu",false,false,0,CPU));
        require(!accept(c,100,22,11,500,100,"vulkan-safe-12",false,false,1,GPU));
        require(accept(c,100,22,11,500,100,"cpu",false,false,1,CPU));
        require(!accept(c,100,22,11,500,100,"cpu",false,false,1,CPU));
        DiagnosticReceiptGate g=gate(true);
        long[] wrong=GPU.clone();wrong[6]=13;
        require(!accept(g,100,22,11,500,100,"vulkan-safe-12",false,false,1,wrong));
        require(accept(g,100,22,11,500,100,"vulkan-safe-12",false,false,1,GPU));
        require(gate(false).accept(100,2,0,22,11,500,100,"cpu","BUSY",false,false,0,null,null));
        require(!gate(false).accept(100,2,0,22,11,500,100,"cpu","BUSY",false,false,0,CPU,null));
        System.out.println("H64_RECEIPT_CHANNEL_GATE_PASS checks=15 synthetic=true physical=false production=false");
    }
}

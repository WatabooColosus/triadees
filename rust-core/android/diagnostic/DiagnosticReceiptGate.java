package co.wataboo.triade.cognitivelab;

/** Correlation and bounds only. Not physical attestation or authorization. */
final class DiagnosticReceiptGate {
    final int uid, parentPid, nonce, testCase;
    final long session, deadline;
    final boolean vulkan;
    private boolean consumed;
    DiagnosticReceiptGate(int uid,int parentPid,int nonce,int testCase,long session,long deadline,boolean vulkan) {
        if(uid<0||parentPid<=0||nonce<=0||testCase<0||testCase>3||session<=0||deadline<=0)
            throw new IllegalArgumentException("identity");
        this.uid=uid;this.parentPid=parentPid;this.nonce=nonce;this.testCase=testCase;
        this.session=session;this.deadline=deadline;this.vulkan=vulkan;
    }
    boolean accept(int sendingUid,int what,int which,int receivedNonce,int pid,long currentSession,long now,
                   String backend,String status,boolean physical,boolean route,int samples,long[] metrics,byte[] output) {
        if(consumed||sendingUid!=uid||what!=2||which!=testCase||receivedNonce!=nonce||
            pid<=0||pid==parentPid||currentSession!=session||now<0||now>=deadline||
            physical||route||!(vulkan?"vulkan-safe-12":"cpu").equals(backend)||status==null)return false;
        if("COMPLETED".equals(status)){
            if(samples<=0||metrics==null||metrics.length!=(vulkan?9:6)||output==null||
                output.length==0||output.length>256||metrics[0]!=0||metrics[1]<1||metrics[1]>512||
                metrics[2]<1||metrics[2]>16||metrics[3]<1||metrics[3]>180000||
                metrics[4]<1||metrics[4]>65536L*1024||metrics[5]!=(vulkan?12:0))return false;
            if(vulkan&&(metrics[6]<1||metrics[6]>12||metrics[7]<metrics[6]||metrics[7]>4096||
                metrics[8]<1||metrics[8]>65536L*1024*1024))return false;
        }else{
            switch(status){
                case "BUSY":case "MODEL_MISSING":case "MODEL_PATH_REJECTED":case "MODEL_UNVERIFIED":
                case "RESOURCE_GATE":case "MONITOR_UNAVAILABLE":case "FAILED":case "BLOCKED":
                    if(metrics!=null||output!=null)return false;break;
                case "NATIVE_FAILED":
                    if(metrics==null||metrics.length!=(vulkan?9:6)||
                        (output!=null&&output.length>256))return false;break;
                default:return false;
            }
        }
        consumed=true;
        return true;
    }
}

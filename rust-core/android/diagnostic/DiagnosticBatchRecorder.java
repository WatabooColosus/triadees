package co.wataboo.triade.cognitivelab;

import android.content.Context;
import android.os.Bundle;

/** Explicit local diagnostic batch; only correlated callback receipts enter.
 * Not registered in UI. A session loss discards uncommitted observations.
 */
final class DiagnosticBatchRecorder {
    private final Context context;
    private final DiagnosticReceiptClient client;
    private final DiagnosticBatchWire wire;
    private final boolean vulkan;
    private final long session;
    private final String reference="lab-observation:"+java.util.UUID.randomUUID();
    private boolean pending,closed;
    DiagnosticBatchRecorder(Context c,boolean vulkan){
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0)throw new IllegalStateException("locked");
        this.vulkan=vulkan;client=new DiagnosticReceiptClient(context);
        wire=new DiagnosticBatchWire(vulkan,LocalIdentity.installation(context));
    }
    // Called on main thread by a future explicit diagnostic UI.
    boolean next(boolean consent,DiagnosticReceiptClient.Result result){
        if(closed||pending||!wire.canContinue()||LocalIdentity.session(context)!=session||result==null)return false;
        pending=true;
        boolean started=client.start(vulkan,wire.nextCase(),consent,(transport,receipt)->{
            pending=false;
            if(LocalIdentity.session(context)!=session){closed=true;result.accept("SESSION_REVOKED",null);return;}
            if("CORRELATED_LAB_RECEIPT".equals(transport)&&receipt!=null){
                String status=receipt.getString("status","");
                if("COMPLETED".equals(status))wire.completed(receipt.getInt("case"),receipt.getInt("monitor_samples"),
                    receipt.getLongArray("metrics"),receipt.getByteArray("output"));
                else if("NATIVE_FAILED".equals(status))wire.workerLost(false);
                // Admission denials are not trials.
            }else if("TIMEOUT".equals(transport)||"PROCESS_EXIT".equals(transport))wire.workerLost("TIMEOUT".equals(transport));
            result.accept(transport,receipt);
        });
        if(!started)pending=false;
        return started;
    }
    // Explicit commit; do not call on UI thread. Caller must serialize with
    // main-thread next()/cancel(). No commit if session has expired.
    int commit(CognitiveBridge bridge){
        if(closed||pending||LocalIdentity.session(context)!=session)return -1;
        int code=bridge.recordDiagnosticBatch(session,reference,wire.snapshot());
        if(code==0)closed=true;
        return code;
    }
    void cancel(){client.cancel();closed=true;}
}

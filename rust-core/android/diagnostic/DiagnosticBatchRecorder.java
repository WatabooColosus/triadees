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
    private boolean pending,closed,committing;
    int count(){return wire.count();}
    boolean pending(){return pending||committing;}
    boolean valid(){return !closed&&LocalIdentity.session(context)==session;}
    boolean canContinue(){return valid()&&!pending()&&wire.canContinue();}
    boolean canCommit(){return valid()&&!pending()&&wire.count()>0;}
    boolean vulkan(){return vulkan;}
    DiagnosticBatchRecorder(Context c,boolean vulkan){
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0)throw new IllegalStateException("locked");
        this.vulkan=vulkan;client=new DiagnosticReceiptClient(context);
        wire=new DiagnosticBatchWire(vulkan,LocalIdentity.installation(context));
    }
    // Called on main thread by a future explicit diagnostic UI.
    boolean next(boolean consent,DiagnosticReceiptClient.Result result){
        if(!canContinue()||result==null)return false;
        pending=true;
        boolean started=client.start(vulkan,wire.nextCase(),consent,(transport,receipt)->{
            pending=false;
            if(closed||LocalIdentity.session(context)!=session){closed=true;result.accept("SESSION_REVOKED",null);return;}
            if("CORRELATED_LAB_RECEIPT".equals(transport)&&receipt!=null){
                String status=receipt.getString("status","");
                try{if("COMPLETED".equals(status))wire.completed(receipt.getInt("case"),receipt.getInt("monitor_samples"),
                    receipt.getLongArray("metrics"),receipt.getByteArray("output"));
                else if("NATIVE_FAILED".equals(status))wire.workerLost(false);
                }catch(RuntimeException malformed){closed=true;result.accept("INVALID_BATCH",null);return;}
                // Admission denials are not trials.
            }else if("TIMEOUT".equals(transport)||"PROCESS_EXIT".equals(transport))wire.workerLost("TIMEOUT".equals(transport));
            result.accept(transport,receipt);
        });
        if(!started)pending=false;
        return started;
    }
    // Freeze a snapshot on main, then commit on an independent thread.
    // No mutable wire or recorder state is touched by that thread.
    boolean commit(java.util.function.IntConsumer result){
        if(!canCommit()||result==null)return false;
        final String payload=wire.snapshot();
        committing=true;
        android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
        new Thread(()->{
            int code=-3;
            try{code=new CognitiveBridge(context).recordDiagnosticBatch(session,reference,payload);}
            catch(Exception ignored){}
            final int status=code;
            main.post(()->{committing=false;if(status==0)closed=true;result.accept(status);});
        },"motor-journal-commit").start();
        return true;
    }
    void cancel(){closed=true;client.cancel();}
}

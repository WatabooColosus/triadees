package co.wataboo.triade.cognitivelab;

import android.content.Context;

/** Main-thread owned draft. Every dispatch has a durable intent first. */
final class DiagnosticBatchRecorder {
    private final Context context;
    private final DiagnosticReceiptClient client;
    private final DiagnosticBatchWire wire;
    private final boolean vulkan;
    private final long session;
    private final String reference;
    private boolean pending,closed,committing,interrupted,frozen;
    int count(){return wire.count();}
    boolean pending(){return pending||committing;}
    boolean valid(){return !closed&&LocalIdentity.session(context)==session;}
    boolean canContinue(){return valid()&&!pending()&&!interrupted&&!frozen&&wire.canContinue();}
    boolean canCommit(){return valid()&&!pending()&&!frozen&&wire.count()>0;}
    boolean vulkan(){return vulkan;}
    boolean interrupted(){return interrupted;}
    boolean frozen(){return frozen;}
    private void checkpoint(String state)throws java.io.IOException{
        new DiagnosticDraft(reference,state,wire.checkpoint()).save(context);
    }
    DiagnosticBatchRecorder(Context c,boolean gpu)throws java.io.IOException{
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0||DiagnosticDraft.exists(context))throw new IllegalStateException("locked or draft exists");
        vulkan=gpu;client=new DiagnosticReceiptClient(context);
        wire=new DiagnosticBatchWire(gpu,LocalIdentity.installation(context));
        reference="lab-observation:"+java.util.UUID.randomUUID();
        checkpoint("ready");
    }
    private DiagnosticBatchRecorder(Context c,DiagnosticDraft saved)throws java.io.IOException{
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0)throw new IllegalStateException("locked");
        wire=DiagnosticBatchWire.restore(saved.payload,LocalIdentity.installation(context));
        vulkan=wire.gpu();client=new DiagnosticReceiptClient(context);reference=saved.reference;
        interrupted="inflight".equals(saved.state)||"interrupted".equals(saved.state);
        frozen="committing".equals(saved.state);
        if(interrupted)checkpoint("interrupted");
    }
    static DiagnosticBatchRecorder restore(Context c)throws java.io.IOException{
        if(!LocalIdentity.unlocked(c))throw new IllegalStateException("locked");
        return new DiagnosticBatchRecorder(c,DiagnosticDraft.load(c));
    }
    boolean next(boolean consent,DiagnosticReceiptClient.Result result){
        if(!consent||!canContinue()||result==null)return false;
        try{checkpoint("inflight");}catch(java.io.IOException e){return false;}
        pending=true;
        boolean started=client.start(vulkan,wire.nextCase(),true,(transport,receipt)->{
            pending=false;
            if(closed||LocalIdentity.session(context)!=session){
                interrupted=true;closed=true;result.accept("SESSION_REVOKED",null);return;
            }
            try{
                if("CORRELATED_LAB_RECEIPT".equals(transport)&&receipt!=null){
                    String status=receipt.getString("status","");
                    if("COMPLETED".equals(status))wire.completed(receipt.getInt("case"),receipt.getInt("monitor_samples"),
                        receipt.getLongArray("metrics"),receipt.getByteArray("output"));
                    else if("NATIVE_FAILED".equals(status))wire.workerLost(false);
                    else if("FAILED".equals(status)||"BLOCKED".equals(status))interrupted=true;
                }else if("TIMEOUT".equals(transport)||"PROCESS_EXIT".equals(transport)){
                    wire.workerLost("TIMEOUT".equals(transport));
                }else if(!"BIND_REFUSED".equals(transport)&&!"BIND_FAILED".equals(transport)){
                    interrupted=true;
                }
                checkpoint(interrupted?"interrupted":"ready");
            }catch(Exception malformed){
                interrupted=true;closed=true;result.accept("CHECKPOINT_UNCONFIRMED",null);return;
            }
            result.accept(transport,receipt);
        });
        if(!started&&pending){
            pending=false;
            try{checkpoint("ready");}catch(java.io.IOException e){closed=true;}
        }
        return started;
    }
    boolean commit(java.util.function.IntConsumer result){
        if(!canCommit()||result==null)return false;
        final String payload=wire.snapshot();
        try{checkpoint("committing");}catch(java.io.IOException e){return false;}
        committing=true;frozen=true;
        android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
        new Thread(()->{
            int code=-3;
            try{code=new CognitiveBridge(context).recordDiagnosticBatch(session,reference,payload);}
            catch(Exception ignored){}
            final int status=code;
            main.post(()->{
                committing=false;
                if(status==0){closed=true;DiagnosticDraft.delete(context);}
                // Nonzero or process loss: freeze. Never append after an uncertain commit.
                result.accept(status);
            });
        },"motor-journal-commit").start();
        return true;
    }
    void pause(){closed=true;client.cancel();}
    void discard(){
        if(committing)throw new IllegalStateException("commit active");
        pause();DiagnosticDraft.delete(context);
    }
}

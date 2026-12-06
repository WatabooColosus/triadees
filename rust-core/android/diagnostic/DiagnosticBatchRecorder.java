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
    private final StringBuilder metabolic=new StringBuilder("metabolic-v1");
    private boolean pending,closed,committing,interrupted,frozen;
    private static volatile boolean journalBusy;
    static boolean journalBusy(){return journalBusy;}
    int count(){return wire.count();}
    boolean pending(){return pending||committing;}
    boolean valid(){return !closed&&LocalIdentity.session(context)==session;}
    boolean canContinue(){return valid()&&!pending()&&!interrupted&&!frozen&&wire.canContinue();}
    boolean canCommit(){return valid()&&!pending()&&!journalBusy&&!frozen&&wire.count()>0;}
    boolean vulkan(){return vulkan;}
    boolean interrupted(){return interrupted;}
    boolean frozen(){return frozen;}
    private void checkpoint(String state)throws java.io.IOException{
        new DiagnosticDraft(reference,state,wire.checkpoint()+"\n@telemetry\n"+metabolic).save(context);
    }
    DiagnosticBatchRecorder(Context c,boolean gpu)throws java.io.IOException{
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0||journalBusy||DiagnosticDraft.exists(context))throw new IllegalStateException("locked or draft exists");
        vulkan=gpu;client=new DiagnosticReceiptClient(context);
        wire=new DiagnosticBatchWire(gpu,LocalIdentity.installation(context));
        reference="lab-observation:"+java.util.UUID.randomUUID();
        checkpoint("ready");
    }
    private DiagnosticBatchRecorder(Context c,DiagnosticDraft saved)throws java.io.IOException{
        context=c.getApplicationContext();session=LocalIdentity.session(context);
        if(session==0)throw new IllegalStateException("locked");
        String[] parts=saved.payload.split("\n@telemetry\n",-1);
        if(parts.length>2)throw new IllegalArgumentException("draft sections");
        wire=DiagnosticBatchWire.restore(parts[0],LocalIdentity.installation(context));
        if(parts.length==2){
            if(!parts[1].startsWith("metabolic-v1")||parts[1].length()>2048)throw new IllegalArgumentException("telemetry draft");
            metabolic.setLength(0);metabolic.append(parts[1]);
        }
        vulkan=wire.gpu();client=new DiagnosticReceiptClient(context);reference=saved.reference;
        interrupted="inflight".equals(saved.state)||"interrupted".equals(saved.state);
        frozen="committing".equals(saved.state);
        if(interrupted)checkpoint("interrupted");
    }
    static DiagnosticBatchRecorder restore(Context c)throws java.io.IOException{
        if(journalBusy||!LocalIdentity.unlocked(c))throw new IllegalStateException("locked");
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
                    if("COMPLETED".equals(status)){
                        int slot=wire.count();
                        wire.completed(receipt.getInt("case"),receipt.getInt("monitor_samples"),
                            receipt.getLongArray("metrics"),receipt.getByteArray("output"));
                        long[] a=receipt.getLongArray("device_telemetry_v1");
                        if(MotorTelemetry.valid(a)){
                            StringBuilder line=new StringBuilder("\n"+slot+":");
                            for(int i=0;i<a.length;i++){if(i>0)line.append(',');line.append(a[i]);}
                            if(metabolic.length()+line.length()>2048)throw new IllegalStateException("telemetry bounds");
                            metabolic.append(line);
                        }
                    }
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
        final String payload=wire.snapshot(),observations=metabolic.toString();
        try{checkpoint("committing");}catch(java.io.IOException e){return false;}
        committing=true;frozen=true;journalBusy=true;
        android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
        new Thread(()->{
            int code=-3;
            try{CognitiveBridge b=new CognitiveBridge(context);code=b.recordDiagnosticBatch(session,reference,payload);
                if(code==0&&!observations.equals("metabolic-v1")&&b.attachMotorTelemetry(session,reference,observations)<=0)code=-3;}
            catch(Exception ignored){}
            final int status=code;
            main.post(()->{
                committing=false;journalBusy=false;
                if(status==0){closed=true;DiagnosticDraft.delete(context);}
                // Nonzero or process loss: freeze. Never append after an uncertain commit.
                result.accept(status);
            });
        },"motor-journal-commit").start();
        return true;
    }
    boolean canReconcile(){return valid()&&!pending()&&!journalBusy&&frozen&&wire.count()>0;}
    boolean reconcile(java.util.function.IntConsumer result){
        if(!canReconcile()||result==null)return false;
        final String payload=wire.snapshot(),observations=metabolic.toString();
        committing=true;journalBusy=true;
        android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
        new Thread(()->{
            int code=-3;
            try{CognitiveBridge b=new CognitiveBridge(context);code=b.reconcileDiagnosticBatch(session,reference,payload);
                if(code==1&&!observations.equals("metabolic-v1")&&b.attachMotorTelemetry(session,reference,observations)<=0)code=-3;}
            catch(Exception ignored){}
            final int status=code;
            main.post(()->{
                committing=false;journalBusy=false;
                if(!closed&&LocalIdentity.session(context)==session){
                    if(status==1){closed=true;DiagnosticDraft.delete(context);}
                    else if(status==0){
                        // No saved summary. Only allow explicit save of the known
                        // prefix; never resume dispatch after uncertain commit.
                        try{checkpoint("interrupted");frozen=false;interrupted=true;}
                        catch(java.io.IOException e){result.accept(-3);return;}
                    }
                }
                result.accept(status);
            });
        },"motor-journal-reconcile").start();
        return true;
    }
    void pause(){closed=true;client.cancel();}
    void discard(){
        if(committing||journalBusy)throw new IllegalStateException("commit active");
        pause();DiagnosticDraft.delete(context);
    }
}

package co.wataboo.triade.cognitivelab;

import android.content.*;
import android.os.*;
import java.security.SecureRandom;

/** Owner-session-bound, main-thread client. No automatic dispatch or journal write. */
final class DiagnosticReceiptClient {
    interface Result { void accept(String transport, Bundle receipt); }
    private final Context context;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final SecureRandom random=new SecureRandom();
    private static volatile DiagnosticReceiptClient active;
    static boolean busy(){return active!=null;}
    private ServiceConnection connection;
    private DiagnosticReceiptGate gate;
    private Result callback;
    private final Runnable guard=new Runnable(){
        @Override public void run(){
            if(connection==null||gate==null)return;
            if(LocalIdentity.session(context)!=gate.session){finish("SESSION_REVOKED",null);return;}
            if(SystemClock.elapsedRealtime()>=gate.deadline){finish("TIMEOUT",null);return;}
            main.postDelayed(this,250);
        }
    };
    DiagnosticReceiptClient(Context c){context=c.getApplicationContext();}
    private static void mainOnly(){
        if(Looper.myLooper()!=Looper.getMainLooper())throw new IllegalStateException("main thread required");
    }
    boolean start(boolean vulkan,int testCase,boolean explicitConsent,Result result){
        mainOnly();
        if(active!=null||!explicitConsent||result==null||testCase<0||testCase>3)return false;
        if(vulkan&&(Build.VERSION.SDK_INT<29||!java.util.Arrays.asList(Build.SUPPORTED_ABIS).contains("arm64-v8a")
            ||!new java.io.File(context.getApplicationInfo().nativeLibraryDir,"libtriade_isolated_vulkan.so").isFile()))return false;
        long session=LocalIdentity.session(context),now=SystemClock.elapsedRealtime();
        // One trial must finish within the current owner session.
        if(session==0||session-now<195000)return false;
        int nonce=random.nextInt(Integer.MAX_VALUE-1)+1;
        DiagnosticReceiptGate current=new DiagnosticReceiptGate(android.os.Process.myUid(),android.os.Process.myPid(),
            nonce,testCase,session,now+190000,vulkan);
        gate=current;callback=result;active=this;
        Messenger receiver=new Messenger(new Handler(Looper.getMainLooper(),msg->{
            if(gate!=current||connection==null)return true;
            if(msg.sendingUid!=current.uid||msg.what!=2||msg.arg1!=testCase||msg.arg2!=nonce)return true;
            try{
                Bundle data=msg.getData();
                if(!current.accept(msg.sendingUid,msg.what,msg.arg1,msg.arg2,data.getInt("pid"),
                    LocalIdentity.session(context),SystemClock.elapsedRealtime(),data.getString("backend"),
                    data.getString("status"),data.getBoolean("physical_attested",true),
                    data.getBoolean("route_approved",true),data.getInt("monitor_samples"),
                    data.getLongArray("metrics"),data.getByteArray("output"))){
                    finish("INVALID_OR_REVOKED",null);
                }else{
                    // Copy only bounded recognized fields, not arbitrary worker extras.
                    Bundle receipt=new Bundle();
                    receipt.putString("backend",data.getString("backend"));
                    receipt.putString("status",data.getString("status"));
                    receipt.putInt("pid",data.getInt("pid"));
                    receipt.putInt("case",testCase);
                    receipt.putInt("monitor_samples",data.getInt("monitor_samples"));
                    long[] m=data.getLongArray("metrics");byte[] out=data.getByteArray("output");
                    if(m!=null)receipt.putLongArray("metrics",m.clone());
                    if(out!=null)receipt.putByteArray("output",out.clone());
                    long[] telemetry=data.getLongArray("device_telemetry_v1");
                    if(MotorTelemetry.valid(telemetry))receipt.putLongArray("device_telemetry_v1",telemetry.clone());
                    receipt.putBoolean("physical_attested",false);
                    receipt.putBoolean("route_approved",false);
                    finish("CORRELATED_LAB_RECEIPT",receipt);
                }
            }catch(RuntimeException bad){finish("INVALID_RECEIPT",null);}
            return true;
        }));
        connection=new ServiceConnection(){
            public void onServiceConnected(ComponentName n,IBinder binder){
                if(connection!=this||gate!=current)return;
                if(LocalIdentity.session(context)!=session){finish("SESSION_REVOKED",null);return;}
                try{
                    Message request=Message.obtain(null,1,testCase,nonce);
                    request.replyTo=receiver;
                    new Messenger(binder).send(request);
                }catch(RemoteException e){finish("TRANSPORT_FAILED",null);}
            }
            public void onServiceDisconnected(ComponentName n){if(connection==this)finish("PROCESS_EXIT",null);}
            public void onBindingDied(ComponentName n){if(connection==this)finish("BINDING_DIED",null);}
            public void onNullBinding(ComponentName n){if(connection==this)finish("NULL_BINDING",null);}
        };
        try{
            if(!context.bindService(new Intent(context,vulkan?IsolatedVulkanService.class:IsolatedInferenceService.class),
                connection,Context.BIND_AUTO_CREATE)){connection=null;finish("BIND_REFUSED",null);return false;}
        }catch(RuntimeException error){connection=null;finish("BIND_FAILED",null);return false;}
        main.post(guard);return true;
    }
    void cancel(){mainOnly();if(active==this)finish("CANCELLED",null);}
    private void finish(String status,Bundle receipt){
        main.removeCallbacks(guard);
        ServiceConnection old=connection;connection=null;gate=null;
        if(old!=null)try{context.unbindService(old);}catch(RuntimeException ignored){}
        Result cb=callback;callback=null;if(active==this)active=null;
        if(cb!=null)cb.accept(status,receipt);
    }
}

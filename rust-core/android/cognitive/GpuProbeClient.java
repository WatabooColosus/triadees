package co.wataboo.triade.cognitivelab;

import android.content.*;
import android.os.*;

/** Main-thread binding; no blocking call to the driver in the organism. */
final class GpuProbeClient {
    interface Result {void accept(String text);}
    private final Context context;
    private final Handler main=new Handler(Looper.getMainLooper());
    private ServiceConnection connection;
    private static volatile boolean busy;
    private boolean opencl;
    private long generation;
    private String prefix(){return opencl?"OPENCL_":"VULKAN_COMPUTE_";}
    private Result callback;
    static boolean busy(){return busy;}
    GpuProbeClient(Context context){this.context=context;}
    private final Runnable timeout=()->finish(prefix()+"NOT_VERIFIED reason=timeout");
    boolean start(boolean useOpencl,Result result){
        if(busy||connection!=null)return false;
        busy=true;callback=result;opencl=useOpencl;
        final long requestId=++generation;
        final Messenger receiver=new Messenger(new Handler(Looper.getMainLooper(),msg->{
            if(requestId!=generation||msg.what!=2||connection==null||msg.sendingUid!=android.os.Process.myUid())return true;
            Bundle data=msg.getData();String text=data.getString("result","");
            int pid=data.getInt("pid",0);
            if(pid<=0||pid==android.os.Process.myPid()||text.length()>1024||!text.startsWith(prefix()))
                finish(prefix()+"NOT_VERIFIED reason=invalid_receipt");
            else finish(text+" probe_pid="+pid+" organism_pid="+android.os.Process.myPid()+" inference=unverified");
            return true;
        }));
        connection=new ServiceConnection(){
            @Override public void onServiceConnected(ComponentName name,IBinder binder){
                if(connection!=this)return;
                try{Message request=Message.obtain(null,useOpencl?3:1);request.replyTo=receiver;new Messenger(binder).send(request);}
                catch(RemoteException error){finish(prefix()+"NOT_VERIFIED reason=transport");}
            }
            @Override public void onServiceDisconnected(ComponentName name){if(connection==this)finish(prefix()+"NOT_VERIFIED reason=process_exit");}
            @Override public void onBindingDied(ComponentName name){if(connection==this)finish(prefix()+"NOT_VERIFIED reason=binding_died");}
            @Override public void onNullBinding(ComponentName name){if(connection==this)finish(prefix()+"NOT_VERIFIED reason=null_binding");}
        };
        try{
            if(!context.bindService(new Intent(context,GpuProbeService.class),connection,Context.BIND_AUTO_CREATE)){
                connection=null;finish(prefix()+"NOT_RUN reason=bind_refused");return false;
            }
        }catch(RuntimeException error){connection=null;finish(prefix()+"NOT_RUN reason=bind_error");return false;}
        main.postDelayed(timeout,16000);return true;
    }
    void cancel(){if(connection!=null)finish(prefix()+"NOT_RUN reason=cancelled");}
    private void finish(String text){
        main.removeCallbacks(timeout);
        ServiceConnection old=connection;connection=null;generation++;
        if(old!=null)try{context.unbindService(old);}catch(RuntimeException ignored){}
        Result cb=callback;callback=null;busy=false;
        if(cb!=null)cb.accept(text);
    }
}

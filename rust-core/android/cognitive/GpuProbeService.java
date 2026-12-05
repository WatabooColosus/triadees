package co.wataboo.triade.cognitivelab;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import co.wataboo.triade.rustcore.AcceleratorProbe;

/** One bounded diagnostic in a private, separate process. No model or database. */
public final class GpuProbeService extends Service {
    private boolean started;
    private static native String openclProbe();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Runnable kill=()->android.os.Process.killProcess(android.os.Process.myPid());
    static boolean resourceGate(BloodResources.Sample s){
        return !s.low&&s.memory>=1024&&s.thermal>=0&&s.thermal<=1&&s.battery>=0&&s.battery<=100
            &&(s.plugged==1||(s.plugged==0&&s.battery>=30))
            &&SystemClock.elapsedRealtime()-s.time<=5000;
    }
    private final Messenger messenger=new Messenger(new Handler(Looper.getMainLooper(),msg->{
        if(msg.sendingUid!=android.os.Process.myUid()||(msg.what!=1&&msg.what!=3)||msg.replyTo==null||started)return true;
        started=true;
        final boolean opencl=msg.what==3;
        Messenger reply=msg.replyTo;
        main.postDelayed(kill,12000);
        new Thread(()->{
            String output;
            try{
                BloodResources.Sample sample=new BloodResources.Sample(this);
                if(opencl){
                    if(!resourceGate(sample))output="OPENCL_NOT_VERIFIED reason=resource_gate";
                    else{System.loadLibrary("triade_opencl_probe");output=openclProbe();}
                }else output=AcceleratorProbe.observe(this,true,resourceGate(sample)?0:1);
            }catch(Throwable error){output=(opencl?"OPENCL_":"VULKAN_COMPUTE_")+"NOT_VERIFIED reason="+error.getClass().getSimpleName();}
            final String result=output;
            main.post(()->{
                main.removeCallbacks(kill);
                Message response=Message.obtain(null,2);
                Bundle data=new Bundle();data.putString("result",result);data.putInt("pid",android.os.Process.myPid());
                response.setData(data);
                try{reply.send(response);}catch(RemoteException ignored){}
                // Retire even after a failed native fence: no leaked driver
                // resources remain in the organism, and no retry is automatic.
                main.postDelayed(kill,1000);
            });
        },"gpu-one-shot").start();
        return true;
    }));
    @Override public IBinder onBind(Intent intent){return messenger.getBinder();}
    @Override public void onDestroy(){main.removeCallbacksAndMessages(null);super.onDestroy();android.os.Process.killProcess(android.os.Process.myPid());}
}

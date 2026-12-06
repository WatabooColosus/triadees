package co.wataboo.triade.h1385;
import android.app.*;
import android.content.*;
import android.os.*;
public final class Probe extends Instrumentation {
 private String phase;
 @Override public void onCreate(Bundle a){phase=a.getString("phase");super.onCreate(a);start();}
 private static void eq(long a,long b){if(a!=b)throw new AssertionError("expected="+b+" actual="+a);}
 private void await(java.util.function.BooleanSupplier predicate,String what){
  long end=SystemClock.elapsedRealtime()+25000;
  while(!predicate.getAsBoolean()&&SystemClock.elapsedRealtime()<end)SystemClock.sleep(100);
  if(!predicate.getAsBoolean())throw new AssertionError(what+" state="+ResidentService.state);
 }
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context c=getTargetContext();Bridge inspect=new Bridge(c);
   long old=inspect.pulse(3), interruptions=inspect.pulse(4);
   if("clean".equals(phase)){eq(old,0);eq(interruptions,0);eq(inspect.call(1,false,"",""),-1);eq(inspect.call(1,true,"",""),0);}
   else if(!"interrupt".equals(phase)&&!"recover".equals(phase))throw new AssertionError("phase");
   LabActivity a=(LabActivity)startActivitySync(new Intent(c,LabActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
   runOnMainSync(()->a.startForegroundService(new Intent(a,ResidentService.class).setAction("START_LAB")));
   await(()->"running".equals(ResidentService.state)&&ResidentService.cycles>=old+2,"resident pulse");
   Bridge resident=ResidentService.bridge;
   eq(resident.call(10,true,"",""),0);
   eq(resident.call(2,true,"service:"+phase,"¿Perro es un tipo de animal?"),11);
   eq(resident.call(10,true,"",""),1);
   eq(resident.pulse(5),3);
   runOnMainSync(a::finish);
   long before=ResidentService.cycles;
   await(()->ResidentService.cycles>=before+2,"pulse without activity");
   if("interrupt".equals(phase)){
    Bundle marker=new Bundle();marker.putString("stream","\nRESIDENT_INTERRUPTION_ARMED pid="+android.os.Process.myPid()+" cycle="+ResidentService.cycles+"\n");sendStatus(1,marker);
    SystemClock.sleep(500);android.os.Process.killProcess(android.os.Process.myPid());throw new AssertionError("kill returned");
   }
   eq(resident.pulse(4),"recover".equals(phase)?interruptions+1:interruptions);
   c.stopService(new Intent(c,ResidentService.class));
   await(()->"stopped".equals(ResidentService.state)&&ResidentService.bridge==null,"clean stop");
   eq(inspect.pulse(5),1);eq(inspect.call(10,true,"",""),-1);
   out.putString("stream","\nRESIDENT_SERVICE_PASS phase="+phase+" pid="+android.os.Process.myPid()+" background_pulse=true writer_released=true production=false\n");finish(Activity.RESULT_OK,out);
  }catch(Throwable e){out.putString("stream","RESIDENT_SERVICE_FAIL "+e+"\n");finish(Activity.RESULT_CANCELED,out);}
 }
}

package co.wataboo.triade.h1386;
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
 private static void valid(int code){if(code!=43&&code!=44&&code!=41)throw new AssertionError("native interpretation code="+code);}
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context c=getTargetContext();Bridge inspect=new Bridge(c);
   eq(Bridge.residentControl(0),0);eq(Bridge.residentControl(2),0);
   if("missing".equals(phase)){
    eq(inspect.blood("missing","¿Perro es un animal?",false,false),-1);
    eq(inspect.blood("missing","¿Perro es un animal?",true,false),-5);
    eq(Bridge.residentControl(2),0);
    out.putString("stream","\nBLOOD_MISSING_PASS loads=0 production=false\n");finish(Activity.RESULT_OK,out);return;
   }
   if(!"infer".equals(phase))throw new AssertionError("phase");
   eq(inspect.call(1,true,"",""),0);
   LabActivity a=(LabActivity)startActivitySync(new Intent(c,LabActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
   runOnMainSync(()->a.startForegroundService(new Intent(a,ResidentService.class).setAction("START_LAB")));
   await(()->"running".equals(ResidentService.state)&&ResidentService.cycles>=2,"resident pulse");
   Bridge resident=ResidentService.bridge;
   BloodResources.Sample reading=new BloodResources.Sample(c);
   android.util.Log.i("TriadeBlood",reading.describe());
   if(reading.memory<2560||reading.thermal<0||reading.thermal>2||reading.low)throw new AssertionError("resource admission "+reading.describe());
   eq(resident.blood("ui-blood:known","¿Perro es un tipo de animal?",true,false),30);
   eq(Bridge.residentControl(2),0);
   long start=SystemClock.elapsedRealtime();
   int first=resident.blood("ui-blood:one","¿Perro es un animal?",true,false);valid(first);
   long firstMs=SystemClock.elapsedRealtime()-start;
   eq(Bridge.residentControl(0),1);eq(Bridge.residentControl(2),1);
   start=SystemClock.elapsedRealtime();
   int second=resident.blood("ui-blood:two","¿Perro es un animal?",true,false);valid(second);
   long secondMs=SystemClock.elapsedRealtime()-start;
   eq(Bridge.residentControl(2),1);eq(Bridge.residentControl(3),1);
   eq(resident.blood("ui-blood:blocked","¿Perro es un animal?",true,true),31);
   eq(Bridge.residentControl(0),0);eq(Bridge.residentControl(2),1);
   runOnMainSync(a::finish);
   c.stopService(new Intent(c,ResidentService.class));
   await(()->"stopped".equals(ResidentService.state)&&ResidentService.bridge==null,"stop");
   out.putString("stream","\nBLOOD_RESIDENT_PASS loads=1 reuses=1 symbolic_loads=0 missing_telemetry_unload=true first="+first+" second="+second+" first_ms="+firstMs+" second_ms="+secondMs+" production=false\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){out.putString("stream","\nBLOOD_RESIDENT_FAIL "+e+"\n");finish(Activity.RESULT_CANCELED,out);}
 }
}

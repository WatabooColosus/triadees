package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import org.json.JSONObject;

public final class PV22ExactRouteInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args){super.onCreate(args);start();}
 private static void verifyProfileAuthority() throws Exception {
  java.util.concurrent.ExecutorService worker=java.util.concurrent.Executors.newSingleThreadExecutor();
  try{
   Monitor.profileLock.lock();
   try{
    if(Monitor.tryResidentProfileTurn())throw new AssertionError("reentrant resident admission");
    boolean admitted=worker.submit(()->{
     if(!Monitor.tryResidentProfileTurn())return false;
     try{return true;}finally{Monitor.profileLock.unlock();}
    }).get(2,java.util.concurrent.TimeUnit.SECONDS);
    if(admitted)throw new AssertionError("resident overlapped interactive profile");
   }finally{Monitor.profileLock.unlock();}
   boolean admitted=worker.submit(()->{
    if(!Monitor.tryResidentProfileTurn())return false;
    try{return Monitor.profileLock.isHeldByCurrentThread();}
    finally{Monitor.profileLock.unlock();}
   }).get(2,java.util.concurrent.TimeUnit.SECONDS);
   if(!admitted)throw new AssertionError("resident admission did not recover");
   if(Monitor.profileLock.isLocked())throw new AssertionError("profile lock leaked");
  }finally{worker.shutdownNow();}
 }
 private static void verifyResourceTrend() throws Exception {
  Monitor.ResourceTrend trend=new Monitor.ResourceTrend();
  if(!"UNAVAILABLE".equals(trend.sample(1,1000,100,102400,2048).getString("status")))
   throw new AssertionError("baseline must not fabricate a delta");
  JSONObject measured=trend.sample(1,31000,15100,92160,2070);
  if(!"OBSERVED".equals(measured.getString("status"))||
     measured.getLong("cpuTimeDeltaMs")!=15000||
     measured.getDouble("cpuCoreEquivalent")!=0.5||
     measured.getDouble("processPssDeltaMiB")!=-10.0||
     measured.getLong("availableRamDeltaMiB")!=22||
     measured.getBoolean("modelMemoryAttributed")||
     measured.getBoolean("gpuInferenceMeasured")||
     measured.getBoolean("energyMeasured")||measured.getBoolean("authorizesExecution"))
   throw new AssertionError("resource trend contract");
  if(!"UNAVAILABLE".equals(trend.sample(2,61000,15200,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,61000,15200,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,91000,100,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,250000,200,92160,2070).getString("status")))
   throw new AssertionError("discontinuous measurement");
 }
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context context=getTargetContext().getApplicationContext();
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   String root=new File(context.getCacheDir(),"pv22-exact-lab").getAbsolutePath();
   String[] expressions={"sum(range(6))","len('casa')","4**2","17//3"};
   String[] answers={"15","4","16","5"};
   com.chaquo.python.PyObject module=Python.getInstance().getModule("pv22_device_lab");
   for(int i=0;i<expressions.length;i++){
    JSONObject result=new JSONObject(module.callAttr("probe",root,"Calcula exactamente: "+expressions[i]).toString());
    JSONObject receipt=result.getJSONObject("experimental_receipt");
    if(!"experimental_symbolic".equals(result.getString("status"))||
       !"approved".equals(result.getString("safety"))||!answers[i].equals(result.getString("response"))||
       result.getBoolean("native_generation")||result.getBoolean("memory_persisted")||
       result.getBoolean("production_authorized")||result.getBoolean("tools_executed")||
       receipt.getInt("model_calls")!=0||receipt.getBoolean("arbitrary_code_executed"))
      throw new AssertionError("route contract");
   }
   JSONObject rejected=new JSONObject(module.callAttr("probe",root,"Calcula exactamente: 1+2").toString());
   if(!"deferred".equals(rejected.getString("status"))||rejected.has("response"))
     throw new AssertionError("unsupported route");
   verifyProfileAuthority();
   verifyResourceTrend();
   out.putString("stream","PV22_EXACT_ROUTE_PASS cases=4 no_model=true production=false\nPV23_PROFILE_AUTHORITY_PASS contention=true recovery=true production=false\nPV23_RESOURCE_TREND_PASS fixture=true attribution=false production=false\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable error){
   out.putString("stream","PV22_EXACT_ROUTE_BLOCKED "+error.toString()+"\n");
   finish(Activity.RESULT_CANCELED,out);
  }
 }
}

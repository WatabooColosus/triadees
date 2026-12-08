package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import co.wataboo.triade.standalone.ProviderTransport;
import java.io.File;
import org.json.JSONObject;

public final class PV21NativeProbeInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args){super.onCreate(args);start();}
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context context=getTargetContext().getApplicationContext();
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   File root=new File(context.getCacheDir(),"pv21-native-lab");
   if(root.exists())throw new AssertionError("unexpected prior laboratory state");
   ProviderTransport transport=new ProviderTransport(context);
   String original=Python.getInstance().getModule("pv21_native_lab")
     .callAttr("probe",root.getAbsolutePath(),transport).toString();
   JSONObject result=new JSONObject(original);
   JSONObject report=result.getJSONObject("report"),counts=report.getJSONObject("counts");
   int total=counts.getInt("pass")+counts.getInt("fail")+counts.getInt("unavailable");
   if(total!=9||result.getInt("transport_calls")!=9||transport.getCalls()!=9||
      report.getJSONArray("cases").length()!=9||result.getBoolean("personal_memory_used")||
      result.getBoolean("production_learning")||report.getBoolean("general_knowledge_certified")||
      report.getBoolean("promotion_authorized")||report.getBoolean("learning_certified"))
       throw new AssertionError("laboratory scope violation");
   if(counts.getInt("pass")+counts.getInt("fail")==0)
       throw new AssertionError("no accepted native generation measured");
   out.putString("stream","PV21_NATIVE_REPORT "+original+"\nPV21_NATIVE_MEASUREMENT_COMPLETE cases=9\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable error){
   out.putString("stream","PV21_NATIVE_MEASUREMENT_BLOCKED "+error.toString()+"\n");
   finish(Activity.RESULT_CANCELED,out);
  }
 }
}

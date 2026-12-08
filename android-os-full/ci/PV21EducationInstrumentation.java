package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import co.wataboo.triade.standalone.ProviderTransport;
import org.json.JSONObject;

public final class PV21EducationInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args){super.onCreate(args);start();}
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context context=getTargetContext().getApplicationContext();
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   ProviderTransport transport=new ProviderTransport(context);
   String raw=Python.getInstance().getModule("pv21_education_ab").callAttr("probe",transport).toString();
   JSONObject report=new JSONObject(raw);
   if(report.getJSONArray("rows").length()!=12||report.getInt("transport_calls")!=12||
      transport.getCalls()!=12||report.getBoolean("weights_changed")||
      report.getBoolean("learning_certified")||report.getBoolean("promotion_authorized")||
      report.getBoolean("production_learning"))throw new AssertionError("scope violation");
   int available=0;
   for(int i=0;i<12;i++)if(!"unavailable".equals(report.getJSONArray("rows").getJSONObject(i).getString("status")))available++;
   if(available==0)throw new AssertionError("no measurements available");
   out.putString("stream","PV21_EDUCATION_REPORT "+raw+"\nPV21_EDUCATION_MEASUREMENT_COMPLETE cases=4 conditions=3\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable error){
   out.putString("stream","PV21_EDUCATION_BLOCKED "+error.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,out);
  }
 }
}

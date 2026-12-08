package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import co.wataboo.triade.standalone.ProviderTransport;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import org.json.JSONObject;

/** CI test APK only; no live profile or supervisor is started. */
public final class Pv21NativeInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args){super.onCreate(args);start();}
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   Context context=getTargetContext().getApplicationContext();
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   ProviderTransport transport=new ProviderTransport(context);
   File root=new File(context.getCacheDir(),"pv21-native-isolated");
   String raw=Python.getInstance().getModule("pv21_native_lab")
     .callAttr("run",root.getAbsolutePath(),transport).toString();
   JSONObject report=new JSONObject(raw);
   if(report.getInt("transport_calls")!=transport.getCalls()
      ||transport.getCalls()<1||report.getDouble("coverage")<=0
      ||report.getBoolean("promotion_authorized")
      ||report.getBoolean("general_knowledge_certified"))
     throw new AssertionError("No usable native measurement");
   Files.write(new File(context.getCacheDir(),"pv21-native-report.json").toPath(),
       raw.getBytes(StandardCharsets.UTF_8));
   out.putString("stream","PV21_NATIVE_LAB_COMPLETE cases=9 calls="+transport.getCalls()+"\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){
   out.putString("stream","PV21_NATIVE_LAB_FAILED "+e.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,out);
  }
 }
}

package co.wataboo.triade.standalone;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.util.Log;
import com.chaquo.python.Python;
import com.chaquo.python.PyException;
import com.chaquo.python.PyObject;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.util.UUID;
import org.json.JSONObject;
import org.json.JSONArray;

/** CI-only instrumentation. No production identity, data, or authentication bypass. */
public final class NomicInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args) {
  super.onCreate(args);
  start();
 }
 @Override public void onStart() {
  Bundle result=new Bundle();
  try {
   Context context=getTargetContext();
   if(!"co.wataboo.triade".equals(context.getPackageName()))
    throw new IllegalStateException("Wrong target package");
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   PyObject profiles=Python.getInstance().getModule("local_profiles");
   String root=new File(context.getCacheDir(),"ci-nomic-"+UUID.randomUUID()).getAbsolutePath();
   ProviderTransport transport=new ProviderTransport(context);
   String command=new JSONObject().put("command","lab.nomic").toString();
   boolean blocked=false;
   try { profiles.callAttr("dispatch",root,"","localDiagnostic",command,transport); }
   catch(PyException e) { blocked=e.toString().contains("PermissionError"); }
   if(!blocked)throw new IllegalStateException("Unauthenticated diagnostic was not denied");
   JSONObject fixture=new JSONObject().put("username","nomictest").put("password",UUID.randomUUID().toString());
   JSONObject login=new JSONObject(profiles.callAttr("dispatch",root,"","localRegister",fixture.toString(),transport).toString());
   String token=login.getString("token");
   JSONObject probe=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",command,transport).toString());
   Log.i("TriadeNomicCI",probe.toString());
   JSONArray cases=probe.getJSONArray("cases");
   if(!"PASS".equals(probe.getString("status"))||cases.length()!=14||
      probe.getInt("dimension")!=768||
      !probe.getString("model_sha256").equals("b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22"))
    throw new IllegalStateException("Unexpected semantic evidence");
   for(int i=0;i<cases.length();i++)if(!cases.getJSONObject(i).getBoolean("pass"))
    throw new IllegalStateException("Incorrect retrieval");
   JSONObject health=new JSONObject(profiles.callAttr("dispatch",root,token,"localStatus","{}",transport).toString());
   if(!health.getBoolean("nomic_diagnostic_available")||health.getBoolean("semantic_recall")||
      !"PASS".equals(health.getJSONObject("nomic_diagnostic").getString("status")))
    throw new IllegalStateException("Health ledger did not preserve diagnostic distinction");
   profiles.callAttr("dispatch",root,token,"localLogout","{}",transport);
   result.putString("stream","\nNOMIC_ANDROID_CPU_AUTHENTICATED_PASS cases=14 dimension=768\n");
   finish(Activity.RESULT_OK,result);
  } catch(Exception|LinkageError e) {
   Log.e("TriadeNomicCI","Nomic instrumentation blocked",e);
   result.putString("stream","\nNOMIC_ANDROID_CPU_BLOCKED "+e.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,result);
  }
 }
}

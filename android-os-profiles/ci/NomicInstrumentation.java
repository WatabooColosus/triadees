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
   String cid=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}",transport).toString()).getString("id");
   PyObject con=profiles.callAttr("_connect",root);
   try {
    String sql="INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')";
    con.callAttr("execute",sql,new String[]{"battery",cid,"La batería del dispositivo se descarga al usar la pantalla."});
    con.callAttr("execute",sql,new String[]{"plants",cid,"Las plantas necesitan agua y luz solar para crecer."});
    con.callAttr("commit");
   } finally { con.callAttr("close"); }
   String index=new JSONObject().put("command","memory.index").put("id",cid).toString();
   String search=new JSONObject().put("command","memory.search").put("text","¿Por qué se agota la carga de mi tableta?").toString();
   JSONObject indexed=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",index,transport).toString());
   if(indexed.getInt("added")!=2||indexed.getInt("total")!=2)throw new IllegalStateException("Native indexing failed");
   JSONObject repeat=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",index,transport).toString());
   if(repeat.getInt("added")!=0)throw new IllegalStateException("Duplicate index");
   profiles.callAttr("dispatch",root,token,"localLogout","{}",transport);
   JSONObject other=new JSONObject().put("username","otherfixture").put("password",UUID.randomUUID().toString());
   String otherToken=new JSONObject(profiles.callAttr("dispatch",root,"","localRegister",other.toString(),transport).toString()).getString("token");
   JSONObject isolated=new JSONObject(profiles.callAttr("dispatch",root,otherToken,"localDiagnostic",search,transport).toString());
   if(isolated.getJSONArray("hits").length()!=0)throw new IllegalStateException("Cross-account search leak");
   blocked=false;
   try { profiles.callAttr("dispatch",root,otherToken,"localDiagnostic",index,transport); }
   catch(PyException e) { blocked=e.toString().contains("PermissionError"); }
   if(!blocked)throw new IllegalStateException("Cross-account index allowed");
   profiles.callAttr("dispatch",root,otherToken,"localLogout","{}",transport);
   token=new JSONObject(profiles.callAttr("dispatch",root,"","localLogin",fixture.toString(),transport).toString()).getString("token");
   JSONObject recalled=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",search,transport).toString());
   JSONArray hits=recalled.getJSONArray("hits");
   if(hits.length()!=2||!"battery".equals(hits.getJSONObject(0).getString("turn"))||
      !cid.equals(hits.getJSONObject(0).getString("conversation")))
    throw new IllegalStateException("Native semantic ranking or source failed");
   String destination=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}",transport).toString()).getString("id");
   JSONObject request=new JSONObject().put("id",destination).put("text","La batería del dispositivo se descarga al usar la pantalla.").put("use_memory",true);
   JSONObject generated=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",request.toString(),transport).toString());
   JSONObject evidence=generated.getJSONObject("last");
   JSONObject memory=evidence.getJSONObject("recall");
   if(!"completed".equals(generated.getString("status"))||!"verified".equals(evidence.getString("trace_integrity"))||
      evidence.getInt("generated_tokens")<1||!"included".equals(memory.getString("state"))||
      memory.getJSONArray("sources").length()!=1||!"battery".equals(memory.getJSONArray("sources").getJSONObject(0).getString("turn")))
    throw new IllegalStateException("Native Central recall evidence missing");
   JSONObject removed=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic","{\"command\":\"memory.clear\"}",transport).toString());
   JSONObject history=new JSONObject(profiles.callAttr("dispatch",root,token,"localHistory",new JSONObject().put("id",cid).toString(),transport).toString());
   if(removed.getInt("deleted")!=2||history.getJSONArray("turns").length()!=2)
    throw new IllegalStateException("Index deletion altered conversation");
   profiles.callAttr("dispatch",root,token,"localLogout","{}",transport);
   result.putString("stream","\nNOMIC_ANDROID_CPU_AUTHENTICATED_PASS cases=14 dimension=768\nBODEGA_NATIVE_SEARCH_PASS indexed=2 ranking=verified isolation=verified deletion=verified\nCENTRAL_NATIVE_RECALL_PASS source=verified prompt=verified generation=verified\n");
   JSONObject queue=new JSONObject(Python.getInstance().getModule("scheduler_probe").callAttr("run",context.getCacheDir().getAbsolutePath()).toString());
   if(!"PASS".equals(queue.getString("status"))||!queue.getBoolean("lease_recovered")||
      !queue.getBoolean("stale_worker_rejected")||!queue.getBoolean("missing_artifact_rejected")||
      !queue.getBoolean("persisted_completion")||queue.getBoolean("full_worker_loop"))
    throw new IllegalStateException("Scheduler or queue evidence invalid");
   result.putString("stream",result.getString("stream")+"ORIGINAL_SCHEDULER_QUEUE_PASS "+queue.toString()+"\n");
   SafeViewportInstrumentation.check(this);
   result.putString("stream",result.getString("stream")+"ANDROID_SAFE_VIEWPORT_PASS\n");
   finish(Activity.RESULT_OK,result);
  } catch(Exception|LinkageError e) {
   Log.e("TriadeNomicCI","Nomic instrumentation blocked",e);
   result.putString("stream","\nNOMIC_ANDROID_CPU_BLOCKED "+e.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,result);
  }
 }
}

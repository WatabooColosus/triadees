package co.wataboo.triade;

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
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Locale;
import org.json.JSONObject;
import org.json.JSONArray;

/** CI-only test of native vault and offline identity. Google claims are synthetic. */
public final class AdminContinuityInstrumentation extends Instrumentation {
 private Bundle args;
 private static final String PROJECT="triadeos-b1df1", EMAIL="compile-admin@example.test";
 private static String digest(String s)throws Exception{
  StringBuilder b=new StringBuilder();
  for(byte v:MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)))
   b.append(String.format(Locale.ROOT,"%02x",v&255));
  return b.toString();
 }
 private static JSONObject call(PyObject p,String op,Object... args)throws Exception{
  return new JSONObject(p.callAttr(op,args).toString());
 }
 private static void check(boolean condition,String message){
  if(!condition)throw new IllegalStateException(message);
 }
 @Override public void onCreate(Bundle a){super.onCreate(a);args=a;start();}
 @Override public void onStart(){
  Bundle result=new Bundle();
  try{
   Context c=getTargetContext();
   check("co.wataboo.triade".equals(c.getPackageName()),"wrong target package");
   String phase=args.getString("phase","");
   if(!Python.isStarted())Python.start(new AndroidPlatform(c));
   PyObject identity=Python.getInstance().getModule("google_profiles");
   PyObject profiles=Python.getInstance().getModule("local_profiles");
   String root=new File(c.getFilesDir(),"ci-admin-continuity").getAbsolutePath();
   File evidence=new File(c.getFilesDir(),"ci-admin-expected.json");
   String allowed=digest(EMAIL);
   if("seed".equals(phase)){
    check(AdminSessionVault.load(c)==null,"vault already exists");
    JSONObject auth=call(identity,"enroll_admin_json",root,PROJECT,"ci-firebase","ci-google",EMAIL,"fixture-only-12345",allowed);
    String token=auth.getString("token");
    String cid=call(profiles,"dispatch",root,token,"localNew",new JSONObject().put("title","Prueba continuidad").toString()).getString("id");
    JSONObject saved=call(identity,"remember_admin_json",root,token,PROJECT,allowed);
    AdminSessionVault.save(c,saved);
    check(saved.getString("ticket").equals(AdminSessionVault.load(c).getString("ticket")),"vault roundtrip failed");
    String encrypted=c.getSharedPreferences("secure_admin_continuity",0).getString("ciphertext","");
    check(!encrypted.isEmpty()&&!encrypted.contains(saved.getString("ticket")),"plaintext vault");
    Files.write(evidence.toPath(),new JSONObject().put("cid",cid).put("oldTokenHash",digest(token)).put("pid",android.os.Process.myPid()).toString().getBytes(StandardCharsets.UTF_8));
   }else if("restore".equals(phase)){
    JSONObject expected=new JSONObject(new String(Files.readAllBytes(evidence.toPath()),StandardCharsets.UTF_8));
    check(expected.getInt("pid")!=android.os.Process.myPid(),"process not restarted");
    JSONObject saved=AdminSessionVault.load(c);
    check(saved!=null,"vault missing");
    String ticket=saved.getString("ticket");
    JSONObject auth=call(identity,"resume_admin_json",root,ticket,PROJECT,allowed);
    String token=auth.getString("token");
    check(!digest(token).equals(expected.getString("oldTokenHash")),"session token reused");
    JSONArray chats=call(profiles,"dispatch",root,token,"localList","{}").getJSONArray("conversations");
    check(chats.length()==1&&chats.getJSONObject(0).getString("id").equals(expected.getString("cid")),"conversation not recovered");
    check("Prueba continuidad".equals(chats.getJSONObject(0).getString("title")),"conversation title changed");
    call(identity,"revoke_admin_json",root,token);
    call(profiles,"dispatch",root,token,"localLogout","{}");
    AdminSessionVault.clear(c);
    check(AdminSessionVault.load(c)==null,"vault not cleared");
    boolean denied=false;
    try{call(identity,"resume_admin_json",root,ticket,PROJECT,allowed);}
    catch(PyException e){denied=e.toString().contains("PermissionError");}
    check(denied,"revoked ticket accepted");
   }else{throw new IllegalArgumentException("unknown phase");}
   result.putString("stream","\nADMIN_CONTINUITY_"+phase.toUpperCase(Locale.ROOT)+"_PASS\n");
   finish(Activity.RESULT_OK,result);
  }catch(Exception|LinkageError e){
   Log.e("TriadeAdminCI","continuity blocked",e);
   result.putString("stream","\nADMIN_CONTINUITY_BLOCKED "+e.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,result);
  }
 }
}

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p app/src/main/java/co/wataboo/triade app/src/main/res/{drawable,xml} app/src/main/assets
cat > settings.gradle <<'EOF'
pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }
rootProject.name = 'TriadeAndroid'
include ':app'
EOF
cat > build.gradle <<'EOF'
plugins { id 'com.android.application' version '8.7.3' apply false }
EOF
cat > app/build.gradle <<'EOF'
plugins { id 'com.android.application' }
android {
 namespace 'co.wataboo.triade'
 compileSdk 35
 defaultConfig {
  applicationId 'co.wataboo.triade'
  minSdk 26
  targetSdk 35
  versionCode (100 + ((System.getenv('TRIADE_VERSION_CODE') ?: '1') as int))
  versionName ('0.2.' + (System.getenv('TRIADE_VERSION_CODE') ?: '1'))
 }
 compileOptions { sourceCompatibility JavaVersion.VERSION_17; targetCompatibility JavaVersion.VERSION_17 }
}
EOF
cat > app/src/main/AndroidManifest.xml <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
 <uses-permission android:name="android.permission.INTERNET"/>
 <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>
 <uses-permission android:name="android.permission.WAKE_LOCK"/>
 <uses-permission android:name="com.termux.permission.RUN_COMMAND"/>
 <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES"/>
 <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED"/>
 <uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>
 <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
 <uses-permission android:name="android.permission.FOREGROUND_SERVICE_SPECIAL_USE"/>
 <queries><package android:name="com.termux"/></queries>
 <application android:label="Tríade" android:icon="@drawable/logo" android:theme="@android:style/Theme.Material.NoActionBar" android:allowBackup="false" android:networkSecurityConfig="@xml/network" android:usesCleartextTraffic="false">
  <activity android:name=".MainActivity" android:exported="true" android:configChanges="orientation|screenSize|keyboardHidden">
   <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
  </activity>
  <service android:name=".UpdateJob" android:permission="android.permission.BIND_JOB_SERVICE" android:exported="true"/>
  <provider android:name=".UpdateProvider" android:authorities="co.wataboo.triade.updates" android:exported="false" android:grantUriPermissions="true"/>
  <service android:name=".Monitor" android:exported="false" android:foregroundServiceType="specialUse">
   <property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" android:value="User-started local engine availability monitor with persistent stop notification"/>
  </service>
 </application>
</manifest>
EOF
cat > app/src/main/res/xml/network.xml <<'EOF'
<network-security-config><base-config cleartextTrafficPermitted="false"/><domain-config cleartextTrafficPermitted="true"><domain includeSubdomains="false">127.0.0.1</domain></domain-config></network-security-config>
EOF
cat > app/src/main/res/drawable/logo.xml <<'EOF'
<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
 <path android:fillColor="#0A1728" android:pathData="M0,0H108V108H0Z"/>
 <path android:strokeColor="#36E6DC" android:strokeWidth="3" android:fillColor="#00000000" android:pathData="M54,18L89,79L19,79Z"/>
 <path android:strokeColor="#A78BFA" android:strokeWidth="3" android:fillColor="#00000000" android:pathData="M54,31L54,62L31,75M54,62L77,75"/>
 <path android:fillColor="#36E6DC" android:pathData="M54,10A8,8 0,1 1,54,26A8,8 0,1 1,54,10M19,71A8,8 0,1 1,19,87A8,8 0,1 1,19,71M89,71A8,8 0,1 1,89,87A8,8 0,1 1,89,71"/>
 <path android:fillColor="#A78BFA" android:pathData="M54,53A9,9 0,1 1,54,71A9,9 0,1 1,54,53"/>
</vector>
EOF
cat > app/src/main/java/co/wataboo/triade/LocalApi.java <<'EOF'
package co.wataboo.triade;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

final class LocalApi {
 static JSONObject request(int port,String path,String method,JSONObject body,String token,int timeout) throws Exception {
  if(port!=8010 && port!=11434) throw new SecurityException();
  HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:"+port+path).openConnection(Proxy.NO_PROXY);
  try {
   c.setInstanceFollowRedirects(false); c.setConnectTimeout(3000); c.setReadTimeout(timeout); c.setRequestMethod(method);
   c.setRequestProperty("Accept","application/json");
   if(token!=null&&!token.isEmpty()) c.setRequestProperty("Authorization","Bearer "+token);
   if(body!=null){ c.setDoOutput(true); c.setRequestProperty("Content-Type","application/json"); try(OutputStream out=c.getOutputStream()){out.write(body.toString().getBytes(StandardCharsets.UTF_8));} }
   int status=c.getResponseCode(); InputStream in=status>=400?c.getErrorStream():c.getInputStream();
   ByteArrayOutputStream bytes=new ByteArrayOutputStream();
   if(in!=null)try(InputStream stream=in){byte[] buf=new byte[4096];int n;while((n=stream.read(buf))!=-1){if(bytes.size()+n>1048576)throw new IOException("Respuesta demasiado grande");bytes.write(buf,0,n);}}
   JSONObject result=new JSONObject();result.put("http",status);
   try{result.put("body",new JSONObject(bytes.toString("UTF-8")));}catch(JSONException ex){result.put("body",new JSONObject());}
   return result;
  }finally{c.disconnect();}
 }
 static int health(int port,String path){try{return request(port,path,"GET",null,null,3000).getInt("http");}catch(Exception e){return 0;}}
}
EOF
cat > app/src/main/java/co/wataboo/triade/Monitor.java <<'EOF'
package co.wataboo.triade;
import android.app.*;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import org.json.*;

public class Monitor extends Service {
 static volatile boolean running=false;
 static volatile String snapshot="{}";
 private ScheduledExecutorService executor;
 private android.os.PowerManager.WakeLock wake;
 static volatile long awakeUntil=0;
 static synchronized JSONArray recent(Context c){try{return new JSONArray(c.getSharedPreferences("monitor",0).getString("history","[]"));}catch(Exception e){return new JSONArray();}}
 static synchronized void record(Context c,JSONObject item){try{JSONArray old=recent(c),next=new JSONArray();for(int i=Math.max(0,old.length()-47);i<old.length();i++)next.put(old.getJSONObject(i));next.put(item);c.getSharedPreferences("monitor",0).edit().putString("history",next.toString()).apply();}catch(Exception ignored){}}
 @Override public void onCreate(){
  super.onCreate();
  NotificationManager manager=getSystemService(NotificationManager.class);
  manager.createNotificationChannel(new NotificationChannel("triade_monitor","Supervisor Tríade",NotificationManager.IMPORTANCE_LOW));
  Intent stop=new Intent(this,Monitor.class).setAction("STOP");
  PendingIntent stopAction=PendingIntent.getService(this,1,stop,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  PendingIntent open=PendingIntent.getActivity(this,2,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  startForeground(11,new Notification.Builder(this,"triade_monitor").setSmallIcon(R.drawable.logo).setContentTitle("Tríade • Supervisor").setContentText("Observación local, sin reinicios automáticos").setOngoing(true).setContentIntent(open).addAction(new Notification.Action.Builder(null,"Detener",stopAction).build()).build());
  running=true;
  executor=Executors.newSingleThreadScheduledExecutor();
  executor.scheduleWithFixedDelay(()->{try{
    JSONObject j=new JSONObject();j.put("timestamp",System.currentTimeMillis());
    int api=LocalApi.health(8010,"/health/live");if(api!=200)api=LocalApi.health(8010,"/api/health/live");
    j.put("api",api);j.put("ollama",LocalApi.health(11434,"/api/version"));
    ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();getSystemService(ActivityManager.class).getMemoryInfo(m);
    j.put("ramMiB",m.availMem/1048576);j.put("lowMemory",m.lowMemory);
    PowerManager p=getSystemService(PowerManager.class);j.put("powerSave",p.isPowerSaveMode());if(Build.VERSION.SDK_INT>=29)j.put("thermal",p.getCurrentThermalStatus());
    snapshot=j.toString();record(this,j);
    NotificationManager n=getSystemService(NotificationManager.class);
    if(Build.VERSION.SDK_INT<33||checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)==android.content.pm.PackageManager.PERMISSION_GRANTED)
     n.notify(11,new Notification.Builder(this,"triade_monitor").setSmallIcon(R.drawable.logo).setContentTitle("Tríade • Supervisor").setContentText("API "+api+" · Ollama "+j.optInt("ollama")+" · RAM "+j.optLong("ramMiB")+" MiB").setOngoing(true).setContentIntent(open).addAction(new Notification.Action.Builder(null,"Detener",stopAction).build()).build());
  }catch(Exception ignored){}},0,30,TimeUnit.SECONDS);
 }
 @Override public int onStartCommand(Intent intent,int flags,int startId){if(intent!=null&&"STOP".equals(intent.getAction()))stopSelf();
  else if(intent!=null&&"WAKE".equals(intent.getAction())){try{if(wake==null){wake=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"Triade:monitor");wake.setReferenceCounted(false);}if(!wake.isHeld()){wake.acquire(15*60*1000L);awakeUntil=SystemClock.elapsedRealtime()+15*60*1000L;}}catch(RuntimeException ignored){awakeUntil=0;}}
  return intent==null||!"STOP".equals(intent.getAction())?START_STICKY:START_NOT_STICKY;}
 @Override public void onDestroy(){running=false;awakeUntil=0;if(wake!=null&&wake.isHeld())wake.release();if(executor!=null)executor.shutdownNow();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
 @Override public IBinder onBind(Intent intent){return null;}
}
EOF
cat > app/src/main/java/co/wataboo/triade/MainActivity.java <<'EOF'
package co.wataboo.triade;
import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.webkit.*;
import android.view.*;
import org.json.*;
import java.util.UUID;
import java.util.concurrent.*;

public class MainActivity extends Activity {
 private WebView web;
 private final ExecutorService io=Executors.newSingleThreadExecutor();
 private volatile String token="",cid="";
 private volatile boolean pending=false;
 private volatile boolean closed=false;
 private volatile String sessionPhase="checking";
 private volatile String sessionNotice="";
 private volatile String requestId="";
 private volatile long sessionEpoch=0;
 private NativeDevice device;
 private void saveSession() throws Exception {
  SessionVault.save(this,new JSONObject().put("token",token).put("cid",cid).put("pending",pending).put("requestId",requestId));
 }
 private void forgetSession(){token="";cid="";pending=false;requestId="";SessionVault.clear(this);sessionEpoch++;sessionPhase="login";}
 private void restoreSession(){
  sessionPhase="checking";
  io.execute(()->{try{
   JSONObject saved=SessionVault.load(this);
   if(saved==null){sessionPhase="login";return;}
   String stored=saved.optString("token");
   if(stored.isEmpty()){forgetSession();return;}
   JSONObject r=LocalApi.request(8010,"/api/auth/api-keys","GET",null,stored,10000);
   int http=r.getInt("http");
   if(http==401){forgetSession();sessionNotice="Sesión expirada o revocada";return;}
   if(http!=200||!r.getJSONObject("body").has("keys")){sessionPhase="offline";sessionNotice="No se pudo validar la sesión: HTTP "+http;return;}
   token=stored;cid=saved.optString("cid");
   if(!cid.matches("[A-Za-z0-9_-]{1,160}"))cid="";
   pending=saved.optBoolean("pending");requestId=saved.optString("requestId");
   sessionNotice="Sesión recuperada y validada";sessionPhase="ready";
  }catch(Exception e){sessionPhase="offline";sessionNotice="Motor no disponible o sesión no recuperable. Puedes revalidar o iniciar sesión.";}});
 }
 private void requireSession(){if(!"ready".equals(sessionPhase)||token.isEmpty())throw new IllegalStateException("Sesión no validada");}
 private void expired(int status){if(status==401){forgetSession();sessionNotice="Sesión expirada o revocada";}}
 @Override protected void onResume(){super.onResume();if(device!=null)device.resume();}
 @Override protected void onPause(){if(device!=null)device.pause();super.onPause();}
 @Override public void onCreate(Bundle state){
  super.onCreate(state);getWindow().setStatusBarColor(Color.rgb(10,23,40));getWindow().setNavigationBarColor(Color.rgb(10,23,40));
  device=new NativeDevice(this);
  web=new WebView(this);web.setBackgroundColor(Color.rgb(10,23,40));setContentView(web);
  WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(false);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
   @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
    String url=r.getUrl().toString();
    if(url.startsWith("file:///android_asset/"))return null;
    return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",java.util.Collections.emptyMap(),new java.io.ByteArrayInputStream(new byte[0]));
   }
  });
  web.addJavascriptInterface(new Bridge(),"Triade");
  web.loadUrl("file:///android_asset/index.html");
  restoreSession();
  try { Updates.schedule(this); Updates.start(this,false); }
  catch(RuntimeException e){android.util.Log.w("TriadeUpdates","Updater startup unavailable",e);Updates.status(this,"Actualizador no disponible; la interfaz sigue operativa");}
  if(Build.VERSION.SDK_INT>=35){web.setOnApplyWindowInsetsListener((v,insets)->{android.graphics.Insets b=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(b.left,b.top,b.right,b.bottom);return insets;});web.requestApplyInsets();}
 }
 private void reply(String id,JSONObject result){runOnUiThread(()->{if(!closed)web.evaluateJavascript("window.nativeReply("+JSONObject.quote(id)+","+result.toString()+")",null);});}
 private JSONObject error(String message){JSONObject j=new JSONObject();try{j.put("error",message);}catch(Exception ignored){}return j;}
 private void settings(Intent intent){runOnUiThread(()->{try{startActivity(intent);}catch(Exception ignored){}});}
 private void termuxAction(String op){
  if(checkSelfPermission("com.termux.permission.RUN_COMMAND")!=PackageManager.PERMISSION_GRANTED){reply("notice",error("Autoriza ejecutar comandos en Termux desde Permisos"));return;}
  if(!"inspect".equals(op)&&!"start".equals(op))return;
  new AlertDialog.Builder(this).setTitle("Tríade · Motor Termux").setMessage("inspect".equals(op)?"Abrir una sesión de diagnóstico local sin modificar archivos.":"Ejecutar exclusivamente el lanzador local que hayas aprobado y configurado en Termux.").setNegativeButton("Cancelar",null).setPositiveButton("Autorizar",(d,w)->{
   try{
    Intent i=new Intent("com.termux.RUN_COMMAND").setClassName("com.termux","com.termux.app.RunCommandService");
    i.putExtra("com.termux.RUN_COMMAND_PATH","/data/data/com.termux/files/usr/bin/bash");
    String command="inspect".equals(op)?"printf '=== TRIADE ANDROID ===\\n'; getprop ro.product.model; free -m; for p in 8010 11434; do curl --max-time 3 -s -o /dev/null -w \"Puerto $p HTTP %{http_code}\\n\" http://127.0.0.1:$p/ || true; done; for d in TRIADE_PAD triadees triade-watchdog triade-hardware triade-optimizer; do test ! -d \"$HOME/$d\" || printf '%s presente\\n' \"$d\"; done; printf 'Diagnostico terminado.\\n'":"p=\"$HOME/.triade/android/start-approved.sh\"; if [ -f \"$p\" ] && [ ! -L \"$p\" ]; then exec bash \"$p\"; else printf 'Lanzador aprobado no configurado.\\n'; exit 1; fi";
    i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS",new String[]{"-c",command});
    i.putExtra("com.termux.RUN_COMMAND_BACKGROUND",false);
    i.putExtra("com.termux.RUN_COMMAND_WORKDIR","/data/data/com.termux/files/home");
    startService(i);
    reply("notice",error("Solicitud enviada a Termux; verifica su terminal y el estado HTTP"));
   }catch(RuntimeException e){reply("notice",error("Termux no aceptó la solicitud. Revisa permisos y allow-external-apps"));}
  }).show();
 }
 private class Bridge {
  @JavascriptInterface public String state(){
   try{
    JSONObject j=new JSONObject();ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();getSystemService(ActivityManager.class).getMemoryInfo(m);
    j.put("ram",m.availMem/1048576);j.put("total",m.totalMem/1048576);j.put("model",Build.MODEL);j.put("android",Build.VERSION.RELEASE);
    Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
    if(battery!=null){int level=battery.getIntExtra("level",-1),scale=battery.getIntExtra("scale",-1);j.put("battery",scale>0?100*level/scale:-1);j.put("temp",battery.getIntExtra("temperature",-10)/10.0);}
    j.put("disk",new StatFs(getFilesDir().getPath()).getAvailableBytes()/1073741824L);
    j.put("notifications",getSystemService(NotificationManager.class).areNotificationsEnabled());
    j.put("batteryExempt",getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName()));
    j.put("native",device.snapshot());j.put("sessionEpoch",sessionEpoch);j.put("sessionPhase",sessionPhase);j.put("sessionNotice",sessionNotice);j.put("update",Updates.state(MainActivity.this));j.put("running",Monitor.running);j.put("checks",new JSONObject(Monitor.snapshot));j.put("monitorHistory",Monitor.recent(MainActivity.this));j.put("logged","ready".equals(sessionPhase)&&!token.isEmpty());j.put("conversation",!cid.isEmpty());j.put("pending",pending);return j.toString();
   }catch(Exception e){return "{}";}
  }
  @JavascriptInterface public void action(String action){
   switch(action){
    case "sessionRestore":if(!"checking".equals(sessionPhase)&&!"ready".equals(sessionPhase))restoreSession();break;
    case "sessionForget":io.execute(()->{forgetSession();sessionNotice="Sesión local eliminada; la revocación remota no se confirmó";});break;
    case "sensorToggle":runOnUiThread(()->device.toggle());break;
    case "keepAwake":runOnUiThread(()->{try{if(Monitor.running){Intent i=new Intent(MainActivity.this,Monitor.class).setAction("WAKE");startService(i);}else reply("notice",error("Activa el supervisor primero"));}catch(RuntimeException e){reply("notice",error("Android no permitió mantener la CPU activa"));}});break;
    case "termuxPermission":runOnUiThread(()->requestPermissions(new String[]{"com.termux.permission.RUN_COMMAND"},34));break;
    case "termuxInspect":runOnUiThread(()->termuxAction("inspect"));break;
    case "termuxLaunch":runOnUiThread(()->termuxAction("start"));break;
    case "installer":settings(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getPackageName())));break;
    case "updateCheck":Updates.start(MainActivity.this,true);break;
    case "updateToggle":Updates.toggle(MainActivity.this);break;
    case "updateInstall":Updates.install(MainActivity.this);break;
    case "start":runOnUiThread(()->{try{startForegroundService(new Intent(MainActivity.this,Monitor.class));}catch(Exception e){reply("notice",error("Android no permitió iniciar el supervisor"));}});break;
    case "stop":runOnUiThread(()->stopService(new Intent(MainActivity.this,Monitor.class)));break;
    case "notifications":runOnUiThread(()->{if(Build.VERSION.SDK_INT>=33)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},12);else startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE,getPackageName()));});break;
    case "battery":settings(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));break;
    case "termuxSettings":settings(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:com.termux")));break;
    case "termux":runOnUiThread(()->{Intent launch=getPackageManager().getLaunchIntentForPackage("com.termux");if(launch!=null)startActivity(launch);else reply("notice",error("Termux no instalado"));});break;
    case "appSettings":settings(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+getPackageName())));break;
   }
  }
  @JavascriptInterface public void call(String id,String op,String raw){
   if(id.length()>80||raw.length()>10000)return;
   io.execute(()->{try{
    JSONObject input=new JSONObject(raw),r;
    switch(op){
     case "login":
      forgetSession();sessionNotice="";
      r=LocalApi.request(8010,"/api/auth/login","POST",new JSONObject().put("username",input.getString("username")).put("password",input.getString("password")),null,15000);
      if(r.getInt("http")==200){token=r.getJSONObject("body").getString("access_token");try{saveSession();sessionPhase="ready";sessionNotice="Sesión guardada de forma cifrada";}catch(Exception e){forgetSession();throw new IllegalStateException("No se pudo proteger la sesión local");}}
      reply(id,new JSONObject().put("http",r.getInt("http")).put("logged",!token.isEmpty()));return;
     case "logout":
      try{r=LocalApi.request(8010,"/api/auth/logout","POST",null,token,10000);reply(id,new JSONObject().put("http",r.getInt("http")));}finally{forgetSession();}return;
     case "new":
      requireSession();
      if(pending)throw new IllegalStateException("Reconcilia el turno pendiente antes de crear otra conversación");
      r=LocalApi.request(8010,"/api/conversations","POST",new JSONObject().put("title","Tríade Android"),token,10000);
      if(r.getInt("http")==201){cid=r.getJSONObject("body").getString("conversation_id");if(!cid.matches("[A-Za-z0-9_-]{1,160}")){cid="";throw new SecurityException();}pending=false;requestId="";saveSession();}
      expired(r.getInt("http"));
      reply(id,new JSONObject().put("http",r.getInt("http")).put("conversation",!cid.isEmpty()));return;
     case "turn":
      requireSession();
      if(cid.isEmpty()||pending)throw new IllegalStateException("Sesión o conversación no disponible; no se reintenta un turno pendiente");
      String text=input.getString("text");if(text.trim().isEmpty()||text.length()>2000)throw new IllegalArgumentException("Mensaje de 1 a 2000 caracteres");
      pending=true;requestId=UUID.randomUUID().toString();saveSession();
      r=LocalApi.request(8010,"/api/conversations/"+cid+"/turns","POST",new JSONObject().put("request_id",requestId).put("text",text),token,240000);
      if(r.getInt("http")==200&&"completed".equals(r.getJSONObject("body").optString("status"))){pending=false;requestId="";saveSession();}
      expired(r.getInt("http"));
      reply(id,r);return;
     case "neurons":requireSession();r=LocalApi.request(8010,"/api/system/neurons?limit=100","GET",null,token,15000);expired(r.getInt("http"));reply(id,r);return;
     case "resources":requireSession();r=LocalApi.request(8010,"/api/system/resources","GET",null,token,15000);expired(r.getInt("http"));reply(id,r);return;
     case "runtime":requireSession();r=LocalApi.request(8010,"/api/runtime/status","GET",null,token,15000);expired(r.getInt("http"));reply(id,r);return;
     case "conversations":requireSession();r=LocalApi.request(8010,"/api/conversations","GET",null,token,15000);expired(r.getInt("http"));reply(id,r);return;
     case "history":requireSession();if(cid.isEmpty())throw new IllegalStateException("No hay conversación activa");r=LocalApi.request(8010,"/api/conversations/"+cid+"/messages","GET",null,token,15000);expired(r.getInt("http"));reply(id,r);return;
     default:throw new SecurityException();
    }
   }catch(Exception e){if("logout".equals(op)){forgetSession();}reply(id,error(e instanceof IllegalStateException||e instanceof IllegalArgumentException?e.getMessage():"Operación no confirmada: "+e.getClass().getSimpleName()));}});
  }
 }
 @Override protected void onDestroy(){closed=true;token="";cid="";io.shutdownNow();web.removeJavascriptInterface("Triade");web.destroy();super.onDestroy();}
}
EOF
cat > package.json <<'EOF'
{"name":"triade-android-ui","version":"0.1.0","private":true,"dependencies":{"react":"18.3.1","react-dom":"18.3.1"},"devDependencies":{"esbuild":"0.24.2"},"scripts":{"build":"esbuild ui.jsx --bundle --minify --outfile=app/src/main/assets/ui.js"}}
EOF
cat > app/src/main/assets/index.html <<'EOF'
<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' file:; style-src 'self' file:; img-src 'self' data:; connect-src 'none'; base-uri 'none'; form-action 'none'"><link rel="stylesheet" href="style.css"><title>Tríade</title></head><body><div id="root"></div><script src="ui.js"></script></body></html>
EOF
cat > app/src/main/assets/style.css <<'EOF'
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#0a1728;color:#eef5ff}*{box-sizing:border-box}body{margin:0}main{max-width:1100px;margin:auto;padding:22px 18px 100px}header{display:flex;align-items:center;gap:18px;margin:12px 0 24px}h1{font-size:32px;letter-spacing:.12em;margin:0;color:#e6fffc}small,p{color:#a3bbd0;line-height:1.55}h2{font-size:20px;margin:0 0 14px}h3{font-size:15px;margin:0 0 8px;color:#afc4d9}.logo{width:75px;height:75px;background:#10273a;border:1px solid #285166;border-radius:22px;padding:9px}nav{display:flex;gap:8px;overflow:auto;margin-bottom:18px}button,input,textarea{font:inherit}button{background:#153249;border:1px solid #31536c;border-radius:12px;color:#eaffff;padding:12px 16px;min-height:44px;cursor:pointer}button.active,button.primary{background:#36e6dc;color:#071b27;border-color:#36e6dc;font-weight:700}button:disabled{opacity:.45}section,.tile{background:#102238;border:1px solid #213b52;border-radius:18px;padding:19px;margin-bottom:14px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px}.tile{margin:0}.value{font-size:25px;font-weight:700;color:#78f4e9}.row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 0}.ok{color:#68e5ae}.warn{color:#f6c879}.muted{color:#a3bbd0}input,textarea{display:block;width:100%;background:#0a1728;border:1px solid #39546c;border-radius:10px;padding:13px;color:#fff;margin:10px 0}textarea{min-height:90px;resize:vertical}.msg{white-space:pre-wrap;overflow-wrap:anywhere;background:#19334b;border-radius:14px;padding:14px;margin:9px 0}.msg.user{background:#213953;border-left:3px solid #36e6dc}.notice{border-left:3px solid #f6c879;padding:12px;background:#282b37;border-radius:8px;margin-bottom:14px}footer{margin-top:20px;color:#7994af;font-size:12px}strong{color:#f1f6ff}@media(min-width:700px){main{padding:30px 32px 100px}.grid{grid-template-columns:repeat(4,1fr)}}
EOF

cat >> app/src/main/assets/style.css <<'EOF'
:root{color-scheme:dark}
body{background:#080f1c!important;color:#e5edf8}
main{max-width:1120px;margin:auto}
header{border-bottom:1px solid #25374c;padding-bottom:14px}
.dashboard{background:#080f1c!important;border:0!important;padding:12px 0!important;box-shadow:none!important}
.dashboard h2{color:#83e9e4!important;font-size:clamp(25px,4vw,40px)!important;margin:8px 0}
.dashboard>p{color:#aac0d7;margin:4px 0 12px}
.observatory{max-width:540px;margin:0 auto 22px;text-align:center}
.observatory svg{display:block;width:min(100%,440px);height:auto;margin:auto}
.map-caption{font-size:12px;color:#aac0d7;margin:0 0 10px}
.node-links{display:flex;flex-wrap:wrap;justify-content:center;gap:6px}
.node-links button{font-size:12px;padding:7px 10px;background:#142236;border:1px solid #293d53}
.modules{gap:12px!important}
.module{background:#142236!important;border:1px solid #20344a!important;min-height:104px!important}
.module svg{stroke:#83e9e4!important}
.module strong{color:#e5edf8;font-weight:600}
.module small{color:#aac0d7}
section,.tile{background:#142236!important;border-color:#293d53!important}
@media(min-width:900px) and (orientation:landscape){.dashboard{display:grid;grid-template-columns:minmax(280px,1fr) minmax(440px,1.4fr);column-gap:24px;align-items:center}.dashboard h2,.dashboard>p{grid-column:1/-1}.observatory{margin:0}.modules{align-self:center}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
.dashboard{background:linear-gradient(145deg,#172e46,#0c1f33);border:1px solid #29445d;padding:24px;border-radius:26px;margin-bottom:20px}.dashboard h2{text-align:center;font-size:34px;letter-spacing:.07em;color:#78ddeb}.dashboard>p{text-align:center}.modules{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.module{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;min-height:114px;background:#203950;border-radius:18px;padding:12px;text-align:center}.module svg{width:32px;height:32px;stroke:#78ddeb;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}.module small{font-size:11px}.module:hover{border-color:#78ddeb}.subhead{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0 20px}.subhead h2{margin:0}.data{white-space:pre-wrap;overflow-wrap:anywhere;max-height:420px;overflow:auto;font-size:12px;color:#c0d4e4}.sensor{border-top:1px solid #284156;padding:10px 0}.sectiontitle{color:#78ddeb}@media(max-width:440px){.modules{grid-template-columns:repeat(2,minmax(0,1fr))}.dashboard{padding:14px}.module{min-height:100px}}
EOF
cat > ui.jsx <<'EOF'
import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
const waiting=new Map();let seq=0;
window.nativeReply=(id,r)=>{if(waiting.has(id)){waiting.get(id)(r);waiting.delete(id)}else window.dispatchEvent(new CustomEvent('native-notice',{detail:r}))};
const read=()=>{try{return JSON.parse(Triade.state())}catch{return {}}};
const call=(op,data={})=>new Promise(resolve=>{const id=String(++seq);waiting.set(id,resolve);Triade.call(id,op,JSON.stringify(data))});
const action=x=>Triade.action(x);
function Logo(){return <svg className="logo" viewBox="0 0 108 108" aria-label="Logo Tríade"><path d="M54 18L89 79H19Z" fill="none" stroke="#36e6dc" strokeWidth="4"/><path d="M54 31V62L31 75M54 62L77 75" stroke="#a78bfa" fill="none" strokeWidth="4"/>{[[54,18],[19,79],[89,79]].map(([x,y])=><circle key={x} cx={x} cy={y} r="8" fill="#36e6dc"/>)}<circle cx="54" cy="62" r="9" fill="#a78bfa"/></svg>}
const modules=[['Conversar','chat','Sesión y diálogo'],['Neuronas','brain','Inventario real'],['Bodega','db','Memoria gobernada'],['Supervisor','pulse','Motor local'],['Modelos','boxes','Inferencia y capacidades'],['Recursos','cpu','Hardware y sensores'],['Terminal','terminal','Herramientas autorizadas'],['Permisos','shield','Compuerta humana'],['Actualizar','update','Canal firmado'],['Percepción','eye','Sensores y entradas'],['Misiones','target','Tareas gobernadas'],['Laboratorio','flask','Investigación y pruebas']];
const nodes=[{x:160,y:28,n:'Central',c:'#83e9e4',page:'Conversar'},{x:63,y:84,n:'Creadora',c:'#a6b0ff',page:'Neuronas'},{x:257,y:84,n:'Formadora',c:'#a6b0ff',page:'Neuronas'},{x:63,y:183,n:'Hipotálamo',c:'#e996c8',page:'Hipotálamo'},{x:257,y:183,n:'Bodega',c:'#79c6ff',page:'Bodega'},{x:160,y:238,n:'Cristal',c:'#b49afb',page:'Cristal'}];
function Observatory({navigate}){return <div className="observatory"><svg viewBox="0 0 320 270" role="img" aria-label="Mapa cognitivo de Central, Creadora, Formadora, Hipotálamo, Bodega y Cristal">{[44,74,105].map(r=><circle key={r} cx="160" cy="133" r={r} fill="none" stroke="#293d53" strokeWidth="1"/>)}{nodes.map(p=><g key={p.n}><path d={'M160 133L'+p.x+' '+p.y} stroke={p.c} strokeWidth="1.3" strokeDasharray="4 4"/><circle cx={p.x} cy={p.y} r="11" stroke={p.c} strokeWidth="2" fill="#142236"/><circle cx={p.x} cy={p.y} r="4" fill={p.c}/><text x={p.x} y={p.y+(p.y<100?-17:24)} textAnchor="middle" fill={p.c} fontSize="11">{p.n}</text></g>)}<circle cx="160" cy="133" r="31" fill="#153b48" stroke="#83e9e4" strokeWidth="2"/><text x="160" y="145" textAnchor="middle" fill="#83e9e4" fontSize="32">Ω</text></svg><p className="map-caption">Mapa cognitivo · No representa actividad en vivo</p><div className="node-links">{nodes.map(p=><button key={p.n} onClick={()=>navigate(p.page)} style={{color:p.c}}>{p.n}</button>)}</div></div>}
function Glyph({type}){const paths={boxes:'M12 2l5 3v6l-5 3-5-3V5z M7 11l5 3v6l-5 3-5-3v-6z M17 11l5 3v6l-5 3-5-3v-6z',terminal:'M3 4h18v16H3z M6 8l4 4-4 4 M13 16h5',eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',target:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20 M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10 M12 11v2',flask:'M9 3h6 M10 3v7L4 20h16l-6-10V3 M7 15h10',chat:'M4 4h16v12H9l-5 4z',pulse:'M3 12h4l3-7 4 14 3-7h4',shield:'M12 3l8 3v6c0 5-4 8-8 10-4-2-8-5-8-10V6z M8 12l3 3 5-6',db:'M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0 M4 6v12a8 3 0 0 0 16 0V6 M4 12a8 3 0 0 0 16 0',brain:'M12 5c-4-5-9 0-7 4-5 4-2 10 3 9 0 5 4 4 4 1V5 M12 5c4-5 9 0 7 4 5 4 2 10-3 9 0 5-4 4-4 1 M7 10l2 2 M17 10l-2 2',cpu:'M6 6h12v12H6z M9 9h6v6H9z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4',update:'M20 11a8 8 0 0 0-14-5L3 9 M3 3v6h6 M4 13a8 8 0 0 0 14 5l3-3 M15 15h6v6'};return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={paths[type]}/></svg>}
function App(){const [s,S]=useState(read),[tab,T]=useState('Inicio'),[note,N]=useState(''),[busy,B]=useState(false),[user,U]=useState(''),[pass,P]=useState(''),[msg,M]=useState(''),[history,H]=useState([]),[data,D]=useState({});
 useEffect(()=>{const timer=setInterval(()=>S(read()),1500);const n=e=>N(e.detail.error||'Aviso');window.addEventListener('native-notice',n);return()=>{clearInterval(timer);window.removeEventListener('native-notice',n)}},[]);
 useEffect(()=>{H([]);D({})},[s.sessionEpoch]);
 const health=x=>x===200?'Disponible':x?'HTTP '+x:'Sin respuesta';
 const run=async(op,data={})=>{B(true);N('');try{const r=await call(op,data);S(read());if(r.error)N(r.error);else if(r.http===404)N('Ruta no instalada en el motor local. No se usa una ruta alternativa.');else if(r.http===409)N('Turno pendiente: no se reejecutará automáticamente.');else if(r.http>=400)N('Operación no autorizada o disponible: HTTP '+r.http);else if(op==='turn'&&r.body?.status==='completed')H(h=>[...h,{role:'Tríade',text:r.body.response}]);else if(op==='new'&&r.conversation)H([]);else if(op==='logout'){H([]);D({})}else if(['neurons','resources','runtime','conversations','history'].includes(op))D(old=>({...old,[op]:r.body}));return r}finally{B(false)}};
 const tiles=[['RAM disponible',s.ram==null?'—':s.ram+' MiB'],['Batería',s.battery==null?'—':s.battery+'%'],['Temp. batería',s.temp==null?'—':s.temp+' °C'],['Disco libre',s.disk==null?'—':s.disk+' GiB']];
 return <main><header><Logo/><div><h1>TRÍADE OS</h1><small>AGENCIA DIGITAL WATABOO · OBSERVATORIO</small><p>{s.model||'Android'} · Android {s.android||'—'}</p></div></header>
 {tab==='Inicio'?<div className="dashboard"><h2>Ω TRÍADE OS</h2><p>Agencia Digital Wataboo</p><Observatory navigate={p=>{T(p);N('')}}/><div className="modules">{modules.map(([name,glyph,desc])=><button key={name} className="module" onClick={()=>{T(name);N('')}}><Glyph type={glyph}/><strong>{name}</strong><small>{desc}</small></button>)}</div></div>:<div className="subhead"><button onClick={()=>{T('Inicio');N('')}}>‹ Inicio</button><h2 className="sectiontitle">{tab}</h2><button onClick={()=>T('Conversar')}>{s.logged?'Sesión activa':'Conversar'}</button></div>}
 {note&&<div className="notice" role="status">{note}</div>}
 {tab==='Supervisor'&&<><section><h2>Supervisor local</h2><div className="row"><strong className={s.running?'ok':'muted'}>{s.running?'Activo':'Detenido'}</strong><button className="primary" onClick={()=>action(s.running?'stop':'start')}>{s.running?'Detener':'Activar supervisor'}</button></div><div className="row">API Tríade <span>{s.running&&s.checks?.timestamp?health(s.checks.api):'Sin observación activa'}</span></div><div className="row">Ollama <span>{s.running&&s.checks?.timestamp?health(s.checks.ollama):'Sin observación activa'}</span></div><small>Consulta cada 30 s. Sin arranque automático de modelos ni reinicios no autorizados.</small>{tab==='Supervisor'&&<><div className="row"><button onClick={()=>action('termuxInspect')}>Diagnóstico Termux</button><button onClick={()=>action('termuxLaunch')}>Iniciar motor autorizado</button><button disabled={!s.running} onClick={()=>action('keepAwake')}>Mantener CPU 15 min</button></div><p>Wake lock restante: {s.native?.awakeSeconds||0} s. El inicio requiere un lanzador aprobado en Termux.</p><details><summary>Últimas observaciones locales ({s.monitorHistory?.length||0})</summary>{s.monitorHistory?.slice().reverse().map((h,i)=><div className="sensor" key={i}>{new Date(h.timestamp).toLocaleString()} · API {h.api||"sin respuesta"} · Ollama {h.ollama||"sin respuesta"} · RAM {h.ramMiB??"—"} MiB</div>)}</details><button disabled={busy||!s.logged} onClick={()=>run('runtime')}>Consultar estado del motor</button>{data.runtime&&<pre className="data">{JSON.stringify(data.runtime,null,2)}</pre>}</>}</section><div className="grid">{tiles.map(([k,v])=><div key={k} className="tile"><h3>{k}</h3><div className="value">{v}</div></div>)}</div><section><h2>Arquitectura</h2><p>Central · Hipotálamo · Bodega · Cristal · Safety · Verificación</p><small>El estado individual de las neuronas requiere un endpoint certificado. No se simula actividad.</small></section></>}
 {tab==='Inicio'&&<><section><h2>Estado del sistema</h2><div className="grid">{tiles.map(([k,v])=><div key={k} className="tile"><h3>{k}</h3><div className="value">{v}</div></div>)}</div><div className="row"><span>Supervisor</span><strong>{s.running?'Activo':'Detenido'}</strong></div><div className="row"><span>Sesión del motor</span><strong>{s.logged?'Validada':'No validada'}</strong></div><small>Motor cognitivo interno en integración. Esta edición mantiene el motor Termux.</small></section></>}
 {tab==='Modelos'&&<section><h2>Modelos de IA</h2><p>Motor actual: Ollama local. La inferencia incorporada está en certificación de convergencia.</p><button onClick={()=>T('Supervisor')}>Consultar motor</button><button onClick={()=>T('Recursos')}>Consultar recursos</button></section>}
 {tab==='Terminal'&&<section><h2>Terminal gobernada</h2><p>Diagnóstico autorizado del motor existente. La terminal Python incorporada aún no forma parte de esta edición.</p><button onClick={()=>action('termuxInspect')}>Ejecutar diagnóstico autorizado</button><button onClick={()=>T('Permisos')}>Gestionar permisos</button></section>}
 {tab==='Percepción'&&<section><h2>Percepción del dispositivo</h2><p>Lecturas físicas autorizadas desde Recursos. Cámara, micrófono y análisis multimodal aún no están integrados.</p><button onClick={()=>T('Recursos')}>Consultar sensores</button></section>}
 {tab==='Misiones'&&<section><h2>Misiones</h2><p>El gestor de tareas cognitivas aún no está integrado en la APK. No se muestran tareas ficticias.</p><button onClick={()=>T('Conversar')}>Abrir conversación</button></section>}
 {tab==='Laboratorio'&&<section><h2>Laboratorio cognitivo</h2><p>Las nuevas capacidades se prueban antes de publicarse en el canal firmado. No se ejecuta código generado automáticamente.</p><button onClick={()=>T('Neuronas')}>Inventario neuronal</button><button onClick={()=>T('Actualizar')}>Versiones verificadas</button></section>}
 {tab==='Hipotálamo'&&<section><h2>Hipotálamo</h2><p>Contexto y señales del núcleo. No hay telemetría individual certificada para esta edición.</p><button onClick={()=>T('Neuronas')}>Consultar inventario</button></section>}
 {tab==='Cristal'&&<section><h2>Cristal · Verificación</h2><p>Coherencia, seguridad y evidencias. La revisión cognitiva se conserva en el motor original; su integración interna está pendiente.</p><button onClick={()=>T('Permisos')}>Compuerta humana</button></section>}
 {tab==='Conversar'&&<section><h2>Conversación local autenticada</h2>{s.sessionPhase==='checking'?<p>Validando sesión guardada…</p>:!s.logged?<>{s.sessionNotice&&<p>{s.sessionNotice}</p>}{s.sessionPhase==='offline'&&<div className="row"><button onClick={()=>action('sessionRestore')}>Revalidar sesión</button><button onClick={()=>{action('sessionForget');D({});H([])}}>Olvidar sesión local</button></div>}<label>Usuario<input autoComplete="off" value={user} onChange={e=>U(e.target.value)}/></label><label>Contraseña<input type="password" autoComplete="off" value={pass} onChange={e=>P(e.target.value)}/></label><button className="primary" disabled={busy||!user||!pass} onClick={()=>{run('login',{username:user,password:pass});P('')}}>Iniciar sesión</button></>:<><div className="row"><button disabled={busy||s.pending} onClick={()=>run('new')}>Nueva conversación</button><button disabled={busy||!s.conversation} onClick={()=>run('history')}>Consultar historial</button><button disabled={busy} onClick={()=>run('logout')}>Cerrar sesión</button></div>{data.history&&<details><summary>Historial recuperado del motor</summary><pre className="data">{JSON.stringify(data.history,null,2)}</pre></details>}{history.map((h,i)=><div key={i} className={'msg '+(h.role==='Tú'?'user':'')}><small>{h.role}</small><div>{h.text}</div></div>)}{s.pending&&<p className="warn">Turno sin confirmar. No se repite. Requiere reconciliación en el motor.</p>}<textarea maxLength={2000} placeholder="Escribe a Tríade" value={msg} onChange={e=>M(e.target.value)}/><button className="primary" disabled={busy||!s.conversation||s.pending||!msg.trim()} onClick={()=>{const text=msg;H(h=>[...h,{role:'Tú',text}]);M('');run('turn',{text})}}>Enviar</button></>} {busy&&<p>Operación en curso…</p>}<p>Solo 127.0.0.1:8010. Se requiere motor instalado y ruta conversacional certificada.</p></section>}
 {tab==='Permisos'&&<section><h2>Compuerta humana</h2><div className="row"><span>Notificaciones · {s.notifications?'Permitidas':'No permitidas'}</span><button onClick={()=>action('notifications')}>Solicitar</button></div><div className="row"><span>Batería · {s.batteryExempt?'Sin optimización':'Gestionada por Android'}</span><button onClick={()=>action('battery')}>Ajustes</button></div><div className="row"><span>Motor Termux</span><button onClick={()=>action('termuxSettings')}>Permisos de Termux</button><button onClick={()=>action('termux')}>Abrir Termux</button></div><div className="row"><span>Permisos de Tríade</span><button onClick={()=>action('appSettings')}>Ajustes</button></div><div className="row"><span>Instalar actualización · {s.native?.installer?'Autorizado':'No autorizado'}</span><button onClick={()=>action('installer')}>Ajustes</button></div><div className="row"><span>Puente Termux · {s.native?.termuxPermission?'Permiso concedido':'No concedido'}</span><button onClick={()=>action('termuxPermission')}>Solicitar</button></div><p>El permiso Termux es potente. Tríade limita sus botones a diagnóstico y lanzador local aprobado; actívalo solo si confías en la APK y no habilites otras apps desconocidas. Requiere allow-external-apps en Termux.</p><small>Sin root, accesibilidad, lectura global de archivos, cámara ni micrófono innecesarios.</small></section>}
 {tab==='Actualizar'&&<section><h2>Tríade Update</h2><div className="row"><span>Versión instalada</span><strong>{s.update?.version||'—'}</strong></div><div className="row"><span>Descarga automática</span><button onClick={()=>action('updateToggle')}>{s.update?.auto?'Desactivar':'Activar'}</button></div><div className="notice">{s.update?.status||'Sin comprobación'}{s.update?.busy?' · En curso':''}</div>{s.update?.scheduleWarning&&<p className="warn">{s.update.scheduleWarning}</p>}<div className="row"><button disabled={s.update?.busy} onClick={()=>action('updateCheck')}>Buscar y descargar</button><button className="primary" disabled={!s.update?.ready||s.update?.busy} onClick={()=>action('updateInstall')}>Instalar actualización</button></div><p>Canal firmado de Wataboo. Comprueba cada 6 h si Android permite ejecutar el trabajo; descarga privada, verificación de SHA-256, identidad y versión. Android solicita autorización para instalar.</p></section>}
 {tab==='Neuronas'&&<section><h2>Neuronas del motor</h2><p>Se consulta el inventario real del backend. No se simula actividad.</p><button disabled={busy||!s.logged} onClick={()=>run('neurons')}>Consultar neuronas</button>{Array.isArray(data.neurons?.neurons)&&<><p>{data.neurons.neurons.length} registros devueltos</p>{data.neurons.neurons.map((n,i)=><div className="sensor" key={i}><strong>{String(n.name||n.neuron_name||n.neuron_id||n.id||'Registro '+(i+1))}</strong><p>{String(n.status||n.state||n.lifecycle_state||'Estado no informado')}</p></div>)}</>}{data.neurons&&<details><summary>Evidencia del backend</summary><pre className="data">{JSON.stringify(data.neurons,null,2)}</pre></details>}</section>}
 {tab==='Recursos'&&<><div className="grid">{tiles.map(([k,v])=><div key={k} className="tile"><h3>{k}</h3><div className="value">{v}</div></div>)}</div><section><h2>Hardware Android</h2><div className="notice">{s.native?.thermal>=3?'Temperatura elevada: reduce la inferencia y evita iniciar más modelos.':s.ram!=null&&s.ram<1536?'RAM disponible baja: libera recursos antes de iniciar el motor.':s.native?.powerSave?'Ahorro activo: las tareas periódicas pueden demorarse.':'Sin alerta de recursos en las lecturas disponibles. No equivale a una certificación de carga.'}</div><div className="row">CPU lógica disponible <strong>{s.native?.cores??'—'}</strong></div><div className="row">Arquitectura <strong>{s.native?.abi??'—'}</strong></div><div className="row">Estado térmico Android (0–6) <strong>{s.native?.thermal??'—'}</strong></div><div className="row">Ahorro energético <strong>{s.native?.powerSave?'Activo':'Inactivo / no informado'}</strong></div><div className="row">Red <strong>{s.native?.network??'—'}</strong></div><div className="row">Sensores físicos <button onClick={()=>action('sensorToggle')}>{s.native?.sensorEnabled?'Detener lecturas':'Activar lecturas'}</button></div>{s.native?.sensors?.map(n=><div key={n.type} className="sensor"><strong>{n.name}</strong><p>{n.values?.join(' · ')||'Sin muestra activa'} · {n.type}</p></div>)}<small>Lecturas solo con la aplicación visible, no se almacenan ni se envían.</small></section><section><h2>Recursos del motor</h2><button disabled={busy||!s.logged} onClick={()=>run('resources')}>Consultar gobernador</button>{data.resources&&<pre className="data">{JSON.stringify(data.resources,null,2)}</pre>}</section></>}
 {tab==='Bodega'&&<section><h2>Memoria gobernada</h2><p>La base conversacional permanece en el motor local. La aplicación no lee archivos privados de Termux ni promueve artefactos de cuarentena.</p><button disabled={busy||!s.logged} onClick={()=>run('conversations')}>Consultar conversaciones</button>{data.conversations&&<pre className="data">{JSON.stringify(data.conversations,null,2)}</pre>}<p>La reconciliación de turnos sigue gobernada por el motor. No se reejecutan turnos automáticamente.</p></section>}
 <footer>Ω · Toda alma cuenta · Tríade / Agencia Digital Wataboo · Experimental, sin certificación de producción.</footer></main>
}
createRoot(document.getElementById('root')).render(<App/>);
EOF
cat > app/src/main/java/co/wataboo/triade/Updates.java <<'EOF'
package co.wataboo.triade;
import android.Manifest;
import android.app.*;
import android.app.job.*;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.*;

final class Updates {
 static final String REPO="https://github.com/WatabooColosus/triadees/releases/download/";
 static final String API="https://api.github.com/repos/WatabooColosus/triadees/releases?per_page=30";
 static final String ASSET="Triade-Android.apk";
 static final long INTERVAL=6*60*60*1000L, LIMIT=768L*1024*1024;
 static final int JOB=9123;
 static final AtomicBoolean busy=new AtomicBoolean();
 static android.content.SharedPreferences prefs(Context c){return c.getSharedPreferences("updates",0);}
 static File folder(Context c){return new File(c.getFilesDir(),"updates");}
 static File apk(Context c){return new File(folder(c),"update.apk");}
 static long code(PackageInfo p){return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;}
 static PackageInfo current(Context c) throws Exception{return c.getPackageManager().getPackageInfo(c.getPackageName(),Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES);}
 static String hex(byte[] b){StringBuilder s=new StringBuilder();for(byte v:b)s.append(String.format(Locale.ROOT,"%02x",v&255));return s.toString();}
 static String sha(File f) throws Exception{
  MessageDigest md=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)md.update(b,0,n);}return hex(md.digest());
 }
 static Set<String> signers(PackageInfo p) throws Exception{
  android.content.pm.Signature[] sig=Build.VERSION.SDK_INT>=28?p.signingInfo.getApkContentsSigners():p.signatures;
  Set<String> set=new HashSet<>();if(sig!=null)for(android.content.pm.Signature x:sig)set.add(hex(MessageDigest.getInstance("SHA-256").digest(x.toByteArray())));return set;
 }
 static void verify(Context c,File f,long expected,String hash) throws Exception{
  if(!f.isFile()||f.length()>LIMIT||!hash.matches("[a-f0-9]{64}")||!sha(f).equals(hash))throw new IOException("SHA-256 incorrecto");
  PackageInfo p=c.getPackageManager().getPackageArchiveInfo(f.getPath(),Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES);
  PackageInfo installed=current(c);
  if(p==null||!c.getPackageName().equals(p.packageName)||code(p)!=expected||code(p)<=code(installed))throw new IOException("Paquete o versión incorrectos");
  Set<String> a=signers(p),b=signers(installed);
  if(a.isEmpty()||!a.equals(b))throw new SecurityException("Firma distinta de la instalada");
 }
 static boolean trusted(URL u){
  String h=u.getHost();return "https".equals(u.getProtocol())&&u.getUserInfo()==null&&(u.getPort()==-1||u.getPort()==443)&&Arrays.asList("github.com","api.github.com","release-assets.githubusercontent.com","objects.githubusercontent.com").contains(h);
 }
 static void download(String raw,OutputStream out,long limit) throws Exception{
  URL url=new URL(raw);
  for(int i=0;i<6;i++){
   if(!trusted(url))throw new SecurityException("Destino no autorizado");
   HttpURLConnection h=(HttpURLConnection)url.openConnection();
   try{
    h.setInstanceFollowRedirects(false);h.setConnectTimeout(10000);h.setReadTimeout(20000);h.setRequestProperty("User-Agent","Triade-Android-Update");h.setRequestProperty("Accept","application/vnd.github+json, application/octet-stream, */*");
    int status=h.getResponseCode();
    if(status>=300&&status<400){String loc=h.getHeaderField("Location");if(loc==null)throw new IOException("Redirect sin destino");url=new URL(url,loc);continue;}
    if(status!=200)throw new IOException("GitHub HTTP "+status);
    long declared=h.getContentLengthLong();if(declared>limit)throw new IOException("Tamaño excedido");
    try(InputStream in=h.getInputStream()){byte[] b=new byte[8192];int n;long count=0;while((n=in.read(b))!=-1){count+=n;if(count>limit||Thread.currentThread().isInterrupted())throw new IOException("Descarga interrumpida o excesiva");out.write(b,0,n);}}
    return;
   }finally{h.disconnect();}
  }
  throw new IOException("Demasiadas redirecciones");
 }
 static String text(String url,int max) throws Exception{ByteArrayOutputStream b=new ByteArrayOutputStream();download(url,b,max);return new String(b.toByteArray(),StandardCharsets.UTF_8);}
 static void status(Context c,String s){prefs(c).edit().putString("status",s).apply();}
 static JSONObject state(Context c){
  JSONObject j=new JSONObject();try{
   PackageInfo p=current(c);
   long installed=code(p),readyCode=prefs(c).getLong("readyCode",0);
   boolean ready=apk(c).isFile()&&readyCode>installed;
   String message=prefs(c).getString("status","Canal firmado pendiente de comprobar");
   if(!busy.get()&&message.startsWith("Actualización ")&&message.contains("lista para instalar")&&!ready){
    message=readyCode>0&&readyCode<=installed?"Versión "+installed+" instalada":"Descarga no disponible. Pulsa Buscar y descargar.";
   }
   j.put("version",p.versionName+" ("+installed+")");j.put("auto",prefs(c).getBoolean("auto",true));j.put("busy",busy.get());j.put("status",message);j.put("scheduleWarning",prefs(c).getString("scheduleWarning",""));j.put("ready",ready);
  }catch(Exception ignored){}return j;
 }
 static void schedule(Context c){
  try {
   JobScheduler scheduler=c.getSystemService(JobScheduler.class);
   if(scheduler==null)throw new IllegalStateException("JobScheduler no disponible");
   if(!prefs(c).getBoolean("auto",true)){scheduler.cancel(JOB);prefs(c).edit().putString("scheduleWarning","").apply();return;}
   if(c.checkSelfPermission(Manifest.permission.ACCESS_NETWORK_STATE)!=PackageManager.PERMISSION_GRANTED)throw new SecurityException("ACCESS_NETWORK_STATE no disponible");
   if(scheduler.getPendingJob(JOB)==null){
    int result=scheduler.schedule(new JobInfo.Builder(JOB,new ComponentName(c,UpdateJob.class)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(INTERVAL).setPersisted(true).build());
    if(result!=JobScheduler.RESULT_SUCCESS)throw new IllegalStateException("Android rechazó la tarea periódica");
   }
   prefs(c).edit().putString("scheduleWarning","").apply();
  }catch(RuntimeException e){
   android.util.Log.w("TriadeUpdates","Periodic update scheduling unavailable",e);
   prefs(c).edit().putString("scheduleWarning","Comprobación periódica no disponible. Usa Buscar y descargar.").apply();
  }
 }
 static void toggle(Context c){
  boolean enabled=!prefs(c).getBoolean("auto",true);
  prefs(c).edit().putBoolean("auto",enabled).apply();schedule(c);
  if(enabled)start(c,false);
 }
 static void start(Context ctx,boolean force){
  Context c=ctx.getApplicationContext();
  if(!force&&!prefs(c).getBoolean("auto",true))return;
  if(!force&&System.currentTimeMillis()-prefs(c).getLong("lastCheck",0)<INTERVAL)return;
  new Thread(()->check(c,force),"triade-update").start();
 }
 static void check(Context c,boolean force){
  if(!force&&!prefs(c).getBoolean("auto",true))return;
  if(!force&&System.currentTimeMillis()-prefs(c).getLong("lastCheck",0)<INTERVAL)return;
  if(!busy.compareAndSet(false,true))return;
  File tmp=new File(folder(c),"download.tmp.apk");
  try{
   status(c,"Consultando canal firmado");
   JSONArray list=new JSONArray(text(API,2*1024*1024));long installed=code(current(c)),best=installed;JSONObject chosen=null;
   for(int i=0;i<list.length();i++){
    JSONObject r=list.getJSONObject(i);String tag=r.optString("tag_name");
    if(r.optBoolean("draft")||!r.optBoolean("prerelease")||!tag.matches("android-native-v[0-9]{1,9}"))continue;
    long v=Long.parseLong(tag.substring("android-native-v".length()));if(v>best){best=v;chosen=r;}
   }
   if(chosen==null){status(c,"No hay una versión firmada más reciente");return;}
   String tag=chosen.getString("tag_name"),base=REPO+tag+"/";JSONArray assets=chosen.getJSONArray("assets");JSONObject asset=null;
   for(int i=0;i<assets.length();i++){JSONObject a=assets.getJSONObject(i);if(ASSET.equals(a.optString("name"))&&"uploaded".equals(a.optString("state"))){asset=a;break;}}
   if(asset==null||asset.optLong("size",0)<=0||asset.optLong("size",0)>LIMIT)throw new IOException("APK publicada no disponible");
   String checksum=text(base+"SHA256SUMS",4096).trim();
   if(!checksum.matches("[a-f0-9]{64} [ *]Triade-Android\\.apk"))throw new IOException("Manifiesto SHA-256 inválido");
   String hash=checksum.substring(0,64),digest=asset.optString("digest");
   if(!digest.isEmpty()&&!digest.equals("null")&&!digest.equals("sha256:"+hash))throw new IOException("Digest inconsistente");
   if(prefs(c).getLong("readyCode",0)==best&&apk(c).isFile()){
    try{verify(c,apk(c),best,hash);status(c,"Actualización "+best+" lista para instalar");return;}catch(Exception ignored){}
   }
   if(!folder(c).isDirectory()&&!folder(c).mkdirs())throw new IOException("No se pudo preparar almacenamiento");
   long size=asset.getLong("size");
   if(folder(c).getUsableSpace()<size*2+256L*1024*1024)throw new IOException("Espacio insuficiente para descarga e instalación segura");
   if(!force&&size>32L*1024*1024){status(c,"Versión "+best+" disponible ("+(size/1048576)+" MiB). Pulsa Buscar y descargar para autorizar.");return;}
   status(c,"Descargando versión "+best+" ("+(size/1048576)+" MiB)");
   try(FileOutputStream out=new FileOutputStream(tmp)){download(base+ASSET,out,LIMIT);out.getFD().sync();}
   if(tmp.length()!=size)throw new IOException("Tamaño descargado inconsistente");
   verify(c,tmp,best,hash);
   if(!force&&!prefs(c).getBoolean("auto",true)){status(c,"Actualizaciones automáticas desactivadas");return;}
   Files.move(tmp.toPath(),apk(c).toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
   prefs(c).edit().putLong("readyCode",best).putString("hash",hash).apply();
   status(c,"Actualización "+best+" verificada, lista para instalar");
   notifyReady(c,best);
  }catch(Exception e){status(c,"No se actualizó: "+(e.getMessage()==null?e.getClass().getSimpleName():e.getMessage()));}
  finally{tmp.delete();prefs(c).edit().putLong("lastCheck",System.currentTimeMillis()).apply();busy.set(false);}
 }
 static void notifyReady(Context c,long version){
  if(Build.VERSION.SDK_INT>=33&&c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return;
  NotificationManager n=c.getSystemService(NotificationManager.class);
  n.createNotificationChannel(new NotificationChannel("triade_updates","Actualizaciones Tríade",NotificationManager.IMPORTANCE_DEFAULT));
  Intent i=new Intent(c,MainActivity.class);
  PendingIntent pi=PendingIntent.getActivity(c,22,i,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  n.notify(23,new Notification.Builder(c,"triade_updates").setSmallIcon(R.drawable.logo).setContentTitle("Tríade · versión "+version).setContentText("Descarga verificada. Abre Tríade para instalar.").setContentIntent(pi).setAutoCancel(true).build());
 }
 static void install(Activity a){
  if(!busy.compareAndSet(false,true))return;
  new Thread(()->{try{
   long v=prefs(a).getLong("readyCode",0);verify(a,apk(a),v,prefs(a).getString("hash",""));
   a.runOnUiThread(()->{try{
    if(a.isFinishing()||a.isDestroyed())return;
    if(!a.getPackageManager().canRequestPackageInstalls()){
     status(a,"Autoriza instalar aplicaciones de esta fuente y vuelve a pulsar Instalar");
     a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+a.getPackageName())));return;
    }
    Intent i=new Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse("content://co.wataboo.triade.updates/update.apk"),"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
    a.startActivity(i);
   }catch(Exception e){status(a,"No se pudo abrir el instalador de Android");}});
  }catch(Exception e){status(a,"Instalación bloqueada: "+e.getMessage());}
  finally{busy.set(false);}},"triade-install").start();
 }
}
EOF
cat > app/src/main/java/co/wataboo/triade/UpdateJob.java <<'EOF'
package co.wataboo.triade;
import android.app.job.*;
public class UpdateJob extends JobService {
 private Thread work;
 @Override public boolean onStartJob(JobParameters params){
  work=new Thread(()->{try{Updates.check(getApplicationContext(),false);}finally{jobFinished(params,false);}},"triade-update-job");work.start();return true;
 }
 @Override public boolean onStopJob(JobParameters params){if(work!=null)work.interrupt();return false;}
}
EOF
cat > app/src/main/java/co/wataboo/triade/UpdateProvider.java <<'EOF'
package co.wataboo.triade;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
public class UpdateProvider extends ContentProvider {
 @Override public boolean onCreate(){return true;}
 private File file(Uri u){if(!"co.wataboo.triade.updates".equals(u.getAuthority())||!"/update.apk".equals(u.getPath()))throw new SecurityException("Ruta no autorizada");return Updates.apk(getContext());}
 @Override public String getType(Uri u){file(u);return "application/vnd.android.package-archive";}
 @Override public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{if(!"r".equals(mode))throw new SecurityException();return ParcelFileDescriptor.open(file(u),ParcelFileDescriptor.MODE_READ_ONLY);}
 @Override public Cursor query(Uri u,String[] projection,String selection,String[] args,String sort){
  File f=file(u);String[] columns=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;
  MatrixCursor cursor=new MatrixCursor(columns);Object[] row=new Object[columns.length];for(int i=0;i<columns.length;i++){if(OpenableColumns.DISPLAY_NAME.equals(columns[i]))row[i]="Triade-Android.apk";if(OpenableColumns.SIZE.equals(columns[i]))row[i]=f.length();}cursor.addRow(row);return cursor;
 }
 @Override public Uri insert(Uri u,ContentValues v){throw new SecurityException();}
 @Override public int update(Uri u,ContentValues v,String s,String[] args){throw new SecurityException();}
 @Override public int delete(Uri u,String s,String[] args){throw new SecurityException();}
}
EOF
cat > app/src/main/java/co/wataboo/triade/SessionVault.java <<'EOF'
package co.wataboo.triade;
import android.content.Context;
import android.security.keystore.*;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

final class SessionVault {
 private static final String ALIAS="triade.session.v1";
 private static javax.crypto.SecretKey key(boolean create)throws Exception{
  KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
  if(!ks.containsAlias(ALIAS)){
   if(!create)throw new java.security.KeyStoreException("Session key missing");
   KeyGenerator gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
   gen.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());gen.generateKey();
  }
  return (javax.crypto.SecretKey)ks.getKey(ALIAS,null);
 }
 static void save(Context c,JSONObject value)throws Exception{
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key(true));
  cipher.updateAAD(c.getPackageName().getBytes(StandardCharsets.UTF_8));
  String data=Base64.encodeToString(cipher.doFinal(value.toString().getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
  if(!c.getSharedPreferences("secure_session",0).edit().putString("iv",Base64.encodeToString(cipher.getIV(),Base64.NO_WRAP)).putString("ciphertext",data).commit())throw new java.io.IOException("Session write failed");
 }
 static JSONObject load(Context c)throws Exception{
  android.content.SharedPreferences p=c.getSharedPreferences("secure_session",0);String data=p.getString("ciphertext",null);if(data==null)return null;
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(p.getString("iv",""),Base64.NO_WRAP)));
  cipher.updateAAD(c.getPackageName().getBytes(StandardCharsets.UTF_8));
  return new JSONObject(new String(cipher.doFinal(Base64.decode(data,Base64.NO_WRAP)),StandardCharsets.UTF_8));
 }
 static void clear(Context c){c.getSharedPreferences("secure_session",0).edit().clear().commit();}
}
EOF
cat > app/src/main/java/co/wataboo/triade/NativeDevice.java <<'EOF'
package co.wataboo.triade;
import android.content.*;
import android.content.pm.PackageManager;
import android.hardware.*;
import android.net.*;
import android.os.*;
import java.util.*;
import org.json.*;

final class NativeDevice implements SensorEventListener {
 private final Context c;
 private final SensorManager sm;
 private boolean enabled=false,visible=false;
 private final Map<String,JSONArray> samples=new LinkedHashMap<>();
 private final int[] types={Sensor.TYPE_ACCELEROMETER,Sensor.TYPE_GYROSCOPE,Sensor.TYPE_LIGHT,Sensor.TYPE_MAGNETIC_FIELD,Sensor.TYPE_PRESSURE,Sensor.TYPE_PROXIMITY};
 NativeDevice(Context context){c=context.getApplicationContext();sm=c.getSystemService(SensorManager.class);}
 synchronized void toggle(){enabled=!enabled;refresh();}
 synchronized void resume(){visible=true;refresh();}
 synchronized void pause(){visible=false;refresh();}
 private void refresh(){
  if(sm==null)return;
  sm.unregisterListener(this);samples.clear();
  if(enabled&&visible)for(int t:types){Sensor s=sm.getDefaultSensor(t);if(s!=null)sm.registerListener(this,s,SensorManager.SENSOR_DELAY_NORMAL);}
 }
 @Override public synchronized void onSensorChanged(SensorEvent e){
  if(!enabled||!visible)return;
  JSONArray a=new JSONArray();try{for(float f:e.values)if(Float.isFinite(f))a.put(Math.round(f*100.0)/100.0);samples.put(e.sensor.getStringType(),a);}catch(Exception ignored){}
 }
 @Override public void onAccuracyChanged(Sensor sensor,int accuracy){}
 synchronized JSONObject snapshot(){
  JSONObject j=new JSONObject();try{
   j.put("cores",Runtime.getRuntime().availableProcessors());j.put("abi",Build.SUPPORTED_ABIS[0]);j.put("sdk",Build.VERSION.SDK_INT);j.put("uptimeMin",SystemClock.elapsedRealtime()/60000);
   PowerManager p=c.getSystemService(PowerManager.class);
   j.put("powerSave",p.isPowerSaveMode());if(Build.VERSION.SDK_INT>=29)j.put("thermal",p.getCurrentThermalStatus());
   j.put("awakeSeconds",Math.max(0,(Monitor.awakeUntil-SystemClock.elapsedRealtime())/1000));
   j.put("termuxPermission",c.checkSelfPermission("com.termux.permission.RUN_COMMAND")==PackageManager.PERMISSION_GRANTED);
   j.put("installer",c.getPackageManager().canRequestPackageInstalls());
   ConnectivityManager cm=c.getSystemService(ConnectivityManager.class);NetworkCapabilities n=cm.getNetworkCapabilities(cm.getActiveNetwork());
   j.put("network",n==null?"Sin red":n.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)?"Wi-Fi":n.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)?"Móvil":"Otra red");
   j.put("internetValidated",n!=null&&n.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED));
   JSONArray inventory=new JSONArray();
   if(sm!=null)for(int t:types){Sensor s=sm.getDefaultSensor(t);if(s!=null){JSONObject item=new JSONObject().put("name",s.getName()).put("type",s.getStringType());JSONArray a=samples.get(s.getStringType());if(a!=null)item.put("values",a);inventory.put(item);}}
   j.put("sensors",inventory);j.put("sampling",enabled&&visible);j.put("sensorEnabled",enabled);
  }catch(Exception ignored){}return j;
 }
}
EOF
echo "Android project generated."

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
  versionCode 1
  versionName '0.1.0-lab'
 }
 compileOptions { sourceCompatibility JavaVersion.VERSION_17; targetCompatibility JavaVersion.VERSION_17 }
}
EOF
cat > app/src/main/AndroidManifest.xml <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
 <uses-permission android:name="android.permission.INTERNET"/>
 <uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>
 <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
 <uses-permission android:name="android.permission.FOREGROUND_SERVICE_SPECIAL_USE"/>
 <queries><package android:name="com.termux"/></queries>
 <application android:label="Tríade" android:icon="@drawable/logo" android:theme="@android:style/Theme.Material.NoActionBar" android:allowBackup="false" android:networkSecurityConfig="@xml/network" android:usesCleartextTraffic="false">
  <activity android:name=".MainActivity" android:exported="true" android:configChanges="orientation|screenSize|keyboardHidden">
   <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
  </activity>
  <service android:name=".Monitor" android:exported="false" android:foregroundServiceType="specialUse">
   <property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" android:value="User-started local engine availability monitor with persistent stop notification"/>
  </service>
 </application>
</manifest>
EOF
cat > app/src/main/res/xml/network.xml <<'EOF'
<network-security-config><base-config cleartextTrafficPermitted="false"/><domain-config cleartextTrafficPermitted="true"><domain>127.0.0.1</domain></domain-config></network-security-config>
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
    j.put("api",api);j.put("ollama",LocalApi.health(11434,"/api/version"));snapshot=j.toString();
  }catch(Exception ignored){}},0,30,TimeUnit.SECONDS);
 }
 @Override public int onStartCommand(Intent intent,int flags,int startId){if(intent!=null&&"STOP".equals(intent.getAction()))stopSelf();return START_NOT_STICKY;}
 @Override public void onDestroy(){running=false;if(executor!=null)executor.shutdownNow();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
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
 @Override public void onCreate(Bundle state){
  super.onCreate(state);getWindow().setStatusBarColor(Color.rgb(10,23,40));getWindow().setNavigationBarColor(Color.rgb(10,23,40));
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
  if(Build.VERSION.SDK_INT>=35){web.setOnApplyWindowInsetsListener((v,insets)->{android.graphics.Insets b=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(b.left,b.top,b.right,b.bottom);return insets;});web.requestApplyInsets();}
 }
 private void reply(String id,JSONObject result){runOnUiThread(()->{if(!closed)web.evaluateJavascript("window.nativeReply("+JSONObject.quote(id)+","+result.toString()+")",null);});}
 private JSONObject error(String message){JSONObject j=new JSONObject();try{j.put("error",message);}catch(Exception ignored){}return j;}
 private void settings(Intent intent){runOnUiThread(()->{try{startActivity(intent);}catch(Exception ignored){}});}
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
    j.put("running",Monitor.running);j.put("checks",new JSONObject(Monitor.snapshot));j.put("logged",!token.isEmpty());j.put("conversation",!cid.isEmpty());j.put("pending",pending);return j.toString();
   }catch(Exception e){return "{}";}
  }
  @JavascriptInterface public void action(String action){
   switch(action){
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
      token="";cid="";pending=false;
      r=LocalApi.request(8010,"/api/auth/login","POST",new JSONObject().put("username",input.getString("username")).put("password",input.getString("password")),null,15000);
      if(r.getInt("http")==200){token=r.getJSONObject("body").getString("access_token");}
      reply(id,new JSONObject().put("http",r.getInt("http")).put("logged",!token.isEmpty()));return;
     case "logout":
      try{r=LocalApi.request(8010,"/api/auth/logout","POST",null,token,10000);reply(id,new JSONObject().put("http",r.getInt("http")));}finally{token="";cid="";pending=false;}return;
     case "new":
      if(token.isEmpty())throw new IllegalStateException("Inicia sesión");
      r=LocalApi.request(8010,"/api/conversations","POST",new JSONObject().put("title","Tríade Android"),token,10000);
      if(r.getInt("http")==201){cid=r.getJSONObject("body").getString("conversation_id");if(!cid.matches("[A-Za-z0-9_-]{1,160}")){cid="";throw new SecurityException();}pending=false;}
      reply(id,new JSONObject().put("http",r.getInt("http")).put("conversation",!cid.isEmpty()));return;
     case "turn":
      if(token.isEmpty()||cid.isEmpty()||pending)throw new IllegalStateException("Sesión o conversación no disponible; no se reintenta un turno pendiente");
      String text=input.getString("text");if(text.isBlank()||text.length()>2000)throw new IllegalArgumentException("Mensaje de 1 a 2000 caracteres");
      pending=true;
      r=LocalApi.request(8010,"/api/conversations/"+cid+"/turns","POST",new JSONObject().put("request_id",UUID.randomUUID().toString()).put("text",text),token,240000);
      if(r.getInt("http")==200&&"completed".equals(r.getJSONObject("body").optString("status")))pending=false;
      reply(id,r);return;
     default:throw new SecurityException();
    }
   }catch(Exception e){if("logout".equals(op)){token="";cid="";pending=false;}reply(id,error(e instanceof IllegalStateException||e instanceof IllegalArgumentException?e.getMessage():"Operación no confirmada: "+e.getClass().getSimpleName()));}});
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
cat > ui.jsx <<'EOF'
import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
const waiting=new Map();let seq=0;
window.nativeReply=(id,r)=>{if(waiting.has(id)){waiting.get(id)(r);waiting.delete(id)}else window.dispatchEvent(new CustomEvent('native-notice',{detail:r}))};
const read=()=>{try{return JSON.parse(Triade.state())}catch{return {}}};
const call=(op,data={})=>new Promise(resolve=>{const id=String(++seq);waiting.set(id,resolve);Triade.call(id,op,JSON.stringify(data))});
const action=x=>Triade.action(x);
function Logo(){return <svg className="logo" viewBox="0 0 108 108" aria-label="Logo Tríade"><path d="M54 18L89 79H19Z" fill="none" stroke="#36e6dc" strokeWidth="4"/><path d="M54 31V62L31 75M54 62L77 75" stroke="#a78bfa" fill="none" strokeWidth="4"/>{[[54,18],[19,79],[89,79]].map(([x,y])=><circle key={x} cx={x} cy={y} r="8" fill="#36e6dc"/>)}<circle cx="54" cy="62" r="9" fill="#a78bfa"/></svg>}
function App(){const [s,S]=useState(read),[tab,T]=useState('Inicio'),[note,N]=useState(''),[busy,B]=useState(false),[user,U]=useState(''),[pass,P]=useState(''),[msg,M]=useState(''),[history,H]=useState([]);
 useEffect(()=>{const timer=setInterval(()=>S(read()),1500);const n=e=>N(e.detail.error||'Aviso');window.addEventListener('native-notice',n);return()=>{clearInterval(timer);window.removeEventListener('native-notice',n)}},[]);
 const health=x=>x===200?'Disponible':x?'HTTP '+x:'Sin respuesta';
 const run=async(op,data={})=>{B(true);N('');try{const r=await call(op,data);S(read());if(r.error)N(r.error);else if(r.http===404)N('Ruta no instalada en el motor local. No se usa una ruta alternativa.');else if(r.http===409)N('Turno pendiente: no se reejecutará automáticamente.');else if(r.http>=400)N('Operación no autorizada o disponible: HTTP '+r.http);else if(op==='turn'&&r.body?.status==='completed')H(h=>[...h,{role:'Tríade',text:r.body.response}]);else if(op==='new'&&r.conversation)H([]);else if(op==='logout')H([]);return r}finally{B(false)}};
 const tiles=[['RAM disponible',s.ram==null?'—':s.ram+' MiB'],['Batería',s.battery==null?'—':s.battery+'%'],['Temp. batería',s.temp==null?'—':s.temp+' °C'],['Disco libre',s.disk==null?'—':s.disk+' GiB']];
 return <main><header><Logo/><div><h1>TRÍADE</h1><small>AGENCIA DIGITAL WATABOO · ANDROID LAB 0.1</small><p>{s.model||'Android'} · Android {s.android||'—'}</p></div></header>
 <nav>{['Inicio','Conversar','Permisos','Bodega'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>T(x)}>{x}</button>)}</nav>
 {note&&<div className="notice" role="status">{note}</div>}
 {tab==='Inicio'&&<><section><h2>Supervisor local</h2><div className="row"><strong className={s.running?'ok':'muted'}>{s.running?'Activo':'Detenido'}</strong><button className="primary" onClick={()=>action(s.running?'stop':'start')}>{s.running?'Detener':'Activar supervisor'}</button></div><div className="row">API Tríade <span>{s.running&&s.checks?.timestamp?health(s.checks.api):'Sin observación activa'}</span></div><div className="row">Ollama <span>{s.running&&s.checks?.timestamp?health(s.checks.ollama):'Sin observación activa'}</span></div><small>Consulta cada 30 s. Sin arranque de modelos ni reinicios automáticos.</small></section><div className="grid">{tiles.map(([k,v])=><div key={k} className="tile"><h3>{k}</h3><div className="value">{v}</div></div>)}</div><section><h2>Arquitectura</h2><p>Central · Hipotálamo · Bodega · Cristal · Safety · Verificación</p><small>El estado individual de las neuronas requiere un endpoint certificado. No se simula actividad.</small></section></>}
 {tab==='Conversar'&&<section><h2>Conversación local autenticada</h2>{!s.logged?<><label>Usuario<input autoComplete="off" value={user} onChange={e=>U(e.target.value)}/></label><label>Contraseña<input type="password" autoComplete="off" value={pass} onChange={e=>P(e.target.value)}/></label><button className="primary" disabled={busy||!user||!pass} onClick={()=>{run('login',{username:user,password:pass});P('')}}>Iniciar sesión</button></>:<><div className="row"><button disabled={busy} onClick={()=>run('new')}>Nueva conversación</button><button disabled={busy} onClick={()=>run('logout')}>Cerrar sesión</button></div>{history.map((h,i)=><div key={i} className={'msg '+(h.role==='Tú'?'user':'')}><small>{h.role}</small><div>{h.text}</div></div>)}{s.pending&&<p className="warn">Turno sin confirmar. No se repite. Requiere reconciliación en el motor.</p>}<textarea maxLength={2000} placeholder="Escribe a Tríade" value={msg} onChange={e=>M(e.target.value)}/><button className="primary" disabled={busy||!s.conversation||s.pending||!msg.trim()} onClick={()=>{const text=msg;H(h=>[...h,{role:'Tú',text}]);M('');run('turn',{text})}}>Enviar</button></>} {busy&&<p>Operación en curso…</p>}<p>Solo 127.0.0.1:8010. Se requiere motor instalado y ruta conversacional certificada.</p></section>}
 {tab==='Permisos'&&<section><h2>Compuerta humana</h2><div className="row"><span>Notificaciones · {s.notifications?'Permitidas':'No permitidas'}</span><button onClick={()=>action('notifications')}>Solicitar</button></div><div className="row"><span>Batería · {s.batteryExempt?'Sin optimización':'Gestionada por Android'}</span><button onClick={()=>action('battery')}>Ajustes</button></div><div className="row"><span>Motor Termux</span><button onClick={()=>action('termuxSettings')}>Permisos de Termux</button><button onClick={()=>action('termux')}>Abrir Termux</button></div><div className="row"><span>Permisos de Tríade</span><button onClick={()=>action('appSettings')}>Ajustes</button></div><small>No se solicita root, acceso global a archivos ni ejecución arbitraria en Termux.</small></section>}
 {tab==='Bodega'&&<section><h2>Memoria gobernada</h2><p>La base conversacional permanece en el motor local. La aplicación no lee archivos privados de Termux ni promueve artefactos de cuarentena.</p><p>La recuperación del historial y la reconciliación de turnos requieren integración posterior. Los mensajes visibles son de esta sesión.</p></section>}
 <footer>Ω · Toda alma cuenta · Tríade / Agencia Digital Wataboo · Experimental, sin certificación de producción.</footer></main>
}
createRoot(document.getElementById('root')).render(<App/>);
EOF
echo "Android project generated."

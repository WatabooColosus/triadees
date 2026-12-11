#!/usr/bin/env bash
set -euo pipefail
# Run after android-os-cognition/bootstrap.sh; no change to previous release.
cp ../android-os-profiles/local_profiles.py ../android-os-profiles/semantic_memory.py app/src/main/python/
# Embedded Nomic diagnostic; no additional app, no runtime download.
MODEL=app/src/main/assets/nomic.gguf
case "${TRIADE_MODEL_BUNDLE:-1}" in
 0) rm -f "$MODEL" "$MODEL.part"; echo 'NOMIC_BUNDLE: OMITTED';;
 1)
SHA=b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22
if [ ! -f "$MODEL" ] || ! printf '%s  %s\n' "$SHA" "$MODEL" | sha256sum -c -; then
  curl --fail --location --retry 3 --max-time 600 \
    https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe-GGUF/resolve/main/nomic-embed-text-v2-moe.Q4_K_M.gguf \
    -o "$MODEL.part"
  printf '%s  %s\n' "$SHA" "$MODEL.part" | sha256sum -c -
  mv "$MODEL.part" "$MODEL"
fi

 ;;
 *) echo 'Invalid TRIADE_MODEL_BUNDLE (expected 0 or 1)' >&2; exit 1;;
esac
cp app/src/main/assets/QWEN-LICENSE.txt app/src/main/assets/NOMIC-LICENSE.txt
cat ../android-os-profiles/nomic_jni.cpp >> app/src/main/cpp/inference.cpp
cp ../android-os-profiles/NomicProbe.java ../android-os-profiles/VerifiedModelStore.java app/src/main/java/co/wataboo/triade/standalone/
cp ../android-os-profiles/ModelAcquisition.java ../android-os-profiles/BloodEngineObservation.java app/src/main/java/co/wataboo/triade/standalone/
python3 - <<'PY'
from pathlib import Path

def replace(path, old, new):
    p = Path(path)
    s = p.read_text()
    assert s.count(old) == 1, (path, old)
    p.write_text(s.replace(old, new, 1))

root = "app/src/main/java/co/wataboo/triade/standalone/"
native = Path(root + "NativeInference.java")
source = native.read_text()
start = source.index(" private static File model(Context c)throws Exception{")
end = source.index(" static JSONObject run(Context c", start)
native.write_text(source[:start] + """ private static File model(Context c)throws Exception{
  return VerifiedModelStore.acquire(c,VerifiedModelStore.Model.QWEN);
 }
""" + source[end:])
replace(root + "NativeInference.java",
        " private static native byte[] generate(",
        " static native float[] embedNomic(String path,byte[] text);\n static native int engineStateNative();\n private static native byte[] generate(")
replace(root + "ProviderTransport.java",
        " public synchronized int getCalls()",
        " public synchronized String nomicProbe() throws Exception { try { return NomicProbe.run(context).toString(); } catch(Exception e) { return new org.json.JSONObject().put(\"status\",\"BLOCKED\").put(\"reason\",e instanceof IllegalStateException?\"resource_or_inference_guard\":e.getClass().getSimpleName()).toString(); } }\n public synchronized String nomicVector(String role,String text) throws Exception { return NomicProbe.vector(context,role,text).toString(); }\n public synchronized String metabolicSensors() throws Exception { android.app.ActivityManager.MemoryInfo m=new android.app.ActivityManager.MemoryInfo(); context.getSystemService(android.app.ActivityManager.class).getMemoryInfo(m); android.os.PowerManager p=context.getSystemService(android.os.PowerManager.class); return new org.json.JSONObject().put(\"ram_available_mb\",m.availMem/1048576.0).put(\"thermal\",android.os.Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1).toString(); }\n public synchronized String deviceClock() throws Exception { java.util.Calendar c=java.util.Calendar.getInstance(); return new org.json.JSONObject().put(\"year\",c.get(java.util.Calendar.YEAR)).put(\"month\",c.get(java.util.Calendar.MONTH)+1).put(\"day\",c.get(java.util.Calendar.DAY_OF_MONTH)).put(\"hour\",c.get(java.util.Calendar.HOUR_OF_DAY)).put(\"minute\",c.get(java.util.Calendar.MINUTE)).put(\"timezone\",c.getTimeZone().getID()).toString(); }\n public synchronized int getCalls()")
PY
# Bound build memory, not device memory. Keep the existing app ID and signing flow.
printf '\norg.gradle.jvmargs=-Xmx4096m -XX:MaxMetaspaceSize=768m\norg.gradle.workers.max=2\n' >> gradle.properties
python3 - <<'PY'
from pathlib import Path
def edit(path,pairs):
    p=Path(path);s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a[:100])
        s=s.replace(a,b,1)
    p.write_text(s)
java="app/src/main/java/co/wataboo/triade/MainActivity.java"
edit(java,[
    ('  web=new WebView(this);web.setBackgroundColor(Color.rgb(10,23,40));setContentView(web);', '''  web=new WebView(this);web.setBackgroundColor(Color.rgb(10,23,40));
  android.widget.FrameLayout viewport=new android.widget.FrameLayout(this);
  viewport.setTag("triade-safe-viewport");
  viewport.setBackgroundColor(Color.rgb(10,23,40));
  viewport.addView(web,new android.widget.FrameLayout.LayoutParams(-1,-1));
  getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
  if(Build.VERSION.SDK_INT>=35){
   getWindow().setDecorFitsSystemWindows(false);
   viewport.setOnApplyWindowInsetsListener((v,insets)->{
    android.graphics.Insets safe=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
    v.setPadding(safe.left,safe.top,safe.right,safe.bottom);
    return WindowInsets.CONSUMED;
   });
  }
  setContentView(viewport);
  viewport.requestApplyInsets();'''),
    ('  if(Build.VERSION.SDK_INT>=35){web.setOnApplyWindowInsetsListener((v,insets)->{android.graphics.Insets b=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(b.left,b.top,b.right,b.bottom);return insets;});web.requestApplyInsets();}', ''),
    (' private volatile String token="",cid="";',' private volatile String token="",cid="";\n private volatile String localToken="",localUser="";\n private volatile boolean localBusy=false;'),
    ('  restoreSession();\n  try { Updates.schedule','  stopService(new Intent(this,Monitor.class));\n  try { Updates.schedule'),
    ('    j.put("native",device.snapshot());','    j.put("localUser",localUser);j.put("localAuthenticated",!localToken.isEmpty());j.put("localBusy",localBusy);\n    j.put("native",device.snapshot());'),
    ('  @JavascriptInterface public void action(String action){\n   switch(action){','''  @JavascriptInterface public void action(String action){
   if(localToken.isEmpty())return;
   if(!java.util.Arrays.asList("sensorToggle","installer","updateCheck","updateToggle","updateInstall","notifications","battery","appSettings").contains(action))return;
   switch(action){'''),
    ('  @JavascriptInterface public void call(String id,String op,String raw){\n   if(id.length()>80||raw.length()>10000)return;\n   io.execute(()->{try{','''  @JavascriptInterface public void call(String id,String op,String raw){
   if(id.length()>80||raw.length()>10000)return;
   if(!java.util.Arrays.asList("localLogin","localRegister","localLogout","localList","localNew","localHistory","localSend","localStatus","localDiagnostic").contains(op)){reply(id,error("Operación anterior desactivada en perfil interno"));return;}
   io.execute(()->{localBusy=true;try{
    if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(getApplicationContext()));
    String root=new java.io.File(getFilesDir(),"local-profiles-v1").getAbsolutePath();
    Object transport=new co.wataboo.triade.standalone.ProviderTransport(getApplicationContext(),"localSend".equals(op));
    String result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();
    JSONObject output=new JSONObject(result);
    if(output.has("token")){
     localToken=output.getString("token");localUser=output.getString("user");
     output.remove("token");
    }
    if("localLogout".equals(op)&&output.optBoolean("ok")){localToken="";localUser="";}
    if("localSend".equals(op)&&"completed".equals(output.optString("status"))){
     JSONObject ev=output.optJSONObject("last");
     if(ev!=null&&"verified".equals(ev.optString("trace_integrity"))&&ev.optInt("generated_tokens")>0)android.util.Log.i("TriadeProfiles","LOCAL_CHAT_NATIVE_PASS tokens="+ev.optInt("generated_tokens")+" trace=verified");
    }
    if("localStatus".equals(op)){
     try(android.content.res.AssetFileDescriptor fd=getAssets().openFd("qwen.gguf")){output.put("modelAssetBytes",fd.getLength()).put("modelAssetIncluded",true);}catch(java.io.IOException absent){output.put("modelAssetBytes",0).put("modelAssetIncluded",false);}
     try(android.content.res.AssetFileDescriptor fd=getAssets().openFd("nomic.gguf")){output.put("nomicAssetBytes",fd.getLength()).put("nomicAssetIncluded",true);}catch(java.io.IOException absent){output.put("nomicAssetBytes",0).put("nomicAssetIncluded",false);}
     output.put("processPssMiB",android.os.Debug.getPss()/1024.0);
     output.put("pythonStarted",com.chaquo.python.Python.isStarted());
    }
    reply(id,output);
   }catch(Exception|LinkageError e){reply(id,error("Operación local bloqueada: "+e.getClass().getSimpleName()));}
   finally{localBusy=false;}});
  }
  private void legacyCall(String id,String op,String raw){
   if(id.length()>80||raw.length()>10000)return;
   io.execute(()->{try{'''),
    ('closed=true;token="";cid="";','closed=true;token="";cid="";localToken="";localUser="";'),
])
# Keep the original Observatory shell and graph. Replace the user-facing sections
# as a cohesive native-profile UI; the old bridge paths are unavailable above.
p=Path("ui.jsx")
s=p.read_text()
a=s.index("function App(){")
b=s.index("createRoot(document.getElementById('root'))",a)
s=s[:a]+Path("../android-os-profiles/profile-ui.jsx").read_text()+"\n"+s[b:]
p.write_text(s)
Path("health-policy.mjs").write_text(Path("../android-os-profiles/health-policy.mjs").read_text())
with Path("app/src/main/assets/style.css").open("a") as f:
    f.write("""
.organism-map{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-areas:"creator central trainer" "hypothalamus pulse bodega" "crystal qualia blood";gap:12px;position:relative;margin:16px 0;isolation:isolate}.organism-links{position:absolute;inset:0;width:100%;height:100%;color:#487389;z-index:-1;pointer-events:none}.organism-map .organism-node{display:flex;flex-direction:column;gap:6px;align-items:flex-start;text-align:left;min-width:0;min-height:108px;overflow-wrap:anywhere;white-space:normal;padding:12px;background:#112b41;border:1px solid #38566d;border-radius:14px}.organism-node strong{font-size:1rem;color:#e5f6ff}.organism-node small{font-size:.8rem}.organism-state{font-size:.72rem;display:flex;gap:6px;align-items:center;color:#bdc9d5}.organism-dot{flex:0 0 8px;width:8px;height:8px;background:#9aa9b7;border-radius:50%}.evidence-observed .organism-dot{background:#43d9a4}.evidence-historical .organism-dot{background:#77b6eb}.evidence-limited .organism-dot{background:#eabb62}.evidence-blocked .organism-dot{background:#ff7184}.organism-map .evidence-observed{border-color:#3d977e}.organism-map .organ-pulse{grid-area:pulse;background:#153f4b;border-width:2px}.organ-creator{grid-area:creator}.organ-central{grid-area:central}.organ-trainer{grid-area:trainer}.organ-hypothalamus{grid-area:hypothalamus}.organ-bodega{grid-area:bodega}.organ-crystal{grid-area:crystal}.organ-qualia{grid-area:qualia}.organ-blood{grid-area:blood}@media(max-width:520px){.organism-map{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-areas:"pulse pulse" "central hypothalamus" "creator trainer" "qualia crystal" "blood bodega";gap:8px}.organism-links{display:none}.organism-map .organism-node{padding:10px;min-height:94px}}.organism-panel{box-sizing:border-box;background:#10243a;border:1px solid #365d70;border-radius:16px;padding:16px;margin:12px 0;text-align:left;min-width:0}.organism-panel h2,.organism-panel h3{margin:0 0 12px}.organism-panel small{color:#b3c7da;line-height:1.45}.organism-panel .row{flex-wrap:wrap}.organism-nav,.organism-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,155px),1fr));gap:8px;margin:12px 0}.organism-nav button,.organism-metrics>div{min-width:0;background:#152f45;border:1px solid #34516a;border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:5px;text-align:left;align-items:flex-start;overflow-wrap:anywhere}.organism-metrics strong{color:#b8fff3;font-size:1.5rem;font-variant-numeric:tabular-nums}.organism-cause{border-top:1px solid #34516a;padding:10px 0}.organism-cause p{font-size:.9rem;margin:5px 0}.organism-panel summary{cursor:pointer;padding:8px 0}.organism-panel button{min-height:44px;white-space:normal}.profile-login{max-width:460px;margin:8vh auto;padding:24px}.profile-login label{display:block;margin:14px 0}
.profile-login input,.profile-chat textarea{width:100%;box-sizing:border-box;font:inherit;color:#edf8ff;background:#0a1728;border:1px solid #36516b;border-radius:12px;padding:12px}
.profile-login .row button{flex:1}.profile-top{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.profile-chat{min-height:55vh;display:flex;flex-direction:column;gap:12px}.chat-thread{min-height:28vh;max-height:58vh;overflow:auto;display:flex;flex-direction:column;gap:14px;padding:10px 0}
.chat-bubble{max-width:86%;padding:12px 15px;border-radius:16px;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.55}
.chat-bubble.user{align-self:flex-end;background:#294864;color:#eaf8ff}.chat-bubble.assistant{align-self:flex-start;background:#152a40;border:1px solid #34546f}
.chat-bubble small{display:block;color:#a8c3d5;margin-bottom:5px}.chat-pending{color:#76d9db;align-self:flex-start}
.profile-chat textarea{resize:vertical;min-height:74px}.chat-composer{display:flex;align-items:end;gap:8px}.chat-composer textarea{flex:1;min-width:0}
.profile-list{display:grid;gap:8px}.profile-list button{text-align:left;display:flex;flex-direction:column;gap:5px;padding:14px 16px}.conversation-date{font-size:.8rem;color:#a8c3d5}.perception-grid{grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.perception-card{background:#10243a;border:1px solid #34516a;border-radius:15px;padding:15px;min-width:0}.perception-card h3{margin:0 0 8px;color:#72dcd5}.perception-card details{margin-top:12px;color:#b3c7da;overflow-wrap:anywhere}.perception-values{display:flex;gap:6px;margin-top:12px}.perception-values>div{min-width:0;flex:1;background:#091727;padding:8px;border-radius:9px;text-align:center}.perception-values strong,.perception-values small{display:block;overflow-wrap:anywhere}.perception-values strong{font-size:1.15rem;color:#d9fbf6}.metric-detail{color:#9fbcd1;font-size:.85rem}
.health-dot{display:inline-block;vertical-align:middle;width:10px;height:10px;border-radius:50%;background:#91a1b6;margin-right:7px;flex-shrink:0}.health-ok{background:#43d9a4}.health-blocked{background:#ff7184}.health-degraded{background:#eabb62}.health-unknown{background:#91a1b6}.health-pill{display:inline-flex;align-items:center;font-size:.84rem;padding:7px 10px;border-radius:20px}.health-checks{display:grid;gap:9px;margin:15px 0}.health-check{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px;border:1px solid #34516a;border-radius:12px;background:#10243a}.health-check p{margin:5px 0 0;color:#b3c7da;font-size:.9rem}.health-check button{flex-shrink:0;max-width:45%;white-space:normal}.terminal-output{background:#081423;border:1px solid #30485e;border-radius:12px;padding:14px;min-height:25vh;max-height:52vh;overflow:auto;font-family:monospace}.terminal-output strong,.terminal-output small{display:block}.terminal-output strong{color:#64e8df;margin-top:10px}.terminal-output pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#c9deef}.resident-card{border:1px solid #365d70;border-radius:18px;background:linear-gradient(145deg,#112d40,#102036);padding:18px;margin-bottom:16px}.resident-card h3{margin:0;color:#b8fff3}.resident-card .row{margin:10px 0}.resident-symbol{width:52px;height:52px;border:2px solid #56e2d7;border-radius:50%;display:grid;place-items:center;color:#56e2d7;font-size:30px;flex-shrink:0}.resident-mini{border-color:#56aab0;color:#b8fff3}.access-shell{min-height:100vh;display:grid;align-items:center;background:radial-gradient(ellipse at 50% 14%,#1b4350 0%,#10253a 30%,#091727 70%);padding:20px;box-sizing:border-box}.access-card{width:min(100%,460px);box-sizing:border-box;margin:0 auto;padding:28px;border:1px solid #35536d;border-radius:24px;background:#102036;box-shadow:0 18px 60px #050c18a0}.access-brand{text-align:center}.access-brand .logo{width:86px;height:86px}.access-brand h1{letter-spacing:.12em;margin:9px 0}.access-brand small{font-size:.72rem;letter-spacing:.08em;color:#9ebdce}.access-identity{margin:22px 0 15px;color:#b3dcd9;font-size:.83rem;display:flex;align-items:center;gap:3px}.access-card h2{font-size:1.55rem;margin:10px 0}.access-account{border:1px solid #36516b;border-radius:13px;background:#0c192a;padding:13px;display:flex;flex-direction:column;gap:5px;overflow-wrap:anywhere}.access-account small,.access-footnote{color:#9ebdce}.access-primary,.access-secondary{width:100%;margin:8px 0}.access-card details{margin:18px 0 12px}.access-footnote{display:block;line-height:1.5;font-size:.78rem}.profile-meter{width:100%;accent-color:#45cfc3;height:14px}.module-state{border-left:3px solid #4fa8b2;padding:10px 14px;margin:8px 0;background:#152a40;border-radius:8px}.module-state small{display:block;color:#adc5d7}
.bodega-shell{display:grid;gap:16px}.bodega-heading{display:flex;align-items:start;justify-content:space-between;gap:12px;flex-wrap:wrap}.bodega-heading h2{margin:5px 0}.bodega-heading p{margin:5px 0;color:#b3c7da}.bodega-heading small{letter-spacing:.13em;color:#72dcd5}.bodega-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.bodega-stats article{padding:12px 8px;background:#0b1b2b;border:1px solid #34516a;border-radius:12px;min-width:0}.bodega-stats small,.bodega-stats strong{display:block;overflow-wrap:anywhere}.bodega-stats small{font-size:.78rem;color:#a8c3d5}.bodega-stats strong{font-size:1.55rem;color:#d9fbf6;margin-top:5px}.bodega-state{font-size:.85rem;margin:0}.bodega-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.bodega-tabs button{padding:10px 5px;white-space:normal}.bodega-tabs button[aria-pressed=true]{background:#1c505b;border-color:#72dcd5;color:#e7fffb}.bodega-search{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.bodega-search input{flex:1;min-width:140px;padding:12px;background:#0a1728;color:#edf8ff;border:1px solid #36516b;border-radius:10px}.bodega-settings,.chat-memory{padding:10px;border:1px solid #34516a;border-radius:10px;color:#b3c7da;font-size:.85rem}.chat-memory-toggle{display:flex;align-items:center;gap:10px;margin-top:10px}.chat-memory-toggle input{width:auto;flex-shrink:0}.bodega-list button{background:#10243a;border:1px solid #34516a;overflow-wrap:anywhere}
@media(max-width:520px){.chat-bubble{max-width:95%}.chat-composer{flex-wrap:wrap}.chat-composer button{width:100%}}
""")
PY
echo "LOCAL_PROFILE_UI_GENERATED"

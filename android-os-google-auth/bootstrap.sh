#!/usr/bin/env bash
set -euo pipefail
# Run from android-native after the profile bootstrap. Never modify the production
# workflow until the identity-enabled candidate is certified.
: "${TRIADE_GOOGLE_CONFIG:?Path to the official Wataboo google-services.json is required}"
test -f "$TRIADE_GOOGLE_CONFIG"
: "${TRIADE_ADMIN_EMAIL:?Authorized administrator email required}"
python3 - <<'PY'
import hashlib,os,re
from pathlib import Path
email=os.environ["TRIADE_ADMIN_EMAIL"].strip().casefold()
assert re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email), "Invalid administrator email"
digest=hashlib.sha256(email.encode()).hexdigest()
p=Path("app/src/main/res/values/triade_admin.xml")
p.parent.mkdir(parents=True,exist_ok=True)
p.write_text('<resources><string name="triade_admin_hash" translatable="false">'+digest+'</string></resources>')
PY
python3 - "$TRIADE_GOOGLE_CONFIG" <<'PY'
import json,sys
from pathlib import Path
data=json.loads(Path(sys.argv[1]).read_text())
clients=[c for c in data["client"] if c["client_info"]["android_client_info"]["package_name"]=="co.wataboo.triade"]
assert len(clients)==1, "Wrong or ambiguous Android package"
client=clients[0]
assert data["project_info"]["project_id"]=="triadeos-b1df1", "Wrong Wataboo Firebase project"
assert any(o.get("client_type")==3 and o.get("client_id","").endswith(".apps.googleusercontent.com") for o in client.get("oauth_client",[])), "Web OAuth client missing"
assert any(o.get("client_type")==1 and o.get("android_info",{}).get("certificate_hash","").lower()=="44570885d15915cdfb5e0ab3202c4b43b76281e9" for o in client.get("oauth_client",[])), "Permanent signing certificate not registered"
PY
cp "$TRIADE_GOOGLE_CONFIG" app/google-services.json
mkdir -p app/src/main/java/co/wataboo/triade/auth
cp ../android-os-google-auth/GoogleIdentity.java app/src/main/java/co/wataboo/triade/auth/
cp ../android-os-google-auth/google_profiles.py app/src/main/python/
cp ../android-os-google-auth/Monitor.java app/src/main/java/co/wataboo/triade/Monitor.java
cp ../android-os-google-auth/ResidentChatRoute.java app/src/main/java/co/wataboo/triade/ResidentChatRoute.java
cp ../android-os-full/ResidentRust.java app/src/main/java/co/wataboo/triade/ResidentRust.java
cp ../android-os-google-auth/ResidentOverlay.java app/src/main/java/co/wataboo/triade/ResidentOverlay.java
cp ../android-os-google-auth/HardwareAudit.java app/src/main/java/co/wataboo/triade/HardwareAudit.java
cp ../android-os-google-auth/DocumentInbox.java app/src/main/java/co/wataboo/triade/DocumentInbox.java
# Rust diagnostic bridge exists only on this experimental convergence line.
mkdir -p app/src/main/java/co/wataboo/triade/rustcore
cp ../rust-core/android/co/wataboo/triade/rustcore/NativeCore.java app/src/main/java/co/wataboo/triade/rustcore/
cp ../android-os-full/RustObservation.java ../android-os-full/PrivateOntology.java app/src/main/java/co/wataboo/triade/rustcore/
python3 - <<'PY'
from pathlib import Path
def edit(p, replacements):
    p=Path(p)
    s=p.read_text()
    for old,new in replacements:
        assert s.count(old)==1,(str(p),old[:100])
        s=s.replace(old,new,1)
    p.write_text(s)
p=Path("build.gradle")
s=p.read_text()
assert s.count("plugins {")==1
p.write_text(s.replace("plugins {","plugins {\n id 'com.google.gms.google-services' version '4.4.4' apply false\n",1))
edit("app/build.gradle",[
    ("plugins {","plugins {\n id 'com.google.gms.google-services'\n"),
])
with Path("app/build.gradle").open("a") as f:
    f.write("""
dependencies {
 implementation platform('com.google.firebase:firebase-bom:35.2.0')
 implementation 'com.google.firebase:firebase-auth'
 implementation 'androidx.credentials:credentials:1.3.0'
 implementation 'androidx.credentials:credentials-play-services-auth:1.3.0'
 implementation 'com.google.android.libraries.identity.googleid:googleid:1.1.1'
}
""")
with Path("gradle.properties").open("a") as f:
    f.write("\nandroid.useAndroidX=true\n")
edit("app/src/main/AndroidManifest.xml",[
    (' <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>',' <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>\n <uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW"/>'),
])
vault=Path("app/src/main/java/co/wataboo/triade/SessionVault.java")
v=vault.read_text().replace("class SessionVault","class AdminSessionVault").replace("triade.session.v1","triade.admin.continuity.v1").replace('"secure_session"','"secure_admin_continuity"')
vault.with_name("AdminSessionVault.java").write_text(v)
edit("app/src/main/java/co/wataboo/triade/MainActivity.java",[
    (' private volatile boolean localBusy=false;', ''' private volatile boolean localBusy=false;
 private final co.wataboo.triade.auth.GoogleIdentity googleIdentity=new co.wataboo.triade.auth.GoogleIdentity();

 private void residentPreview(){
  runOnUiThread(()->{
   if(closed||isFinishing()||isDestroyed()||!ResidentOverlay.appVisible||localToken.isEmpty()||localBusy||modelBusy.get()||ontologyBusy.get())return;
   String session=localToken;
   android.widget.EditText field=new android.widget.EditText(MainActivity.this);
   field.setSingleLine(true);
   field.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(256)});
   field.setHint("¿cuadrado es un tipo de cuadrilatero?");
   new AlertDialog.Builder(MainActivity.this).setTitle("Central simbólica · consulta local")
    .setMessage("Consulta de solo lectura del currículo residente. No se guarda en conversaciones ni se envía a modelos. Usa una pregunta explícita de tipo o instancia.")
    .setView(field).setNegativeButton("Cancelar",null).setPositiveButton("Consultar",(dialog,which)->{
     String question=field.getText().toString().trim();
     field.setText("");
     if(!Monitor.requestPreview(session,question,()->!closed&&ResidentOverlay.appVisible&&session.equals(localToken)&&!localBusy&&!modelBusy.get()&&!ontologyBusy.get()))
      reply("notice",error("Consulta no admitida; revisa el supervisor, los recursos y la longitud."));
    }).show();
  });
 }
 private void residentFormation(int id){
  runOnUiThread(()->{
   if(closed||isFinishing()||isDestroyed()||!ResidentOverlay.appVisible||localToken.isEmpty()||localBusy||modelBusy.get()||ontologyBusy.get())return;
   String session=localToken;
   new AlertDialog.Builder(MainActivity.this).setTitle("Formación residente")
    .setMessage((id==1?"Geometría":"Números")+". Una lección revisada en el núcleo Rust. No utiliza conversaciones ni modelos. Requiere alimentación externa y recursos suficientes.")
    .setNegativeButton("Cancelar",null).setPositiveButton("Autorizar una lección",(dialog,which)->{
     if(!Monitor.requestFormation(session,id,()->!closed&&ResidentOverlay.appVisible&&session.equals(localToken)&&!localBusy&&!modelBusy.get()&&!ontologyBusy.get()))
      reply("notice",error("Supervisor no disponible o formación ocupada."));
    }).show();
  });
 }
 private volatile String ontologyNotice="";
 private final java.util.concurrent.atomic.AtomicBoolean ontologyBusy=new java.util.concurrent.atomic.AtomicBoolean();
 private void ontologyLab(int op){
  runOnUiThread(()->{
   if(closed||isFinishing()||isDestroyed()||!ResidentOverlay.appVisible||localToken.isEmpty()||localBusy||modelBusy.get()||ontologyBusy.get())return;
   String session=localToken;
   new AlertDialog.Builder(MainActivity.this).setTitle("Laboratorio ontológico privado")
    .setMessage(op==2?"Revocar la lección sintética conservando su registro.":op>=3?"Consultar la lección mediante Central simbólica, sin llamadas a Qwen.":"Ejecutar o consultar una lección sintética aislada. No se leen conversaciones ni se modifican los modelos.")
    .setNegativeButton("Cancelar",null).setPositiveButton("Autorizar",(dialog,which)->{
     if(closed||!ResidentOverlay.appVisible||!session.equals(localToken)||localBusy||modelBusy.get()||!ontologyBusy.compareAndSet(false,true))return;
     ontologyNotice="Consultando laboratorio";
     io.execute(()->{
      Monitor.profileLock.lock();
      try{
       if(closed||!ResidentOverlay.appVisible||!session.equals(localToken))return;
       android.app.ActivityManager.MemoryInfo mem=new android.app.ActivityManager.MemoryInfo();
       getSystemService(android.app.ActivityManager.class).getMemoryInfo(mem);
       android.os.PowerManager pm=getSystemService(android.os.PowerManager.class);
       if(mem.lowMemory||mem.availMem<1536L*1048576||android.os.Build.VERSION.SDK_INT<29||pm.getCurrentThermalStatus()!=android.os.PowerManager.THERMAL_STATUS_NONE||pm.isPowerSaveMode()||getFilesDir().getUsableSpace()<2L*1073741824){ontologyNotice="Recursos insuficientes";return;}
       if(!session.equals(localToken)||closed||!ResidentOverlay.appVisible)return;
       int code=co.wataboo.triade.rustcore.PrivateOntology.run(MainActivity.this,op,true);
       if(session.equals(localToken)&&!closed)ontologyNotice=code==11?"Central: relación sintética respaldada por dos evidencias; 0 llamadas al modelo":code==10?"Central: relación desconocida; no se afirma que sea falsa":code==15?"Central: conocimiento no disponible; consulta aplazada":code==3?"Lección experimental recuperada: 3/3, transferencia verificada":code==4?"Lección revocada; registro conservado":code==0?"Sin lección":code==1?"Lección incompleta":"Laboratorio bloqueado";
      }catch(Exception|LinkageError e){if(session.equals(localToken)&&!closed)ontologyNotice="Laboratorio bloqueado";}
      finally{Monitor.profileLock.unlock();ontologyBusy.set(false);}
     });
    }).show();
  });
 }
 private final java.util.concurrent.atomic.AtomicBoolean modelBusy=new java.util.concurrent.atomic.AtomicBoolean();
 private volatile boolean modelCancelled=true;
 private volatile String modelNotice="";
 private void requestModel(String id){
  if(!"qwen".equals(id)&&!"nomic".equals(id))return;
  runOnUiThread(()->{
   if(closed||isFinishing()||isDestroyed()||!ResidentOverlay.appVisible||localToken.isEmpty()||localBusy||modelBusy.get())return;
   String session=localToken;
   String name="qwen".equals(id)?"Qwen (491,40 MB)":"Nomic (344,12 MB)";
   new AlertDialog.Builder(MainActivity.this).setTitle("Adquirir modelo neuronal")
    .setMessage(name+". Se reutiliza el archivo verificado si existe. Si falta, se adquiere mediante una red no medida y con recursos suficientes. No activa inferencia.")
    .setNegativeButton("Cancelar",null).setPositiveButton("Autorizar",(dialog,which)->{
     if(closed||!ResidentOverlay.appVisible||localBusy||!session.equals(localToken)||!modelBusy.compareAndSet(false,true))return;
     modelCancelled=false;modelNotice="Comprobando Bodega";
     new Thread(()->{
      try{
       String result=co.wataboo.triade.standalone.ModelAcquisition.acquire(getApplicationContext(),id,true,
        ()->modelCancelled||closed||!ResidentOverlay.appVisible||!session.equals(localToken));
       modelNotice="Modelo verificado: "+result;
      }catch(Exception|LinkageError e){modelNotice="Adquisición aplazada: "+co.wataboo.triade.standalone.ModelAcquisition.diagnosticReason()+". Puedes reanudarla o importar un GGUF local.";}
      finally{modelBusy.set(false);}
     },"triade-model-acquisition").start();
    }).show();
  });
 }

 private static final int MODEL_PICK=4312;
 private String modelPickerToken="",modelPickerId="";
 private void selectModel(String id){
  if(!"qwen".equals(id)&&!"nomic".equals(id))return;
  runOnUiThread(()->{
   if(closed||localToken.isEmpty()||localBusy||modelBusy.get()||!modelPickerToken.isEmpty()||!ResidentOverlay.appVisible)return;
   modelPickerToken=localToken;modelPickerId=id;
   try{
    Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
    startActivityForResult(intent,MODEL_PICK);
   }catch(RuntimeException e){modelPickerToken="";modelPickerId="";modelNotice="Selector de modelos no disponible";}
  });
 }
 private void acceptModel(int resultCode,Intent data){
  String session=modelPickerToken,id=modelPickerId;modelPickerToken="";modelPickerId="";
  if(resultCode!=RESULT_OK||data==null||data.getData()==null)return;
  if(session.isEmpty()||!session.equals(localToken)||closed||localBusy||!modelBusy.compareAndSet(false,true))return;
  Uri uri=data.getData();
  modelCancelled=false;modelNotice="Importando y verificando "+id+"…";
  new Thread(()->{
   boolean locked=false;
   try{
    locked=Monitor.profileLock.tryLock();
    if(!locked){modelNotice="Importación aplazada: perfil ocupado. Reintenta.";return;}
    String result=co.wataboo.triade.standalone.ModelAcquisition.importLocal(getApplicationContext(),id,uri,
     ()->modelCancelled||closed||!session.equals(localToken));
    modelNotice="Modelo local verificado: "+id+" · "+result;
   }catch(Exception|LinkageError e){
    String reason=e.getMessage();
    if(reason==null||!java.util.Arrays.asList("cancelled","integrity","invalid_length","disk_reserve","download_busy","acquisition_busy","source_unavailable","authorization_required").contains(reason))reason="archivo inaccesible o error de almacenamiento";
    modelNotice="Importación bloqueada: "+reason;
   }finally{if(locked)Monitor.profileLock.unlock();modelBusy.set(false);}
  },"triade-model-import").start();
 }
 private static final int DOCUMENT_PICK=4311;
 private String documentPickerToken="";
 private volatile String documentNotice="";
 private void selectDocument(){
  runOnUiThread(()->{
   if(closed||localToken.isEmpty()||localBusy||!documentPickerToken.isEmpty())return;
   documentPickerToken=localToken;
   try{
    Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
    startActivityForResult(intent,DOCUMENT_PICK);
   }catch(RuntimeException e){documentPickerToken="";documentNotice="Selector no disponible";}
  });
 }
 @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
  super.onActivityResult(requestCode,resultCode,data);
  if(requestCode==MODEL_PICK){acceptModel(resultCode,data);return;}
  if(requestCode!=DOCUMENT_PICK)return;
  String session=documentPickerToken;documentPickerToken="";
  if(resultCode!=RESULT_OK||data==null||data.getData()==null)return;
  if(session.isEmpty()||!session.equals(localToken)||closed){documentNotice="Importación cancelada: sesión no válida";return;}
  Uri uri=data.getData();
  io.execute(()->{
   if(closed||!session.equals(localToken))return;
   localBusy=true;documentNotice="Importando documento seleccionado";
   try{JSONObject info=DocumentInbox.importOne(MainActivity.this,uri);documentNotice="Documento guardado localmente ("+info.optLong("bytes")+" bytes)";}
   catch(Exception e){documentNotice="Importación bloqueada: archivo inaccesible, límite de tamaño o almacenamiento";}
   finally{localBusy=false;}
  });
 }
 private void removeDocument(String id){
  runOnUiThread(()->{
   if(localToken.isEmpty()||closed||localBusy)return;
   String session=localToken;
   new AlertDialog.Builder(MainActivity.this).setTitle("Retirar copia de Tríade")
    .setMessage("Se elimina únicamente la copia privada importada. El documento original no se modifica.")
    .setNegativeButton("Cancelar",null).setPositiveButton("Retirar",(d,w)->io.execute(()->{
     if(closed||!session.equals(localToken))return;
     localBusy=true;
     try{documentNotice=DocumentInbox.remove(MainActivity.this,id)?"Copia retirada":"No se pudo retirar la copia";}
     catch(Exception e){documentNotice="No se pudo retirar la copia";}
     finally{localBusy=false;}
    })).show();
  });
 }
 private String profileRoot(){return new java.io.File(getFilesDir(),"local-profiles-v1").getAbsolutePath();}
 private String googleProject(){return com.google.firebase.FirebaseApp.getInstance().getOptions().getProjectId();}
 private String adminHash(){return getString(R.string.triade_admin_hash);}
 private boolean isAuthorizedAdmin(String email){
  try{
   byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(email.trim().toLowerCase(java.util.Locale.ROOT).getBytes(java.nio.charset.StandardCharsets.UTF_8));
   StringBuilder hex=new StringBuilder();for(byte b:hash)hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
   return java.security.MessageDigest.isEqual(hex.toString().getBytes(java.nio.charset.StandardCharsets.US_ASCII),adminHash().getBytes(java.nio.charset.StandardCharsets.US_ASCII));
  }catch(Exception e){return false;}
 }
 private void startLocalSupervisor(){
  runOnUiThread(()->{try{
   if(closed||isFinishing()||isDestroyed()||localToken.isEmpty()||!Monitor.automaticWorkAllowed(this))return;
   Monitor.authorizeBodega(localToken);
   Monitor.setRequested(this,true);
   startForegroundService(new Intent(this,Monitor.class));
  }catch(RuntimeException e){Monitor.setRequested(this,false);reply("notice",error("Android no permitió iniciar el supervisor"));}});
 }
 private void rememberAdmin() throws Exception {
  String raw=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("remember_admin_json",profileRoot(),localToken,googleProject(),adminHash()).toString();
  AdminSessionVault.save(this,new JSONObject(raw));
  startLocalSupervisor();
 }
 private void restoreAdmin(){
  localBusy=true;
  io.execute(()->{try{
   JSONObject saved=AdminSessionVault.load(this);
   if(saved==null){ResidentOverlay.setRequested(this,false);Monitor.setRequested(this,false);stopService(new Intent(this,Monitor.class));return;}
   if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(getApplicationContext()));
   String raw=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("resume_admin_json",profileRoot(),saved.getString("ticket"),googleProject(),adminHash()).toString();
   JSONObject out=new JSONObject(raw);
   if(!closed){localToken=out.getString("token");localUser=out.getString("user");startLocalSupervisor();}
  }catch(Exception|LinkageError e){AdminSessionVault.clear(this);ResidentOverlay.setRequested(this,false);Monitor.setRequested(this,false);stopService(new Intent(this,Monitor.class));}
  finally{localBusy=false;}});
 }
 private void beginGoogleLogin(){
  if(localBusy||!localToken.isEmpty())return;
  localBusy=true;
  googleIdentity.signIn(this,getString(R.string.default_web_client_id),new co.wataboo.triade.auth.GoogleIdentity.Callback(){
   public void failed(String reason){
    localBusy=false;reply("notice",error("Google: "+reason));
   }
   public void verified(String project,String uid,String sub,String email){
    if(closed||isFinishing()||isDestroyed()){localBusy=false;return;}
    if(!isAuthorizedAdmin(email)){localBusy=false;reply("notice",error("Esta cuenta de Google no está autorizada para Tríade."));return;}
    io.execute(()->{try{
     if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(getApplicationContext()));
     String raw=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("revalidate_admin_json",profileRoot(),project,uid,sub,email,adminHash()).toString();
     JSONObject out=new JSONObject(raw);
     if(closed){localBusy=false;return;}
     if(out.optBoolean("registered")){
      localToken=out.getString("token");localUser=out.getString("user");
      try{rememberAdmin();}catch(Exception e){reply("notice",error("Sesión válida; no se pudo guardar la continuidad."));}
      localBusy=false;
     }else runOnUiThread(()->enrollAdmin(project,uid,sub,email));
    }catch(Exception|LinkageError e){localBusy=false;reply("notice",error("No se pudo revalidar la identidad"));}
    });
   }
  });
 }
 private void enrollAdmin(String project,String uid,String sub,String email){
    if(closed||isFinishing()||isDestroyed()){localBusy=false;return;}
    android.widget.LinearLayout content=new android.widget.LinearLayout(MainActivity.this);
    content.setOrientation(android.widget.LinearLayout.VERTICAL);
    android.widget.TextView label=new android.widget.TextView(MainActivity.this);
    label.setText("Cuenta verificada: "+email+"\\nCrea o restablece una clave LOCAL de mínimo 10 caracteres. No escribas tu contraseña de Google.");
    content.addView(label);
    android.widget.EditText pass=new android.widget.EditText(MainActivity.this);
    pass.setInputType(129);pass.setHint("Clave local");content.addView(pass);
    android.widget.EditText confirmation=new android.widget.EditText(MainActivity.this);
    confirmation.setInputType(129);confirmation.setHint("Repite clave local");content.addView(confirmation);
    android.app.AlertDialog dialog=new android.app.AlertDialog.Builder(MainActivity.this)
      .setTitle("Acceso sin conexión").setView(content).setNegativeButton("Cancelar",(d,w)->{localBusy=false;})
      .setPositiveButton("Registrar",null).create();
    dialog.setOnCancelListener(d->localBusy=false);
    dialog.setOnShowListener(d->dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
     String secret=pass.getText().toString();
     if(secret.length()<10||secret.length()>128||!secret.equals(confirmation.getText().toString())){
      pass.setError("Usa 10 a 128 caracteres y confirma la misma clave");return;
     }
     pass.setText("");confirmation.setText("");dialog.dismiss();
     io.execute(()->{try{
      if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(getApplicationContext()));
      String raw=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("enroll_admin_json",profileRoot(),project,uid,sub,email,secret,adminHash()).toString();
      JSONObject out=new JSONObject(raw);
      if(!closed){localToken=out.getString("token");localUser=out.getString("user");
       try{rememberAdmin();}catch(Exception e){reply("notice",error("Sesión válida; no se pudo guardar la continuidad."));}}
     }catch(Exception|LinkageError e){reply("notice",error("Registro local no completado"));}
     finally{localBusy=false;}});
    }));
    dialog.show();
 }'''),
    ('  stopService(new Intent(this,Monitor.class));\n  try { Updates.schedule', '  restoreAdmin();\n  try { Updates.schedule'),
    (' @Override protected void onResume(){super.onResume();if(device!=null)device.resume();}', ''' @Override protected void onResume(){super.onResume();ResidentOverlay.appVisible=true;if(device!=null)device.resume();if(!localToken.isEmpty()&&(!Monitor.running||!Monitor.requested(this)))startLocalSupervisor();}
 @Override protected void onStop(){modelCancelled=true;ResidentOverlay.appVisible=false;if(!ResidentOverlay.requested(this)&&Monitor.requested(this)){Monitor.setRequested(this,false);stopService(new Intent(this,Monitor.class));}super.onStop();}
 @Override public void onBackPressed(){
  if(ResidentOverlay.requested(this)&&Monitor.running&&Settings.canDrawOverlays(this)){moveTaskToBack(true);return;}
  super.onBackPressed();
 }'''),
    ('    j.put("localUser",localUser);','    android.content.pm.PackageManager inventoryPm=getPackageManager();JSONObject hardware=new JSONObject();hardware.put("vulkan",inventoryPm.hasSystemFeature("android.hardware.vulkan.version"));hardware.put("camera",inventoryPm.hasSystemFeature("android.hardware.camera.any"));hardware.put("microphone",inventoryPm.hasSystemFeature("android.hardware.microphone"));hardware.put("bluetooth",inventoryPm.hasSystemFeature("android.hardware.bluetooth"));hardware.put("usbHost",inventoryPm.hasSystemFeature("android.hardware.usb.host"));hardware.put("location",inventoryPm.hasSystemFeature("android.hardware.location"));hardware.put("soc",Build.VERSION.SDK_INT>=31?Build.SOC_MODEL:Build.HARDWARE);j.put("hardwareInventory",hardware);\n    j.put("localUser",localUser);'),
    ('    j.put("localUser",localUser);','    j.put("previewBusy",Monitor.previewBusy(localToken));j.put("previewNotice",Monitor.previewState(localToken));j.put("formationBusy",Monitor.formationBusy(localToken));j.put("formationNotice",Monitor.formationState(localToken));j.put("ontologyBusy",ontologyBusy.get());j.put("ontologyNotice",localToken.isEmpty()?"":ontologyNotice);j.put("modelAcquisitionBusy",modelBusy.get());j.put("modelAcquisitionNotice",localToken.isEmpty()?"":modelNotice);j.put("residentRequested",ResidentOverlay.requested(MainActivity.this));j.put("overlayGranted",Settings.canDrawOverlays(MainActivity.this));j.put("overlayAttached",ResidentOverlay.attached);\n    j.put("localUser",localUser);'),
    ('   if(localToken.isEmpty())return;\n   if(!java.util.Arrays.asList', '''   if("googleSignIn".equals(action)){runOnUiThread(()->beginGoogleLogin());return;}
   if(localToken.isEmpty()&&!java.util.Arrays.asList("updateCheck","updateInstall","installer").contains(action))return;
   if("residentPreview".equals(action)){residentPreview();return;}
   if("residentTeach:geometry".equals(action)){residentFormation(1);return;}
   if("residentTeach:numbers".equals(action)){residentFormation(2);return;}
   if("ontologyLab:verify".equals(action)){ontologyLab(0);return;}
   if("ontologyLab:advance".equals(action)){ontologyLab(1);return;}
   if("ontologyLab:revoke".equals(action)){ontologyLab(2);return;}
   if("ontologyLab:query".equals(action)){ontologyLab(3);return;}
   if("ontologyLab:control".equals(action)){ontologyLab(4);return;}
   if("modelImport:qwen".equals(action)){selectModel("qwen");return;}
   if("modelImport:nomic".equals(action)){selectModel("nomic");return;}
   if("modelAcquire:qwen".equals(action)){requestModel("qwen");return;}
   if("modelAcquire:nomic".equals(action)){requestModel("nomic");return;}
   if("modelAcquire:cancel".equals(action)){modelCancelled=true;return;}
   if("documentPick".equals(action)){selectDocument();return;}
   if(action.startsWith("documentRemove:")){String id=action.substring(15);if(id.matches("[a-f0-9-]{36}"))removeDocument(id);return;}
   if("androidSettings".equals(action)){
    settings(new Intent(Settings.ACTION_SETTINGS));return;
   }
   if("defaultAppsSettings".equals(action)){
    settings(new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS));return;
   }
   if("residentPermission".equals(action)){
    settings(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName())));return;
   }
   if("residentEnable".equals(action)){
    ResidentOverlay.setRequested(MainActivity.this,true);startLocalSupervisor();return;
   }
   if("residentDisable".equals(action)){ResidentOverlay.setRequested(MainActivity.this,false);return;}
   if("minimize".equals(action)){runOnUiThread(()->moveTaskToBack(true));return;}
   if("supervisorStart".equals(action)){startLocalSupervisor();return;}
   if("supervisorStop".equals(action)){ResidentOverlay.setRequested(MainActivity.this,false);Monitor.setRequested(MainActivity.this,false);stopService(new Intent(MainActivity.this,Monitor.class));return;}
   if(!java.util.Arrays.asList'''),
    ('"localLogin","localRegister","localLogout","localList","localNew","localHistory","localSend","localStatus","localDiagnostic").contains(op)', '"localGoogleProfiles","localOffline","localLogout","localList","localNew","localHistory","localSend","localStatus","localDiagnostic").contains(op)'),
    ('    String result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();', '''    String result;
    if("localGoogleProfiles".equals(op)){
     result=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("list_admin_json",root,googleProject(),adminHash()).toString();
    }else if("localOffline".equals(op)){
     if(!localToken.isEmpty())throw new SecurityException("Sign out first");
     JSONObject args=new JSONObject(raw);
     result=com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("unlock_admin_json",root,googleProject(),args.getString("owner"),args.getString("password"),adminHash()).toString();
    }else{
     result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();
    }'''),
])
edit("app/src/main/java/co/wataboo/triade/MainActivity.java",[
    ('    if("localStatus".equals(op)){', '''    if("localDiagnostic".equals(op)&&"lab.graphics".equals(new JSONObject(raw).optString("command"))){
     output=HardwareAudit.graphicsProbe();
    }
    if("localStatus".equals(op)){
     try{output.put("hardware",HardwareAudit.snapshot(MainActivity.this));}catch(Exception e){output.put("hardware_error",e.getClass().getSimpleName());}
     try{output.put("documents",DocumentInbox.list(MainActivity.this));}catch(Exception e){output.put("documents_error",e.getClass().getSimpleName());}
     output.put("documentNotice",documentNotice);'''),
    ('    if("localLogout".equals(op)&&output.optBoolean("ok")){localToken="";localUser="";}', '''    if("localOffline".equals(op)&&output.has("user")){
     try{rememberAdmin();}catch(Exception e){reply("notice",error("Sesión válida; no se pudo guardar la continuidad."));}
    }
    if("localLogout".equals(op)&&output.optBoolean("ok")){AdminSessionVault.clear(MainActivity.this);ResidentOverlay.setRequested(MainActivity.this,false);Monitor.setRequested(MainActivity.this,false);stopService(new Intent(MainActivity.this,Monitor.class));localToken="";localUser="";}'''),
    ('    }else{\n     result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();', '''    }else{
     if("localLogout".equals(op)){
      com.chaquo.python.Python.getInstance().getModule("google_profiles").callAttr("revoke_admin_json",root,localToken);
      AdminSessionVault.clear(MainActivity.this);
     }
     result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();'''),
])
# Serialize foreground profile requests against resident embeddings.
edit("app/src/main/java/co/wataboo/triade/MainActivity.java",[
    ('   io.execute(()->{localBusy=true;try{', '''   if("localLogout".equals(op)){modelCancelled=true;modelNotice="";ontologyNotice="";Monitor.revokeBodega();}
   io.execute(()->{localBusy=true;Monitor.profileLock.lock();try{'''),
    ('   finally{localBusy=false;}});\n  }\n  private void legacyCall', '   finally{Monitor.profileLock.unlock();localBusy=false;}});\n  }\n  private void legacyCall'),
])
edit("app/src/main/java/co/wataboo/triade/MainActivity.java",[
    ('     result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport).toString();', '''     final String routeSession=localToken;
     ResidentChatRoute route="localSend".equals(op)&&!routeSession.isEmpty()?new ResidentChatRoute(routeSession,()->!closed&&ResidentOverlay.appVisible&&routeSession.equals(localToken)&&!modelBusy.get()&&!ontologyBusy.get()):null;
     result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport,route).toString();'''),
])
p=Path("ui.jsx")
s=p.read_text()
a=s.index(" if(!s.localAuthenticated)return ")
b=s.index("\n return <main><header>",a)
s=s[:a]+''' if(!s.localAuthenticated)return <GoogleAccess state={s} request={request} note={note} busy={busy}/>;'''+s[b:]
s=s.replace("function App(){",'''function GoogleAccess({state,request,note,busy}){
 const [profiles,SetProfiles]=useState([]),[owner,SetOwner]=useState(''),[key,SetKey]=useState(''),[error,SetError]=useState('');
 useEffect(()=>{request('localGoogleProfiles').then(r=>{if(r.profiles){SetProfiles(r.profiles);SetOwner(r.profiles[0]?.owner||'')}});const listener=e=>SetError(e.detail?.error||'');window.addEventListener('native-notice',listener);return()=>window.removeEventListener('native-notice',listener)},[]);
 const registered=profiles.length>0;
 const selected=profiles.find(p=>p.owner===owner);
 return <main className="access-shell"><section className="profile-login access-card"><div className="access-brand"><Logo/><h1>TRÍADE Ω</h1><small>AGENCIA DIGITAL WATABOO · INSTANCIA PERSONAL</small></div>
 <div className="access-identity"><span className="health-dot health-unknown"/><strong>{state.localBusy&&!registered?'Comprobando acceso':registered?'Identidad Google vinculada':'Activación inicial'}</strong></div>
 <h2>{registered?'Bienvenido de nuevo':'Tu instancia comienza aquí'}</h2>
 <p>{registered?'Tu registro y conversaciones siguen en este dispositivo. Desbloquea con tu clave local; no necesitas registrarte otra vez.':'Verifica la cuenta administradora con Google. Después podrás usar Tríade sin Internet.'}</p>
 {registered&&<><div className="access-account"><strong>{selected?.email||'Cuenta administradora'}</strong><small>{selected?.validated_at?'Validada el '+new Date(selected.validated_at*1000).toLocaleDateString('es-CO'):'Validación previa guardada'}</small></div>
 {profiles.length>1&&<label>Cuenta<select value={owner} onChange={e=>SetOwner(e.target.value)}>{profiles.map(p=><option key={p.owner} value={p.owner}>{p.email}</option>)}</select></label>}
 <label>Clave local<input aria-label="Clave local" type="password" placeholder="Tu clave de Tríade" value={key} onChange={e=>SetKey(e.target.value)} autoComplete="off" maxLength={128}/></label>
 <button className="primary access-primary" disabled={busy||state.localBusy||key.length<10} onClick={async()=>{await request('localOffline',{owner,password:key});SetKey('')}}>Desbloquear Tríade</button><small>Funciona con o sin conexión a Internet.</small></>}
 <button className={registered?'access-secondary':'primary access-primary'} disabled={busy||state.localBusy} onClick={()=>{SetError('');action('googleSignIn')}}>{registered?'Verificar de nuevo con Google':'Continuar con Google'}</button>
 {(note||error)&&<p className="notice" role="status">{note||error}</p>}
 <details><summary>Actualización y recuperación</summary><p>{state.update?.version||'—'} · {state.update?.status||'Sin comprobación'}</p>{state.update?.progress?.total>0&&<progress max={state.update.progress.total} value={state.update.progress.received}/>}<div className="row"><button disabled={state.update?.busy} onClick={()=>action('updateCheck')}>Buscar actualización</button><button disabled={!state.update?.ready||state.update?.busy} onClick={()=>action('updateInstall')}>Instalar</button></div></details>
 <small className="access-footnote">Cerrar la ventana no elimina tu identidad. La sesión recordada se protege con Android Keystore. Revalidación Google cada 30 días. No se leen tus correos.</small>
 </section></main>
}
function App(){''',1)
p.write_text(s)
PY
echo GOOGLE_PROFILE_INTEGRATION_GENERATED

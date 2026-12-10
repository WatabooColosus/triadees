"""Opt-in exact Android lab patch: expose readiness in the existing Monitor."""

from pathlib import Path

path = Path("app/src/main/java/co/wataboo/triade/Monitor.java")
source = path.read_text()


def edit(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError("unexpected Monitor source: " + old[:100])
    source = source.replace(old, new, 1)


edit(
    " private long lastWorkerAttempt=-60000L;",
    """ private long lastWorkerAttempt=-60000L;
 private long lastEducationObservation=-60000L;
 private JSONObject educationObservation=new JSONObject();""",
)
edit(
    "  observationsEpoch=epoch;",
    """  educationObservation=new JSONObject(paused.toString());
  lastEducationObservation=-60000L;
  observationsEpoch=epoch;""",
)
edit(
    "  public long elapsedMillis(){return SystemClock.elapsedRealtime();}\n  // Only publish fixed technical observation",
    """  public long elapsedMillis(){return SystemClock.elapsedRealtime();}
  public boolean modelPresent(){
   if(!allowed()||foregroundPending())return false;
   java.io.File f=new java.io.File(service.getFilesDir(),"models/qwen.gguf");
   return !java.nio.file.Files.isSymbolicLink(f.toPath())&&f.isFile()&&f.length()==491400032L;
  }
  public String restLedgerPath()throws Exception{
   if(!allowed()||foregroundPending())throw new SecurityException("education observation authority");
   return ResidentChatRoute.metabolicLedgerPath(service.getFilesDir());
  }
  // Only publish fixed technical observation""",
)
edit(
    '   String path=new java.io.File(getFilesDir(),"resident-metabolism-v1/runner-rest.json").getAbsolutePath();',
    "   String path=ResidentChatRoute.metabolicLedgerPath(getFilesDir());",
)
edit(
    " private JSONObject governorDecision(JSONObject reading)throws JSONException{",
    """ private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{
  JSONObject base=new JSONObject().put("scope","resident_education_readiness")
   .put("model_calls",0).put("execution_authorized",false).put("production",false);
  if(!tryResidentProfileTurn())return base.put("status","PAUSED").put("reason","interactive_priority");
  try{
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending()||!automaticWorkAllowed(this))
    return base.put("status","PAUSED").put("reason","authorization_or_foreground");
   java.io.File root=new java.io.File(getFilesDir().getCanonicalFile(),"pv33-education-v1");
   if(java.nio.file.Files.isSymbolicLink(root.toPath()))
    return base.put("status","BLOCKED").put("reason","invalid_path");
   String raw=com.chaquo.python.Python.getInstance().getModule("pv34_education_readiness")
    .callAttr("observe_json",root.getAbsolutePath(),host).toString();
   if(!host.allowed()||host.foregroundPending()||!automaticWorkAllowed(this))
    return base.put("status","PAUSED").put("reason","authorization_changed");
   return new JSONObject(raw);
  }catch(Exception|LinkageError e){
   return base.put("status","BLOCKED").put("reason","readiness_unavailable");
  }finally{profileLock.unlock();}
 }
 private JSONObject governorDecision(JSONObject reading)throws JSONException{""",
)
edit(
    "   bodega=bodegaTick(j);",
    """   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationObservation>=60000L){
    lastEducationObservation=elapsed;
    educationObservation=educationReadiness(j,sampleEpoch,sampleToken);
   }
   bodega=bodegaTick(j);""",
)
edit(
    '   j.put("governor",governor);',
    """   j.put("governor",governor);
   j.put("educationReadiness",authorizedInProcess&&!sampleToken.isEmpty()?educationObservation:
    new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));""",
)
edit(
    " private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{",
    """ // A distinct session fence for future education turns. It does not
 // inherit the five-second maintenance sample and cannot authorize inference alone.
 static ResidentEducationAuthority educationAuthority(Monitor service,String token,long epoch){
  final long consentGeneration=educationConsentGeneration;
  java.util.function.BooleanSupplier session=()->service!=null&&instance==service&&running&&
   authorizedInProcess&&requested(service)&&token!=null&&!token.isEmpty()&&token.equals(bodegaToken)&&
   epoch==sessionEpoch&&profileLock.isHeldByCurrentThread()&&!profileLock.hasQueuedThreads()&&
   automaticWorkAllowed(service)&&educationEnabled(service)&&consentGeneration==educationConsentGeneration;
  if(!session.getAsBoolean())return null;
  ResidentEducationAuthority authority=new ResidentEducationAuthority(session,SystemClock::elapsedRealtime);
  if(!authority.allowed()){authority.close();return null;}
  return authority;
 }
 private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{""",
)
edit(
    " private long lastEducationObservation=-60000L;",
    """ private long lastEducationObservation=-60000L;
 private long lastEducationTurn=-60000L;
 private JSONObject educationTurn=new JSONObject();""",
)
edit(
    "  lastEducationObservation=-60000L;",
    """  lastEducationObservation=-60000L;
  lastEducationTurn=-60000L;
  educationTurn=new JSONObject(paused.toString());""",
)
edit(
    " private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{",
    """ // Explicit opt-in bound to this authenticated in-process session only.
 private static volatile long educationConsentEpoch=-1;
 private static volatile long educationConsentGeneration=0;
 static boolean educationEnabled(android.content.Context c){
  return instance!=null&&running&&authorizedInProcess&&requested(c)&&educationConsentEpoch==sessionEpoch;
 }
 static boolean setEducationConsent(android.content.Context c,String token,boolean enabled){
  synchronized(SESSION_LOCK){
   if(token==null||token.isEmpty()||!token.equals(bodegaToken)||!authorizedInProcess||
      !running||instance==null||!requested(c)||!ResidentOverlay.appVisible)return false;
   educationConsentGeneration++;
   educationConsentEpoch=enabled?sessionEpoch:-1;
   return true;
  }
 }
 private JSONObject educationPulse(long epoch,String token)throws JSONException{
  JSONObject base=new JSONObject().put("scope","resident_education_pulse")
   .put("production",false).put("learning_admitted",false).put("model_calls",0);
  if(!educationEnabled(this))return base.put("status","PAUSED").put("reason","opt_in_required");
  if(!tryResidentProfileTurn())return base.put("status","PAUSED").put("reason","interactive_priority");
  try{
   ResidentEducationAuthority fence=educationAuthority(this,token,epoch);
   if(fence==null)return base.put("status","PAUSED").put("reason","authority");
   try(ResidentEducationHost host=new ResidentEducationHost(this,fence)){
    if(!host.allowed()||host.foregroundPending()||!educationEnabled(this))
     return base.put("status","PAUSED").put("reason","authority_or_opt_in");
    if(!host.modelPresent())return base.put("status","PAUSED").put("reason","model_missing");
    java.io.File files=getFilesDir().getCanonicalFile();
    java.io.File root=new java.io.File(files,"pv33-education-v1");
    if(java.nio.file.Files.isSymbolicLink(root.toPath())||
       (!root.isDirectory()&&!root.mkdir()&&!root.isDirectory())||
       !root.equals(root.getCanonicalFile()))
     return base.put("status","BLOCKED").put("reason","invalid_path");
    com.chaquo.python.PyObject turn=com.chaquo.python.Python.getInstance()
     .getModule("pv33_resident_education_turn").callAttr("ResidentEducationTurn",root.getPath());
    JSONObject result=new JSONObject(turn.callAttr("worker_turn_json",host).toString());
    if(!host.allowed()||host.foregroundPending()||!educationEnabled(this))
     return base.put("status","NOT_VERIFIED").put("reason","authorization_changed")
      .put("model_calls",host.getCalls());
    if(result.getBoolean("production")||result.getBoolean("learning_admitted")||
       result.getBoolean("promotion_allowed")||result.getBoolean("full_worker_loop")||
       result.isNull("model_calls")||result.getInt("model_calls")!=host.getCalls())
     return base.put("status","NOT_VERIFIED").put("reason","receipt_scope")
      .put("model_calls",host.getCalls());
    JSONObject progress=result.optJSONObject("curriculum");
    return base.put("status",result.getString("status")).put("model_calls",host.getCalls())
     .put("reason",progress==null?result.optString("reason"):progress.optString("reason"))
     .put("completed",progress==null||!progress.has("completed")?JSONObject.NULL:progress.getInt("completed"));
   }
  }catch(Exception|LinkageError e){
   return base.put("status","NOT_VERIFIED").put("reason","education_turn_unavailable")
    .put("model_calls",JSONObject.NULL);
  }finally{profileLock.unlock();}
 }
 private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{""",
)
edit(
    "   synchronized(SESSION_LOCK){\n    if(instance!=this||!running||!requested(this)||sampleEpoch!=sessionEpoch)return;",
    """   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationTurn>=60000L){
    lastEducationTurn=elapsed;
    educationTurn=educationPulse(sampleEpoch,sampleToken);
   }
   j.put("educationTurn",authorizedInProcess&&!sampleToken.isEmpty()?educationTurn:
    new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   synchronized(SESSION_LOCK){
    if(instance!=this||!running||!requested(this)||sampleEpoch!=sessionEpoch)return;""",
)
path.write_text(source)

activity = Path("app/src/main/java/co/wataboo/triade/MainActivity.java")
source = activity.read_text()
edit(
    '    j.put("localUser",localUser);',
    """    j.put("educationEnabled",!localToken.isEmpty()&&Monitor.educationEnabled(MainActivity.this));
    j.put("educationAvailable",true);
    j.put("localUser",localUser);""",
)
edit(
    '   if("supervisorStart".equals(action)){startLocalSupervisor();return;}',
    """   if("educationEnable".equals(action)||"educationDisable".equals(action)){
    final String session=localToken;
    final boolean enable="educationEnable".equals(action);
    runOnUiThread(()->{
     if(closed||isFinishing()||isDestroyed()||session.isEmpty()||!session.equals(localToken)
        ||!ResidentOverlay.appVisible)return;
     if(!enable){
      if(!Monitor.setEducationConsent(MainActivity.this,session,false))
       reply("notice",error("Sesión o supervisor no disponible"));
      return;
     }
     new android.app.AlertDialog.Builder(MainActivity.this)
      .setTitle("Educación experimental")
      .setMessage("Autorizar un currículo sintético local durante esta sesión, con la interfaz abierta o en modo residente. Usa recursos del dispositivo; no aprende de tus conversaciones. Autorizas también revisar y reintentar una sola vez cada medición sintética incierta, sin borrar mediciones verificadas. Puedes detenerlo en cualquier momento.")
      .setNegativeButton("Cancelar",null)
      .setPositiveButton("Autorizar",(dialog,which)->{
       if(closed||!session.equals(localToken)||!ResidentOverlay.appVisible||
          !Monitor.setEducationConsent(MainActivity.this,session,true))
        reply("notice",error("Autorización educativa no disponible"));
      }).show();
    });return;
   }
   if("supervisorStart".equals(action)){startLocalSupervisor();return;}""",
)
activity.write_text(source)

ui = Path("ui.jsx")
source = ui.read_text()
edit(
    "function SupervisorControls({s,view,busy}){",
    """function EducationPanel({s,busy}){
 const ready=s.checks?.educationReadiness,turn=s.checks?.educationTurn;
 const fresh=s.running&&Number.isFinite(s.checks?.timestamp)&&Date.now()-s.checks.timestamp>=0&&Date.now()-s.checks.timestamp<=90000;
 const observed=fresh&&(turn?.completed!=null?turn.completed:ready?.completed);
 const completed=Number.isInteger(observed)&&observed>=0&&observed<=24?observed:null;
 const labels={OBSERVED:'Preparación observada',MEASURED:'Turno medido',COMPLETE:'Currículo completado',PAUSED:'Pausado',DEFERRED:'Aplazado',BLOCKED:'Bloqueado',NOT_VERIFIED:'Sin verificar',RETRY_REVIEWED:'Recuperación revisada'};
 const current=fresh?(turn?.status||ready?.status):null;
 if(!s.educationAvailable)return null;
 return <article className="organism-panel"><h3>Educadora · laboratorio residente</h3>
 <p>{s.educationEnabled?'Autorizada para esta sesión':'Desactivada'}</p>
 <p>Último estado: {labels[current]||'Sin observación reciente'}</p>
 <p>{completed===null?'Progreso sin comprobar':completed+' / 24 mediciones'}</p>
 {completed!==null&&<progress max={24} value={completed}/>}
 <small>{s.educationEnabled&&turn?.reason==='opt_in_required'?'Autorización concedida; falta observar el siguiente turno':fresh?(turn?.reason||ready?.reason||''):''}</small>
 <p>Currículo sintético residente. Requiere 2.048 MiB disponibles, batería ≥ 50 % o carga y temperatura normal. No modifica tus conversaciones ni acredita aprendizaje autónomo. Funciona con la interfaz abierta; el modo residente permite continuar fuera de ella. Las solicitudes del usuario tienen prioridad; una inferencia iniciada puede tardar en terminar.</p>
 <button disabled={busy||!s.running||s.localBusy} onClick={()=>action(s.educationEnabled?'educationDisable':'educationEnable')}>{s.educationEnabled?'Detener educación':'Autorizar educación experimental'}</button>
 <small>La autorización se pierde al cambiar la sesión o detener el supervisor.</small></article>
}
function SupervisorControls({s,view,busy}){""",
)
anchor = "<MetabolicStatus s={s} view={view}/>"
if source.count(anchor) != 2:
    raise ValueError("unexpected education panel placement")
source = source.replace(anchor, anchor + "<EducationPanel s={s} busy={busy}/>")
ui.write_text(source)

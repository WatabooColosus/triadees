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
   if(!host.allowed()||host.foregroundPending()||ResidentOverlay.appVisible)
    return base.put("status","PAUSED").put("reason","authorization_or_foreground");
   java.io.File root=new java.io.File(getFilesDir().getCanonicalFile(),"pv33-education-v1");
   if(java.nio.file.Files.isSymbolicLink(root.toPath()))
    return base.put("status","BLOCKED").put("reason","invalid_path");
   String raw=com.chaquo.python.Python.getInstance().getModule("pv34_education_readiness")
    .callAttr("observe_json",root.getAbsolutePath(),host).toString();
   if(!host.allowed()||host.foregroundPending()||ResidentOverlay.appVisible)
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
  java.util.function.BooleanSupplier session=()->service!=null&&instance==service&&running&&
   authorizedInProcess&&requested(service)&&token!=null&&!token.isEmpty()&&token.equals(bodegaToken)&&
   epoch==sessionEpoch&&profileLock.isHeldByCurrentThread()&&!profileLock.hasQueuedThreads()&&
   !ResidentOverlay.appVisible&&educationEnabled(service);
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
    """ // Explicit experimental opt-in, initially false; no public action enables it yet.
 static boolean educationEnabled(android.content.Context c){
  return c.getSharedPreferences("pv34_experimental_education",0).getBoolean("enabled",false);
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
     .put("completed",progress==null?JSONObject.NULL:progress.optInt("completed",0));
   }
  }catch(Exception|LinkageError e){
   return base.put("status","NOT_VERIFIED").put("reason","education_turn_unavailable")
    .put("model_calls",JSONObject.NULL);
  }finally{profileLock.unlock();}
 }
 private JSONObject educationReadiness(JSONObject reading,long epoch,String token)throws JSONException{""",
)
edit(
    '   synchronized(SESSION_LOCK){\n    if(instance!=this||!running||!requested(this)||sampleEpoch!=sessionEpoch)return;',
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

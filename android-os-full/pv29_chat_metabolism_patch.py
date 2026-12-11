"""Opt-in patch of generated Android sources. Public build remains unchanged."""

from pathlib import Path


def edit(path, old, new):
    p = Path(path)
    source = p.read_text()
    if source.count(old) != 1:
        raise ValueError("unexpected generated source: " + old[:100])
    p.write_text(source.replace(old, new, 1))


JAVA = "app/src/main/java/co/wataboo/triade/"
edit(
    JAVA + "Monitor.java",
    " static long[] routeForChat(",
    """ static long metabolicChatEpoch(String token){
  synchronized(SESSION_LOCK){
   return instance!=null&&running&&authorizedInProcess&&requested(instance)&&
    token!=null&&!token.isEmpty()&&token.equals(bodegaToken)&&profileLock.isHeldByCurrentThread()
    ?sessionEpoch:-1;
  }
 }
 static long[] routeForChat(""",
)
edit(
    JAVA + "ResidentChatRoute.java",
    " ResidentChatRoute(String token,BooleanSupplier permit){this.token=token;this.permit=permit;}",
    """ private final android.content.Context context;
 private final long epoch;
 private co.wataboo.triade.standalone.ResidentModelScope scope;
 ResidentChatRoute(String token,BooleanSupplier permit,android.content.Context context){
  this.token=token;this.permit=permit;this.context=context.getApplicationContext();
  this.epoch=Monitor.metabolicChatEpoch(token);
 }
 public boolean metabolicPermit(){
  return epoch>=0&&epoch==Monitor.metabolicChatEpoch(token)&&permit.getAsBoolean()
   &&!Thread.currentThread().isInterrupted();
 }
 public long elapsedMillis(){return android.os.SystemClock.elapsedRealtime();}
 public String restLedgerPath()throws Exception{
  if(!metabolicPermit())throw new SecurityException("metabolic authority");
  return metabolicLedgerPath(context.getFilesDir());
 }
 static String metabolicLedgerPath(java.io.File trustedFiles)throws java.io.IOException{
  java.io.File files=trustedFiles.getCanonicalFile();
  if(!files.isDirectory())throw new java.io.IOException("private files directory");
  java.io.File root=new java.io.File(files,"resident-metabolism-v1");
  if(java.nio.file.Files.isSymbolicLink(root.toPath()))throw new java.io.IOException("metabolic symlink");
  if(!root.isDirectory()&&!root.mkdir()&&!root.isDirectory())throw new java.io.IOException("metabolic directory");
  if(!root.equals(root.getCanonicalFile()))throw new java.io.IOException("metabolic path");
  java.io.File ledger=new java.io.File(root,"runner-rest.json");
  if(java.nio.file.Files.isSymbolicLink(ledger.toPath())||!ledger.equals(ledger.getCanonicalFile()))
   throw new java.io.IOException("metabolic ledger path");
  return ledger.getAbsolutePath();
 }
 public void beginModelScope(){
  if(!metabolicPermit()||scope!=null)throw new SecurityException("model scope");
  scope=co.wataboo.triade.standalone.ResidentModelScope.open();
 }
 public void endModelScope(){
  if(scope==null)throw new IllegalStateException("model scope absent");
  scope.close();scope=null;
 }
 public String readResources()throws Exception{return sampleResources(context);}
 static String sampleResources(android.content.Context context)throws Exception{
  long start=android.os.SystemClock.elapsedRealtime();
  android.app.ActivityManager.MemoryInfo mem=new android.app.ActivityManager.MemoryInfo();
  context.getSystemService(android.app.ActivityManager.class).getMemoryInfo(mem);
  android.os.PowerManager power=context.getSystemService(android.os.PowerManager.class);
  android.content.Intent battery=context.registerReceiver(null,new android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED));
  int level=battery==null?-1:battery.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL,-1);
  int scale=battery==null?-1:battery.getIntExtra(android.os.BatteryManager.EXTRA_SCALE,-1);
  int plugged=battery==null?-1:battery.getIntExtra(android.os.BatteryManager.EXTRA_PLUGGED,-1);
  if(level<0||scale<=0||plugged<0)throw new IllegalStateException("battery unavailable");
  return new JSONObject().put("ramMiB",mem.availMem/1048576.0)
   .put("diskGiB",context.getFilesDir().getUsableSpace()/1073741824.0)
   .put("thermal",android.os.Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1)
   .put("batteryPercent",100.0*level/scale).put("charging",plugged!=0)
   .put("cpuCount",Runtime.getRuntime().availableProcessors())
   .put("lowMemory",mem.lowMemory).put("powerSave",power.isPowerSaveMode())
   .put("processPssMiB",android.os.Debug.getPss()/1024.0)
   .put("ageMillis",android.os.SystemClock.elapsedRealtime()-start).toString();
 }""",
)
edit(
    JAVA + "MainActivity.java",
    "&&!modelBusy.get()&&!ontologyBusy.get()):null;",
    "&&!modelBusy.get()&&!ontologyBusy.get(),MainActivity.this):null;",
)
PYTHON = "app/src/main/python/local_profiles.py"
edit(
    PYTHON,
    "    recall_in_prompt = False\n    hypo_observed = []",
    """    from pv29_chat_metabolism import ChatMetabolicTurn

    metabolic_turn = (
        ChatMetabolicTurn(symbolic_route, transport, interactive=True)
        if symbolic_route is not None and hasattr(symbolic_route, "metabolicPermit")
        else None
    )
    recall_in_prompt = False
    hypo_observed = []""",
)
edit(
    PYTHON,
    "        raw = str(transport.generate(system, prompt, limit))\n        (hypo_observed",
    """        raw = (
            metabolic_turn.generate(system, prompt, limit)
            if metabolic_turn is not None
            else str(transport.generate(system, prompt, limit))
        )
        (hypo_observed""",
)
edit(
    PYTHON,
    "    with closing(_connect(root)) as con, con:\n        _conversation(con, _owner(root, token), ident)",
    """    if metabolic_turn is not None:
        try:
            accepted = metabolic_turn.finish(
                status == "completed"
                and (metabolic_turn.calls == 0 or provenance == "llama.cpp-android-jni")
            )
            if not accepted:
                answer, provenance, status = None, "", "blocked"
                evidence = {
                    "reason": metabolic_turn.trace.failure_reason
                    or evidence.get("reason")
                    or "metabolic_turn_not_accepted",
                    "metabolic_trace": metabolic_turn.trace.evidence(),
                }
        except Exception:  # noqa: BLE001 - fail closed before conversation commit
            answer, provenance, status = None, "", "blocked"
            evidence = {"reason": "metabolic_recovery_unavailable"}
        evidence["metabolic_trace"] = metabolic_turn.trace.evidence()
    with closing(_connect(root)) as con, con:
        _conversation(con, _owner(root, token), ident)""",
)


# Keep explicit semantic queries and resident indexing behind the same
# recovery record. Do not mutate existing personal memory on denial.
edit(
    JAVA + "Monitor.java",
    '   String root=new java.io.File(getFilesDir(),"local-profiles-v1").getAbsolutePath();\n   Object transport=new co.wataboo.triade.standalone.ProviderTransport(getApplicationContext());',
    """   String recovery=ResidentChatRoute.metabolicLedgerPath(getFilesDir());
   if(!com.chaquo.python.Python.getInstance().getModule("pv29_metabolic_owner")
     .callAttr("semantic_admission",recovery).toBoolean())
    return new JSONObject().put("status","PAUSED").put("reason","shared_metabolic_recovery");
   String root=new java.io.File(getFilesDir(),"local-profiles-v1").getAbsolutePath();
   Object transport=new co.wataboo.triade.standalone.ProviderTransport(getApplicationContext());""",
)
edit(
    PYTHON,
    "                else:\n"
    "                    # Exclude the active conversation before the top-five cut.\n"
    "                    # Otherwise local repeats can hide every external source.\n"
    "                    candidates = semantic_memory.search(",
    """                else:
                    if symbolic_route is not None and hasattr(symbolic_route, "metabolicPermit"):
                        from pv29_metabolic_owner import semantic_admission

                        if not symbolic_route.metabolicPermit() or not semantic_admission(
                            str(symbolic_route.restLedgerPath())
                        ):
                            raise RuntimeError("shared_metabolic_recovery")
                    # Exclude the active conversation before the top-five cut.
                    # Otherwise local repeats can hide every external source.
                    candidates = semantic_memory.search(""",
)


edit(
    JAVA + "MainActivity.java",
    'ResidentChatRoute route="localSend".equals(op)&&!routeSession.isEmpty()?',
    'ResidentChatRoute route=("localSend".equals(op)||"localDiagnostic".equals(op))&&!routeSession.isEmpty()?',
)
edit(
    JAVA + "MainActivity.java",
    'result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport,route).toString();',
    """if("localDiagnostic".equals(op))
      result=com.chaquo.python.Python.getInstance().getModule("pv29_manual_metabolism")
       .callAttr("dispatch",root,localToken,op,raw,transport,route).toString();
     else result=com.chaquo.python.Python.getInstance().getModule("local_profiles").callAttr("dispatch",root,localToken,op,raw,transport,route).toString();""",
)


edit(
    JAVA + "Monitor.java",
    "  BodegaPermit(Monitor service,String token){this.service=service;this.token=token;}",
    """  private final long epoch;
  BodegaPermit(Monitor service,String token){this.service=service;this.token=token;this.epoch=sessionEpoch;}
  public boolean metabolicPermit(){return allowed()&&epoch==sessionEpoch&&instance==service
   &&profileLock.isHeldByCurrentThread()&&!profileLock.hasQueuedThreads();}
  public long elapsedMillis(){return SystemClock.elapsedRealtime();}
  public String readResources()throws Exception{return ResidentChatRoute.sampleResources(service);}
  public String restLedgerPath()throws Exception{
   if(!metabolicPermit())throw new SecurityException("metabolic authority");
   return ResidentChatRoute.metabolicLedgerPath(service.getFilesDir());
  }""",
)
edit(
    JAVA + "Monitor.java",
    "public boolean allowed(){return !token.isEmpty()&&token.equals(bodegaToken)&&authorizedInProcess&&running&&requested(service)&&!ResidentOverlay.appVisible&&!Thread.currentThread().isInterrupted();}",
    "public boolean allowed(){return epoch==sessionEpoch&&instance==service&&!token.isEmpty()&&token.equals(bodegaToken)&&authorizedInProcess&&running&&requested(service)&&automaticWorkAllowed(service)&&!interactiveWorkPending()&&!Thread.currentThread().isInterrupted();}",
)
edit(
    JAVA + "Monitor.java",
    'getModule("semantic_memory").callAttr("resident_step_json",root,token,transport,permit)',
    'getModule("pv29_manual_metabolism").callAttr("resident_step",root,token,transport,permit)',
)


# Observe recovery independently of expensive heartbeat work, on the same
# serialized executor. Never authorize model execution from this task.
edit(
    JAVA + "Monitor.java",
    " private ScheduledFuture<?> heartbeatTask;",
    " private ScheduledFuture<?> heartbeatTask,recoveryTask;",
)
edit(
    JAVA + "Monitor.java",
    "  heartbeatTask=executor.scheduleWithFixedDelay(()->{try{",
    """   recoveryTask=executor.scheduleWithFixedDelay(()->{
    if(!running||!authorizedInProcess||!requested(this)||!automaticWorkAllowed(this)||bodegaToken.isEmpty())return;
    if(!new java.io.File(getFilesDir(),"resident-metabolism-v1/runner-rest.json").isFile())return;
    try{
     final long epoch;final String token;
     synchronized(SESSION_LOCK){epoch=sessionEpoch;token=bodegaToken;}
     JSONObject reading=new JSONObject(ResidentChatRoute.sampleResources(this))
      .put("elapsed",SystemClock.elapsedRealtime());
     sharedMetabolism(reading,epoch,token);
    }catch(Exception|LinkageError e){android.util.Log.w("TriadeSupervisor","Recovery observation unavailable");}
   },5,5,TimeUnit.SECONDS);
   heartbeatTask=executor.scheduleWithFixedDelay(()->{try{""",
)
edit(
    JAVA + "Monitor.java",
    "if(heartbeatTask!=null)heartbeatTask.cancel(false);",
    "if(heartbeatTask!=null)heartbeatTask.cancel(false);if(recoveryTask!=null)recoveryTask.cancel(false);",
)

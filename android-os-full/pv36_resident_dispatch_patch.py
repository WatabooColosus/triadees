"""Integrate bounded Central dispatch only in the PV36 exact Android build."""

import os
import re
import shutil
from pathlib import Path

source_commit = os.environ.get("GITHUB_SHA", "")
if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
    raise ValueError("exact build source commit required")

# The prospective module is needed only by this opt-in resident dispatcher.
shutil.copy2(
    Path(__file__).resolve().parents[1]
    / "android-os-cognition/pv48_prospective_review.py",
    Path("app/src/main/python/pv48_prospective_review.py"),
)

path = Path("app/src/main/java/co/wataboo/triade/Monitor.java")
source = path.read_text()


def edit(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError("unexpected PV36 source: " + old[:100])
    source = source.replace(old, new, 1)


edit(
    """   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationObservation>=60000L){
    lastEducationObservation=elapsed;
    educationObservation=educationReadiness(j,sampleEpoch,sampleToken);
   }
   bodega=bodegaTick(j);""",
    """   bodega=bodegaTick(j);
   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationObservation>=60000L){
    lastEducationObservation=elapsed;
    educationObservation=educationReadiness(j,sampleEpoch,sampleToken);
   }""",
)
edit(
    """    com.chaquo.python.PyObject turn=com.chaquo.python.Python.getInstance()
     .getModule("pv33_resident_education_turn").callAttr("ResidentEducationTurn",root.getPath());
    JSONObject result=new JSONObject(turn.callAttr("worker_turn_json",host).toString());""",
    """    JSONObject result=new JSONObject(com.chaquo.python.Python.getInstance()
     .getModule("pv36_resident_dispatch").callAttr("dispatch_json",root.getPath(),host,
      educationFeedback==null?"null":educationFeedback.toString(),"SOURCE_COMMIT",true).toString());""".replace(
        "SOURCE_COMMIT", source_commit
    ),
)
edit(
    """     .put("completed",progress==null||!progress.has("completed")?JSONObject.NULL:progress.getInt("completed"));""",
    """     .put("completed",progress==null||!progress.has("completed")?JSONObject.NULL:progress.getInt("completed"))
     .put("centralMission",result.optJSONObject("central_mission"))
     .put("educationDispatched",result.optBoolean("education_dispatched",false));""",
)
edit(
    '    if(!host.modelPresent())return base.put("status","PAUSED").put("reason","model_missing");\n',
    "",
)
edit(
    '     .put("educationDispatched",result.optBoolean("education_dispatched",false));',
    """     .put("educationDispatched",result.optBoolean("education_dispatched",false))
     .put("specialist",result.optJSONObject("specialist"));""",
)
edit(
    " private JSONObject educationTurn=new JSONObject();",
    """ private JSONObject educationTurn=new JSONObject();
 private JSONObject educationFeedback=null;""",
)
edit(
    "  educationTurn=new JSONObject(paused.toString());",
    """  educationTurn=new JSONObject(paused.toString());
  educationFeedback=null;""",
)
edit(
    '    JSONObject progress=result.optJSONObject("curriculum");',
    """    if(result.has("feedback")||!"admission".equals(result.optString("reason")))
     educationFeedback=result.optJSONObject("feedback");
    JSONObject progress=result.optJSONObject("curriculum");""",
)
edit(
    '     .put("specialist",result.optJSONObject("specialist"));',
    """     .put("specialist",result.optJSONObject("specialist"))
     .put("feedback",result.optJSONObject("feedback"))
     .put("diagnosticReused",result.optBoolean("diagnostic_reused",false))
     .put("transfer",result.optJSONObject("transfer"))
     .put("candidateAdmission",result.optJSONObject("candidate_admission"))
     .put("recovery",result.optJSONObject("recovery"));""",
)
edit(
    """    lastEducationTurn=elapsed;
    educationTurn=educationPulse(sampleEpoch,sampleToken);""",
    """    long turnNow=SystemClock.elapsedRealtime();
    try{
     educationTurn=educationPulse(sampleEpoch,sampleToken);
    }finally{
     lastEducationTurn=Math.max(turnNow,SystemClock.elapsedRealtime());
    }""",
)
# Alternate only at an observed idle opportunity. Bodega still runs every pulse.
edit(
    " private JSONObject educationFeedback=null;",
    """ private JSONObject educationFeedback=null;
 private boolean preferEducationNext=false;""",
)
edit(
    "  educationFeedback=null;",
    """  educationFeedback=null;
  preferEducationNext=false;""",
)
edit(
    " private JSONObject educationPulse(long epoch,String token)throws JSONException{",
    """ static boolean educationOpportunity(JSONObject shared){
  if(shared==null)return false;
  if("UNAVAILABLE".equals(shared.optString("status"))&&
     "no_recovery_record".equals(shared.optString("reason")))return true;
  JSONObject owner=shared.optJSONObject("owner_observation");
  return "OBSERVE_ONLY".equals(shared.optString("status"))&&owner!=null&&
   "IDLE".equals(owner.optString("status"));
 }
 private void runEducationPulse(long epoch,String token)throws JSONException{
  long turnNow=SystemClock.elapsedRealtime();
  try{educationTurn=educationPulse(epoch,token);}
  finally{lastEducationTurn=Math.max(turnNow,SystemClock.elapsedRealtime());}
 }
 private JSONObject educationPulse(long epoch,String token)throws JSONException{""",
)
edit(
    """   bodega=bodegaTick(j);
   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationObservation>=60000L){""",
    """   boolean educationDue=residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
    elapsed-lastEducationTurn>=60000L;
   boolean educationFirst=false;
   if(educationDue&&educationEnabled(this)&&educationOpportunity(j.optJSONObject("sharedMetabolism"))){
    educationFirst=preferEducationNext;
    preferEducationNext=!preferEducationNext;
   }
   if(educationFirst)runEducationPulse(sampleEpoch,sampleToken);
   bodega=bodegaTick(j);
   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationObservation>=60000L){""",
)
edit(
    """   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      elapsed-lastEducationTurn>=60000L){
    long turnNow=SystemClock.elapsedRealtime();
    try{
     educationTurn=educationPulse(sampleEpoch,sampleToken);
    }finally{
     lastEducationTurn=Math.max(turnNow,SystemClock.elapsedRealtime());
    }
   }""",
    """   if(educationDue&&!educationFirst)runEducationPulse(sampleEpoch,sampleToken);""",
)
path.write_text(source)

ui = Path("ui.jsx")
source = ui.read_text()
edit(
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>""",
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>
 {fresh&&turn?.centralMission&&<p>Central · {turn.centralMission.owner} · {turn.centralMission.objective}</p>}
 {fresh&&turn?.specialist?.status==='OBSERVED'&&<p>Formadora · diagnóstico retrospectivo: {turn.specialist.symbolic_correct}/{turn.specialist.total}. Pendiente evaluación prospectiva.</p>}
 {fresh&&turn?.feedback&&<p>Qualia · {turn.feedback.need}{turn.diagnosticReused?' · diagnóstico reutilizado':''}</p>}
 {fresh&&turn?.feedback?.prospective&&<p>Verificación simbólica prospectiva · {turn.feedback.prospective.candidate_correct}/{turn.feedback.prospective.total} · referencia exacta {turn.feedback.prospective.reference_correct}/{turn.feedback.prospective.total} · sin promoción ni prueba Qwen.</p>}
 {fresh&&turn?.feedback?.crystal_sha256&&<p>Cristal · experiencia candidata consolidada o recuperada. Memoria estable no modificada.</p>}
 {fresh&&turn?.transfer&&<p>Transferencia · {turn.transfer.completed}/{turn.transfer.total} · {turn.transfer.status}</p>}
 {fresh&&turn?.candidateAdmission&&<p>Bodega · {turn.candidateAdmission.status} · capacidad candidata</p>}
 {fresh&&turn?.recovery?.status==='RETRY_REVIEWED'&&<p>Gobernanza · revisión registrada; próxima medición bajo una nueva reserva metabólica.</p>}
 {fresh&&turn?.reason==='retry_budget_exhausted'&&<p>Gobernanza · límite de reintentos alcanzado; requiere diagnóstico, sin borrar el progreso.</p>}""",
)
ui.write_text(source)

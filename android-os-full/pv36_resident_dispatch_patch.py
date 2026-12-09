"""Integrate bounded Central dispatch only in the PV36 exact Android build."""

import os
import re
from pathlib import Path

source_commit = os.environ.get("GITHUB_SHA", "")
if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
    raise ValueError("exact build source commit required")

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
      educationFeedback==null?"null":educationFeedback.toString(),"SOURCE_COMMIT").toString());""".replace(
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
     .put("candidateAdmission",result.optJSONObject("candidate_admission"));""",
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
path.write_text(source)

ui = Path("ui.jsx")
source = ui.read_text()
edit(
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>""",
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>
 {fresh&&turn?.centralMission&&<p>Central · {turn.centralMission.owner} · {turn.centralMission.objective}</p>}
 {fresh&&turn?.specialist?.status==='OBSERVED'&&<p>Formadora · diagnóstico retrospectivo: {turn.specialist.symbolic_correct}/{turn.specialist.total}. Pendiente evaluación prospectiva.</p>}
 {fresh&&turn?.feedback&&<p>Qualia · {turn.feedback.need}{turn.diagnosticReused?' · diagnóstico reutilizado':''}</p>}
 {fresh&&turn?.feedback?.crystal_sha256&&<p>Cristal · experiencia candidata consolidada o recuperada. Memoria estable no modificada.</p>}
 {fresh&&turn?.transfer&&<p>Transferencia · {turn.transfer.completed}/{turn.transfer.total} · {turn.transfer.status}</p>}
 {fresh&&turn?.candidateAdmission&&<p>Bodega · {turn.candidateAdmission.status} · capacidad candidata</p>}""",
)
ui.write_text(source)

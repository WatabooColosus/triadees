"""Integrate bounded Central dispatch only in the PV36 exact Android build."""

from pathlib import Path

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
     .getModule("pv36_resident_dispatch").callAttr("dispatch_json",root.getPath(),host).toString());""",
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
path.write_text(source)

ui = Path("ui.jsx")
source = ui.read_text()
edit(
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>""",
    """ <p>Último estado: {labels[current]||'Sin observación reciente'}</p>
 {fresh&&turn?.centralMission&&<p>Central · {turn.centralMission.owner} · {turn.centralMission.objective}</p>}
 {fresh&&turn?.specialist?.status==='OBSERVED'&&<p>Formadora · diagnóstico retrospectivo: {turn.specialist.symbolic_correct}/{turn.specialist.total}. Pendiente evaluación prospectiva.</p>}""",
)
ui.write_text(source)

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../android-native"
bash ../android-os-bridge/bootstrap.sh
case "${TRIADE_RUNNER_PROBE:-0}" in
  0) python3 ../android-os-cognition/package_mobile.py .. app/src/main/python ;;
  1)
    test "${TRIADE_MODEL_BUNDLE:-}" = 0
    python3 ../android-os-cognition/package_mobile.py .. app/src/main/python --runner-probe
    cp ../android-os-cognition/{runner_metabolic_lab,pv29_adaptive_rest,pv29_rest_ledger,pv29_metabolic_coordination,pv29_metabolic_owner,pv29_chat_metabolism,pv29_manual_metabolism,pv28_runner_device_probe,worker_observation_lab,worker_supervisor_lab,pv28_worker_device_probe,resident_worker,resident_runner,echo_evaluation,echo_inference_lab,echo_metabolic_lab,pv31_native_education,pv31_native_capture,pv31_native_curriculum,pv31_independent_review,pv31_transfer_evaluation,pv31_native_transfer,pv33_activity_gate,pv33_resident_education_turn}.py app/src/main/python/
    ;;
  *) echo "Invalid experimental Runner profile" >&2; exit 1 ;;
esac
python3 - <<'PY'
from pathlib import Path
def edit(path,pairs):
    p=Path(path); s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a)
        s=s.replace(a,b,1)
    p.write_text(s)
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java",[
    ('page.addView(button("Probar proveedor cognitivo",','page.addView(button("Conversar con Tríade (sin historial)",()->cycle(false)));\n  page.addView(button("Probar ciclo cognitivo",()->cycle(true)));\n  page.addView(button("Probar proveedor cognitivo",'),
    (" private void probeProvider(){",''' private void cycle(boolean probe){
  if(active)return;
  String prompt=command.getText().toString();
  if(!probe&&(prompt.trim().isEmpty()||prompt.getBytes(java.nio.charset.StandardCharsets.UTF_8).length>512)){show("Escribe una pregunta breve (hasta 512 bytes UTF-8).");return;}
  active=true;show("Ciclo local: Hipotálamo por reglas, Central, Safety y verificación de integridad…");
  Context ctx=getApplicationContext();
  worker.execute(()->{String result;try{
   if(!Python.isStarted())Python.start(new AndroidPlatform(ctx));
   File stage=new File(ctx.getCacheDir(),"cognitive-slice");
   ProviderTransport transport=new ProviderTransport(ctx);
   com.chaquo.python.PyObject module=Python.getInstance().getModule("cycle_probe");
   String raw=(probe?module.callAttr("probe",stage.getAbsolutePath(),transport):module.callAttr("run",stage.getAbsolutePath(),prompt,transport)).toString();
   JSONObject out=new JSONObject(raw);
   if(probe){
    if(!"PASS".equals(out.optString("probe")))throw new IllegalStateException("Cognitive probe blocked");
    android.util.Log.i("TriadeRuntime","MOBILE_CYCLE_PASS tokens="+out.getInt("generated_tokens")+" calls="+out.getInt("native_calls")+" trace="+out.getString("trace_integrity"));
   }
   result=out.optString("response","Operación no aprobada")+"\\n\\n"+out.toString(2);
  }catch(Exception|LinkageError e){result="Ciclo bloqueado: "+e.getClass().getSimpleName()+" "+e.getMessage();android.util.Log.e("TriadeRuntime","Mobile cognitive cycle failure",e);}
  final String value=result;runOnUiThread(()->{active=false;show(value);});});
 }
 private void probeProvider(){''')
])
edit("ui.jsx",[
    ("La conversación gobernada usa el Runner anterior. Para inferencia directa sin Termux, abre el motor interno.","El motor interno ofrece un ciclo cognitivo local experimental, sin historial persistente. La conversación gobernada sigue en el Runner anterior."),
    ("Inferencia directa interna disponible. El Runner original y su memoria siguen en el motor anterior.","Ciclo cognitivo móvil experimental: Hipotálamo por reglas, Central, Cristal y Safety. El Runner completo y su memoria siguen en el motor anterior.")
])
PY
python3 - <<'PY'
from pathlib import Path

def edit(path, pairs):
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a)
        s = s.replace(a, b, 1)
    p.write_text(s)

edit("app/src/main/java/co/wataboo/triade/MainActivity.java", [
    ('    case "internalRuntime":', '''    case "internalConversation":runOnUiThread(()->{
     try{Intent i=new Intent(MainActivity.this,co.wataboo.triade.standalone.MainActivity.class);i.putExtra("internal_conversation",true);startActivity(i);}
     catch(RuntimeException e){reply("notice",error("Conversación interna no disponible"));}
    });break;
    case "internalRuntime":''')
])
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java", [
    (' private boolean active;', ' private boolean active;\n private boolean conversationMode;'),
    ('  TextView title=label("Ω TRÍADE",', '''  conversationMode=getIntent().getBooleanExtra("internal_conversation",false);
  if(conversationMode){
   TextView heading=label("Ω Conversación interna",28,ACCENT);heading.setTypeface(null,Typeface.BOLD);page.addView(heading);
   page.addView(label("Modelo local · Sin Termux · Sin conexión de red para inferencia · Sin historial persistente",14,TEXT));
   console=label("Escribe una pregunta para iniciar.",17,TEXT);console.setTextIsSelectable(true);page.addView(console);
   command=new EditText(this);command.setTextColor(TEXT);command.setHintTextColor(Color.LTGRAY);command.setHint("Escribe a Tríade");command.setMinLines(2);command.setMaxLines(5);command.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(512)});page.addView(command);
   page.addView(button("Enviar al núcleo local",()->cycle(false)));
   page.addView(button("Volver al Observatorio",()->finish()));
   page.setFocusableInTouchMode(true);page.requestFocus();
   return;
  }
  TextView title=label("Ω TRÍADE",'''),
    ('   result=out.optString("response","Operación no aprobada")+"\\n\\n"+out.toString(2);', '''   if(conversationMode){
    String status=out.optString("status");
    result=("ok".equals(status)||"policy".equals(status))?out.optString("response","Sin respuesta verificada"):"Operación no aprobada: "+out.optString("reason","verificación pendiente");
   }else result=out.optString("response","Operación no aprobada")+"\\n\\n"+out.toString(2);''')
])
p=Path("ui.jsx")
s=p.read_text()
a="{tab==='Conversar'&&<section>"
b="{tab==='Permisos'&&"
assert s.count(a)==1 and s.count(b)==1
start,end=s.index(a),s.index(b)
old=s[start:end]
assert old.rstrip().endswith("</section>}")
old=old.replace("<h2>Conversación local autenticada</h2>","<details><summary>Motor anterior · acceso autenticado (opcional)</summary><h2>Conversación local autenticada</h2>",1)
old=old.replace("</section>}","</details></section>}",1)
old=old.replace(a,a+"<h2>Conversar con Tríade OS</h2><p>Motor cognitivo local experimental. Sin historial persistente ni acceso a la Bodega anterior.</p><button className=\"primary\" onClick={()=>action('internalConversation')}>Abrir conversación interna</button>",1)
p.write_text(s[:start]+old+s[end:])
PY
echo "INTERNAL_CONVERSATION_ENTRY_GENERATED"
echo "MOBILE_COGNITIVE_SLICE_GENERATED"

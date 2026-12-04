#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../android-native"
bash ../android-os-bridge/bootstrap.sh
python3 ../android-os-cognition/package_mobile.py .. app/src/main/python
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
echo "MOBILE_COGNITIVE_SLICE_GENERATED"

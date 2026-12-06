#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../android-native"
# Source supplied by exact checkout of the signed-channel Observatory commit.
test -f ../observatory-source/android-native/bootstrap.sh
cp ../observatory-source/android-native/bootstrap.sh .observatory-console-bootstrap.sh
bash .observatory-console-bootstrap.sh
rm .observatory-console-bootstrap.sh
bash ../android-standalone/inference-bootstrap.sh
src=../android-standalone
mkdir -p app/src/main/java/co/wataboo/triade/standalone
cp -a "$src/app/src/main/java/co/wataboo/triade/standalone/." app/src/main/java/co/wataboo/triade/standalone/
cp -a "$src/app/src/main/python" app/src/main/
cp -a "$src/app/src/main/cpp" app/src/main/
cp -a "$src/app/src/main/assets/." app/src/main/assets/
if [ "${TRIADE_MODEL_BUNDLE:-1}" = 0 ]; then
  rm -f app/src/main/assets/qwen.gguf app/src/main/assets/qwen.gguf.part
fi
# Keep CMake relative path valid in android-native. The vendor sources are not duplicated.
python3 - <<'PY'
from pathlib import Path
def edit(path, pairs):
    p=Path(path)
    s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a)
        s=s.replace(a,b,1)
    p.write_text(s)
edit("build.gradle",[("plugins { id 'com.android.application' version '8.7.3' apply false }","plugins { id 'com.android.application' version '8.7.3' apply false; id 'com.chaquo.python' version '17.2.0' apply false }")])
edit("app/build.gradle",[
    ("plugins { id 'com.android.application' }","plugins { id 'com.android.application'; id 'com.chaquo.python' }"),
    (" compileSdk 35"," compileSdk 35\n ndkVersion '28.2.13676358'\n androidResources { noCompress += ['gguf'] }\n externalNativeBuild { cmake { path 'src/main/cpp/CMakeLists.txt'; version '3.22.1' } }"),
    ("  targetSdk 35","  targetSdk 35\n  ndk { abiFilters 'arm64-v8a', 'x86_64' }"),
    ("versionName ('0.2.'","versionName ('0.3.os.'")
])
with Path("app/build.gradle").open("a") as f:
    f.write("\nchaquopy { defaultConfig { version = '3.13'; buildPython 'python3.13' } }\n")
edit("app/src/main/cpp/CMakeLists.txt",[("add_subdirectory(../../../../vendor/llama.cpp","add_subdirectory(../../../../../android-standalone/vendor/llama.cpp")])
edit("app/src/main/AndroidManifest.xml",[
    ('android:label="Tríade"','android:label="Tríade OS"'),
    ('  <service android:name=".UpdateJob"','  <activity android:name="co.wataboo.triade.standalone.MainActivity" android:exported="false"/>\n  <service android:name=".UpdateJob"')
])
edit("app/src/main/java/co/wataboo/triade/MainActivity.java",[
    ('    case "sessionRestore":','    case "internalRuntime":runOnUiThread(()->{try{startActivity(new Intent(MainActivity.this,co.wataboo.triade.standalone.MainActivity.class));}catch(RuntimeException e){reply("notice",error("Motor interno no disponible"));}});break;\n    case "sessionRestore":')
])
edit("ui.jsx",[
  [
    "<Observatory navigate={p=>{T(p);N('')}}/><div className=\"modules\">",
    "<Observatory navigate={p=>{T(p);N('')}}/><div className=\"internal-entry\"><button className=\"primary\" onClick={()=>action('internalRuntime')}>Motor interno</button><small>Python · SQLite · Qwen local</small></div><div className=\"modules\">"
  ],
  [
    "Motor cognitivo interno en integración. Esta edición mantiene el motor Termux.",
    "Inferencia directa interna disponible. El Runner original y su memoria siguen en el motor anterior."
  ],
  [
    "Motor actual: Ollama local. La inferencia incorporada está en certificación de convergencia.",
    "Qwen 2.5 0.5B incorporado: inferencia directa en el motor interno. Ollama sigue disponible para el Runner anterior."
  ],
  [
    "<button onClick={()=>T('Supervisor')}>Consultar motor</button>",
    "<button className=\"primary\" onClick={()=>action('internalRuntime')}>Abrir motor interno</button><button onClick={()=>T('Supervisor')}>Consultar motor anterior</button>"
  ],
  [
    "Diagnóstico autorizado del motor existente. La terminal Python incorporada aún no forma parte de esta edición.",
    "Terminal Python interna con herramientas autorizadas. El diagnóstico Termux se conserva para el motor anterior."
  ],
  [
    "<button onClick={()=>action('termuxInspect')}>Ejecutar diagnóstico autorizado</button>",
    "<button className=\"primary\" onClick={()=>action('internalRuntime')}>Abrir terminal interna</button><button onClick={()=>action('termuxInspect')}>Ejecutar diagnóstico autorizado</button>"
  ],
  [
    "<h2>Conversación local autenticada</h2>",
    "<h2>Conversación local autenticada</h2><div className=\"notice\">La conversación gobernada usa el Runner anterior. Para inferencia directa sin Termux, abre el motor interno.</div><button onClick={()=>action('internalRuntime')}>Motor interno</button>"
  ]
])
with Path("app/src/main/assets/style.css").open("a") as f:
    f.write("\n.internal-entry{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:12px;margin:0 0 16px}.internal-entry small{color:#aac0d7}@media(min-width:900px) and (orientation:landscape){.internal-entry{grid-column:1/-1}}\n")
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java",[
    ("Agencia Digital Wataboo · Runtime Lab","Agencia Digital Wataboo · Motor interno"),
    ("Instancia experimental independiente. Sin Termux, sin servidor HTTP ni permiso de red. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner.","Motor interno sin dependencia de Termux para estas funciones. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner. Las notas son locales y no se mezclan con la Bodega anterior."),
    ('  if(getIntent().getBooleanExtra("lab_inference_smoke",false))infer("Complete this sentence: The sky is",16);else run("doctor");','  page.addView(button("Volver a Tríade OS",()->finish()));\n  run("doctor");')
])
PY
echo "CONVERGENCE_GENERATED: same applicationId, separate internal runtime storage, Observatory home preserved"

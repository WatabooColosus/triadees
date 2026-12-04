#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash bootstrap.sh
bash ../android-standalone/inference-bootstrap.sh
src=../android-standalone
mkdir -p app/src/main/java/co/wataboo/triade/standalone
cp -a "$src/app/src/main/java/co/wataboo/triade/standalone/." app/src/main/java/co/wataboo/triade/standalone/
cp -a "$src/app/src/main/python" app/src/main/
cp -a "$src/app/src/main/cpp" app/src/main/
cp -a "$src/app/src/main/assets/." app/src/main/assets/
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
    ("['Conversar','chat','Sesión y diálogo']","['Conversar','chat','Sesión y diálogo'],['Motor interno','brain','Python y Qwen locales']"),
    ("onClick={()=>{T(name);N('')}}","onClick={()=>{if(name==='Motor interno')action('internalRuntime');else T(name);N('')}}"),
    ("Android Native · Agencia Digital Wataboo","Tríade OS · Agencia Digital Wataboo")
])
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java",[
    ("Agencia Digital Wataboo · Runtime Lab","Agencia Digital Wataboo · Motor interno"),
    ("Instancia experimental independiente. Sin Termux, sin servidor HTTP ni permiso de red. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner.","Motor interno sin dependencia de Termux para estas funciones. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner. Las notas son locales y no se mezclan con la Bodega anterior."),
    ('  run("doctor");','  run("doctor");') # replaced below if the generated smoke conditional exists
] if False else [
    ("Agencia Digital Wataboo · Runtime Lab","Agencia Digital Wataboo · Motor interno"),
    ("Instancia experimental independiente. Sin Termux, sin servidor HTTP ni permiso de red. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner.","Motor interno sin dependencia de Termux para estas funciones. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner. Las notas son locales y no se mezclan con la Bodega anterior."),
    ('  if(getIntent().getBooleanExtra("lab_inference_smoke",false))infer("Complete this sentence: The sky is",16);else run("doctor");','  page.addView(button("Volver a Tríade OS",()->finish()));\n  run("doctor");')
])
PY
echo "CONVERGENCE_GENERATED: same applicationId, separate internal runtime storage, legacy UI preserved"

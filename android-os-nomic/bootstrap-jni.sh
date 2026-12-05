#!/usr/bin/env bash
# Isolated debug APK. Never publish to the normal Android release channel.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/android-standalone"
bash inference-bootstrap.sh
MODEL=app/src/main/assets/nomic.gguf
SHA=3e24342164b3d94991ba9692fdc0dd08e3fd7362e0aacc396a9a5c54a544c3b7
if [ ! -f "$MODEL" ] || ! printf '%s  %s\n' "$SHA" "$MODEL" | sha256sum -c -; then
  curl --fail --location --retry 3 --max-time 600 \
    https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF/resolve/main/nomic-embed-text-v1.5.Q8_0.gguf \
    -o "$MODEL.part"
  printf '%s  %s\n' "$SHA" "$MODEL.part" | sha256sum -c -
  mv "$MODEL.part" "$MODEL"
fi
cp app/src/main/assets/QWEN-LICENSE.txt app/src/main/assets/NOMIC-LICENSE.txt
cat "$ROOT/android-os-nomic/nomic_jni.cpp" >> app/src/main/cpp/inference.cpp
cp "$ROOT/android-os-nomic/NomicProbe.java" app/src/main/java/co/wataboo/triade/standalone/
python3 - <<'PY'
from pathlib import Path

def edit(path, pairs):
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a)
        s = s.replace(a, b, 1)
    p.write_text(s)

edit("app/build.gradle", [
    ("applicationId 'co.wataboo.triade.standalone.inference'",
     "applicationId 'co.wataboo.triade.standalone.nomiclab'"),
    ("versionName '0.3-performance-lab'", "versionName '0.4-nomic-lab'"),
])
edit("app/src/main/AndroidManifest.xml", [
    ("Tríade Inference Lab", "Tríade Nomic Lab"),
])
edit("app/src/main/java/co/wataboo/triade/standalone/NativeInference.java", [
    (" private static native byte[] generate(", " static native float[] embedNomic(String path,byte[] text);\n private static native byte[] generate("),
])
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java", [
    ('page.addView(button("Probar modelo local",',
     'page.addView(button("Probar Nomic local",()->nomicLab()));\n  page.addView(button("Probar modelo local",'),
    (' private void infer(String prompt,int max){', ''' private void nomicLab(){
  if(active)return;
  active=true;show("Nomic: prueba semántica local con tres documentos sintéticos…");
  Context ctx=getApplicationContext();
  worker.execute(()->{String result;try{
   JSONObject out=NomicProbe.run(ctx);
   result=out.toString(2);
   android.util.Log.i("TriadeNomic", "NOMIC_JNI_"+out.getString("status")+" "+out);
  }catch(Exception|LinkageError e){result="Nomic bloqueado: "+e.getClass().getSimpleName()+" "+e.getMessage();android.util.Log.e("TriadeNomic","NOMIC_JNI_BLOCKED",e);}
  final String value=result;runOnUiThread(()->{active=false;show(value);});});
 }
 private void infer(String prompt,int max){'''),
])
PY
echo NOMiC_JNI_CANDIDATE_GENERATED

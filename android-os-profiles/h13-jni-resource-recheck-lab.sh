#!/usr/bin/env bash
# Lab only: run after profiles bootstrap and h13-model-lease-lab.sh.
set -euo pipefail
python3 - <<'PY'
from pathlib import Path

def change(p, old, new, count=1):
    s = p.read_text()
    assert s.count(old) == count, (str(p), old, s.count(old))
    p.write_text(s.replace(old, new))

root = Path("app/src/main/java/co/wataboo/triade/standalone")
java = root / "NativeInference.java"
nomic = root / "NomicProbe.java"
cpp = Path("app/src/main/cpp/inference.cpp")
change(java, "generate(String path,byte[] system", "generate(Context c,String path,byte[] system")
change(java, "embedNomic(String path,byte[] text)", "embedNomic(Context c,String path,byte[] text)")
change(java, "generate(file.getAbsolutePath(),system.getBytes", "generate(c,file.getAbsolutePath(),system.getBytes")
change(nomic, "NativeInference.embedNomic(model.getAbsolutePath()", "NativeInference.embedNomic(c,model.getAbsolutePath()")
change(java, " private static native byte[] generate(", """ // Called synchronously by JNI while its sole model lease is held.
 private static void requireUnderLease(Context c,boolean embedding){
  if(c==null)throw new IllegalStateException("Resource context unavailable");
  android.app.ActivityManager manager=c.getSystemService(android.app.ActivityManager.class);
  android.os.PowerManager power=c.getSystemService(android.os.PowerManager.class);
  if(manager==null||power==null)throw new IllegalStateException("Resource telemetry unavailable");
  android.app.ActivityManager.MemoryInfo m=new android.app.ActivityManager.MemoryInfo();
  manager.getMemoryInfo(m);
  long minimum=(embedding?2048L:1536L)*1048576;
  if(m.lowMemory||m.availMem<minimum||(android.os.Build.VERSION.SDK_INT>=29&&power.getCurrentThermalStatus()>=3))
   throw new IllegalStateException("Resource governor denied under model lease");
 }
 private static native byte[] generate(""")
change(cpp, "JNIEnv * env,jclass,jstring jpath", "JNIEnv * env,jclass owner,jobject context,jstring jpath", 2)
anchor = "    TriadeModelLease shared_lease(path);"
s = cpp.read_text()
assert s.count(anchor) == 2
for method, flag in (("NativeInference_generate(", "JNI_FALSE"), ("NativeInference_embedNomic(", "JNI_TRUE")):
    start = s.index(method)
    offset = s.index(anchor, start) + len(anchor)
    check = """
    if(!context)throw std::runtime_error("missing Android context");
    jmethodID admission=env->GetStaticMethodID(owner,"requireUnderLease","(Landroid/content/Context;Z)V");
    if(!admission||env->ExceptionCheck())return nullptr;
    jvalue args[2]{};
    args[0].l=context;
    args[1].z=FLAG;
    env->CallStaticVoidMethodA(owner,admission,args);
    if(env->ExceptionCheck())return nullptr;
""".replace("FLAG", flag)
    s = s[:offset] + check + s[offset:]
assert s.count('GetStaticMethodID(owner,"requireUnderLease"') == 2
assert s.count(anchor) == 2
cpp.write_text(s)
PY
echo H13_JNI_RESOURCE_RECHECK_PATCHED

#!/usr/bin/env bash
# Experimental only. Run after h13-jni-resource-recheck-lab.sh.
set -euo pipefail
cp ../android-os-profiles/h13_pinned_model_file.hpp app/src/main/cpp/
python3 - <<'PY'
from pathlib import Path

cpp = Path("app/src/main/cpp/inference.cpp")
java = Path("app/src/main/java/co/wataboo/triade/standalone/NativeInference.java")
s = cpp.read_text()
anchor = '    TriadeModelLease shared_lease(path);'
assert s.count(anchor) == 2
s = '#include "h13_pinned_model_file.hpp"\n' + s.replace(anchor, '    TriadePinnedModelFile shared_lease(path);')
# The descriptor is retained until after model and context destruction.
assert s.count('llama_model_load_from_file(path.c_str(),mp)') == 2
s = s.replace('llama_model_load_from_file(path.c_str(),mp)', 'llama_model_load_from_file(shared_lease.descriptor_path().c_str(),mp)')
# Authenticate the exact pinned file, using the Android Java SHA implementation.
# No OpenSSL dependency in Android. No second acquisition of the same flock.
guard = '    env->CallStaticVoidMethodA(owner,admission,args);\n    if(env->ExceptionCheck())return nullptr;'
assert s.count(guard) == 2
s = s.replace(guard, guard + '''
    jmethodID verify=env->GetStaticMethodID(owner,"verifyPinnedModel","(Ljava/lang/String;Z)V");
    if(!verify||env->ExceptionCheck())return nullptr;
    jstring pinned=env->NewStringUTF(shared_lease.descriptor_path().c_str());
    if(!pinned||env->ExceptionCheck())return nullptr;
    jvalue identity_args[2]{};
    identity_args[0].l=pinned;
    identity_args[1].z=args[1].z;
    env->CallStaticVoidMethodA(owner,verify,identity_args);
    env->DeleteLocalRef(pinned);
    if(env->ExceptionCheck())return nullptr;
    // Hashing can take time: repeat the resource check before model load.
    env->CallStaticVoidMethodA(owner,admission,args);
    if(env->ExceptionCheck())return nullptr;
''')
cpp.write_text(s)
s = java.read_text()
anchor = ' private static void requireUnderLease(Context c,boolean embedding){'
assert s.count(anchor) == 1
s = s.replace(anchor, ''' private static void verifyPinnedModel(String descriptor,boolean embedding)throws Exception{
  if(descriptor==null||!descriptor.matches("/proc/self/fd/[0-9]+"))
   throw new SecurityException("Invalid pinned descriptor");
  String expected=(embedding?VerifiedModelStore.Model.NOMIC:VerifiedModelStore.Model.QWEN).sha;
  java.io.File pinnedFile=new java.io.File(descriptor);
  long started=android.os.SystemClock.elapsedRealtimeNanos();
  long bytes=pinnedFile.length();
  if(!expected.equals(VerifiedModelStore.digest(pinnedFile)))
   throw new SecurityException("Pinned model SHA-256 mismatch");
  long elapsed=android.os.SystemClock.elapsedRealtimeNanos()-started;
  if(bytes<=0||elapsed<0)throw new IllegalStateException("Invalid pinned measurement");
  android.util.Log.i("TriadePinnedCost","PINNED_SHA_COST model="+(embedding?"nomic":"qwen")+" bytes="+bytes+" elapsed_ns="+elapsed);
 }
''' + anchor)
java.write_text(s)
PY
echo H13_PINNED_MODEL_PATCHED

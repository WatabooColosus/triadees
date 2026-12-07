#!/usr/bin/env bash
# Laboratory only, after h13-pinned-model-lab.sh.
set -euo pipefail
python3 - <<'PY'
from pathlib import Path
root = Path("app/src/main/java/co/wataboo/triade/standalone")
store = root / "VerifiedModelStore.java"
java = root / "NativeInference.java"
cpp = Path("app/src/main/cpp/inference.cpp")

def change(p, old, new):
    s = p.read_text()
    assert s.count(old) == 1, (str(p), old)
    p.write_text(s.replace(old, new))

change(store, '  if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("model directory");\n  File target=new File(folder,m.filename);',
'''  if(!folder.isDirectory()&&!folder.mkdirs()&&!folder.isDirectory())throw new IOException("model directory");
  File target=new File(folder,m.filename);
  // A single native flock covers verification and any atomic replacement.
  return NativeInference.withModelStoreLease(target.getAbsolutePath(),()->acquireUnderLease(c,m,target));
 }
 private static File acquireUnderLease(Context c,Model m,File target)throws Exception{
  File folder=target.getParentFile();''')
change(java, ' private static void verifyPinnedModel(', ''' static native java.io.File withModelStoreLease(String path,java.util.concurrent.Callable<java.io.File> operation)throws Exception;
 private static void verifyPinnedModel(''')
s = cpp.read_text()
assert 'NativeInference_withModelStoreLease' not in s
s += r'''
extern "C" JNIEXPORT jobject JNICALL
Java_co_wataboo_triade_standalone_NativeInference_withModelStoreLease(
 JNIEnv *env,jclass,jstring jpath,jobject operation){
 try{
    if(!jpath||!operation)throw std::runtime_error("invalid store lease arguments");
    const char *raw=env->GetStringUTFChars(jpath,nullptr);
    if(!raw)return nullptr;
    std::string path(raw);env->ReleaseStringUTFChars(jpath,raw);
    TriadeModelLease lease(path);
    jclass callable=env->FindClass("java/util/concurrent/Callable");
    if(!callable||env->ExceptionCheck())return nullptr;
    jmethodID call=env->GetMethodID(callable,"call","()Ljava/lang/Object;");
    if(!call||env->ExceptionCheck())return nullptr;
    jobject result=env->CallObjectMethodA(operation,call,nullptr);
    if(env->ExceptionCheck())return nullptr;
    return result;
 }catch(const std::exception& e){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,e.what());
    return nullptr;
 }catch(...){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,"store lease failure");
    return nullptr;
 }
}
'''
cpp.write_text(s)
PY
echo H13_MODEL_WRITER_PATCHED

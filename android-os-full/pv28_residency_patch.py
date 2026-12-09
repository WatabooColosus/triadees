"""Opt-in generated Android JNI patch; never applied to the public build."""

from pathlib import Path


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("unexpected generated source: " + old[:100])
    return text.replace(old, new, 1)


def patch(root):
    cpp = root / "app/src/main/cpp/inference.cpp"
    s = cpp.read_text()
    s = replace(s, "#include <mutex>", "#include <mutex>\n#include <thread>")
    s = replace(
        s,
        "static std::once_flag backend;",
        """static std::once_flag backend;
// Scope ownership is protected by the existing Qwen/Nomic gate.
// No context or sampler survives a generation.
static bool resident_scope=false;
static std::thread::id resident_owner;
static std::string resident_path;
static std::unique_ptr<llama_model,decltype(&llama_model_free)> resident_model(nullptr,llama_model_free);
static jint resident_loads=0,resident_reuses=0;
extern "C" JNIEXPORT jboolean JNICALL
Java_co_wataboo_triade_standalone_NativeInference_beginResidentScope(JNIEnv*,jclass){
    std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
    if(!lock.owns_lock()||resident_scope)return JNI_FALSE;
    resident_owner=std::this_thread::get_id();
    resident_loads=resident_reuses=0;
    resident_scope=true;
    return JNI_TRUE;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_co_wataboo_triade_standalone_NativeInference_endResidentScope(JNIEnv*,jclass){
    std::lock_guard<std::mutex> lock(gate);
    if(!resident_scope||resident_owner!=std::this_thread::get_id())return JNI_FALSE;
    resident_model.reset();resident_path.clear();
    resident_owner=std::thread::id{};resident_scope=false;
    return JNI_TRUE;
}
extern "C" JNIEXPORT jintArray JNICALL
Java_co_wataboo_triade_standalone_NativeInference_residentSnapshot(JNIEnv* env,jclass){
    std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
    if(!lock.owns_lock())return nullptr;
    jint values[]={resident_scope?1:0,resident_model?1:0,resident_loads,resident_reuses};
    jintArray out=env->NewIntArray(4);
    if(out)env->SetIntArrayRegion(out,0,4,values);
    return out;
}""",
    )
    s = replace(
        s,
        "    std::unique_ptr<llama_model,decltype(&llama_model_free)> model(llama_model_load_from_file(path.c_str(),mp),llama_model_free);\n    if(!model||llama_model_has_encoder(model.get()))throw std::runtime_error(\"model load failed\");",
        """    std::unique_ptr<llama_model,decltype(&llama_model_free)> local_model(nullptr,llama_model_free);
    llama_model* model=nullptr;
    if(resident_scope){
        if(resident_owner!=std::this_thread::get_id())
            throw std::runtime_error("resident model reserved");
        if(resident_model){
            if(path!=resident_path)throw std::runtime_error("resident model path changed");
            model=resident_model.get();resident_reuses++;
        }else{
            local_model.reset(llama_model_load_from_file(path.c_str(),mp));
            if(!local_model||llama_model_has_encoder(local_model.get()))
                throw std::runtime_error("model load failed");
            resident_path=path;resident_model=std::move(local_model);
            model=resident_model.get();resident_loads++;
        }
    }else{
        local_model.reset(llama_model_load_from_file(path.c_str(),mp));
        model=local_model.get();
    }
    if(!model||llama_model_has_encoder(model))throw std::runtime_error("model load failed");""",
    )
    # Only the Qwen section uses the borrowed pointer; Nomic keeps its RAII owner.
    start = s.index("Java_co_wataboo_triade_standalone_NativeInference_generate(")
    end = s.index("Java_co_wataboo_triade_standalone_NativeInference_embedNomic(")
    prefix, qwen, suffix = s[:start], s[start:end], s[end:]
    for old, new in (
        ("llama_model_get_vocab(model.get())", "llama_model_get_vocab(model)"),
        ("llama_model_chat_template(model.get(),", "llama_model_chat_template(model,"),
        ("llama_init_from_model(model.get(),cp)", "llama_init_from_model(model,cp)"),
    ):
        qwen = replace(qwen, old, new)
    suffix = replace(
        suffix,
        "    std::lock_guard<std::mutex> lock(gate);",
        '    std::lock_guard<std::mutex> lock(gate);\n    if(resident_scope)throw std::runtime_error("Qwen scope reserved");',
    )
    suffix = replace(
        suffix,
        "return lock.owns_lock()?0:1;",
        "return lock.owns_lock()&&!resident_scope?0:1;",
    )
    cpp.write_text(prefix + qwen + suffix)
    java = root / "app/src/main/java/co/wataboo/triade/standalone/NativeInference.java"
    s = java.read_text()
    s = replace(
        s,
        " static native int engineStateNative();",
        """ static native int engineStateNative();
 static native boolean beginResidentScope();
 static native boolean endResidentScope();
 static native int[] residentSnapshot();""",
    )
    java.write_text(s)


if __name__ == "__main__":
    patch(Path("."))

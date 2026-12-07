// Appended to inference.cpp: share its gate and backend with Qwen.
#include <cmath>

extern "C" JNIEXPORT jfloatArray JNICALL
Java_co_wataboo_triade_standalone_NativeInference_embedNomic(
 JNIEnv * env,jclass,jstring jpath,jbyteArray jtext) {
 try {
    std::lock_guard<std::mutex> lock(gate);
    if(!jpath||!jtext)throw std::runtime_error("invalid embedding arguments");
    const int size=env->GetArrayLength(jtext);
    if(size<1||size>4096)throw std::runtime_error("embedding byte limit");
    const char * raw=env->GetStringUTFChars(jpath,nullptr);
    if(!raw)return nullptr;
    std::string path(raw);env->ReleaseStringUTFChars(jpath,raw);
    std::string text(size,'\0');
    env->GetByteArrayRegion(jtext,0,size,reinterpret_cast<jbyte*>(&text[0]));
    if(env->ExceptionCheck())return nullptr;
    if(text.find('\0')!=std::string::npos)throw std::runtime_error("invalid embedding input");
    std::call_once(backend,[]{llama_backend_init();});
    auto mp=llama_model_default_params();mp.n_gpu_layers=0;
    std::unique_ptr<llama_model,decltype(&llama_model_free)> model(
        llama_model_load_from_file(path.c_str(),mp),llama_model_free);
    if(!model||llama_model_n_embd_out(model.get())!=768)
        throw std::runtime_error("unexpected embedding model dimension");
    const auto * vocab=llama_model_get_vocab(model.get());
    int n=-llama_tokenize(vocab,text.data(),size,nullptr,0,true,false);
    if(n<1||n>512)throw std::runtime_error("embedding token limit");
    std::vector<llama_token> tokens(n);
    if(llama_tokenize(vocab,text.data(),size,tokens.data(),n,true,false)!=n)
        throw std::runtime_error("embedding tokenization failed");
    auto cp=llama_context_default_params();
    cp.n_ctx=512;cp.n_batch=512;cp.n_ubatch=512;
    cp.n_threads=2;cp.n_threads_batch=2;
    cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_MEAN;
    auto deadline=Clock::now()+std::chrono::seconds(120);
    cp.abort_callback=expired;cp.abort_callback_data=&deadline;
    std::unique_ptr<llama_context,decltype(&llama_free)> ctx(
        llama_init_from_model(model.get(),cp),llama_free);
    if(!ctx||llama_pooling_type(ctx.get())!=LLAMA_POOLING_TYPE_MEAN)
        throw std::runtime_error("embedding context or pooling unavailable");
    std::unique_ptr<llama_batch_ext,decltype(&llama_batch_ext_free)> batch(
        llama_batch_ext_init(ctx.get()),llama_batch_ext_free);
    if(!batch)throw std::runtime_error("embedding batch unavailable");
    for(int i=0;i<n;i++){
        int idx=llama_batch_ext_add_token(batch.get(),0,tokens[i]);
        llama_pos pos=i;
        if(idx<0||!llama_batch_ext_set_pos(batch.get(),idx,&pos)
           ||!llama_batch_ext_set_output_embd(batch.get(),idx,true))
            throw std::runtime_error("invalid embedding batch");
    }
    auto type=llama_model_has_encoder(model.get())
        ? LLAMA_PROCESS_TYPE_ENCODE : LLAMA_PROCESS_TYPE_DECODE;
    if(expired(&deadline)||llama_process(ctx.get(),type,batch.get())!=0||expired(&deadline))
        throw std::runtime_error("embedding processing failed");
    const float * values=llama_get_embeddings_seq(ctx.get(),0);
    if(!values)throw std::runtime_error("pooled vector unavailable");
    double squared=0;
    for(int i=0;i<768;i++){
        if(!std::isfinite(values[i]))throw std::runtime_error("nonfinite embedding");
        squared+=static_cast<double>(values[i])*values[i];
    }
    if(!std::isfinite(squared)||squared<=0)throw std::runtime_error("invalid vector norm");
    std::vector<jfloat> vector(768);
    for(int i=0;i<768;i++)vector[i]=static_cast<float>(values[i]/std::sqrt(squared));
    jfloatArray out=env->NewFloatArray(768);
    if(out)env->SetFloatArrayRegion(out,0,768,vector.data());
    return out;
 }catch(const std::exception & e){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,e.what());
    return nullptr;
 }catch(...){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,"native embedding failure");
    return nullptr;
 }
}


// Snapshot only: both existing native callers hold gate until their
// local model/context destructors finish. Busy does not identify a model;
// empty describes this instant, never a reservation or execution permit.
extern "C" JNIEXPORT jint JNICALL
Java_co_wataboo_triade_standalone_NativeInference_engineStateNative(JNIEnv*,jclass){
    try {
        std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
        return lock.owns_lock()?0:1;
    } catch(...) {
        return -1;
    }
}

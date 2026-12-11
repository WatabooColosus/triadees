// Derived from the existing Tríade Android inference-bootstrap.sh implementation.
// Same llama.cpp revision, CPU limits, chat template, decoder and greedy sampler.
// A small C ABI replaces JNI for this isolated Rust laboratory.
#include "llama.h"
#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
#include "ggml-backend.h"
#endif
#include <chrono>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <exception>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

static std::mutex gate;
static std::once_flag backend;
using Clock = std::chrono::steady_clock;
using ModelPtr=std::unique_ptr<llama_model,decltype(&llama_model_free)>;
static ModelPtr cached(nullptr,llama_model_free);
static std::string cached_path;
static Clock::time_point idle_since;
static int32_t resident_loads=0,resident_reuses=0;
static void clear_cache(){cached.reset();cached_path.clear();}
static void expire_cache(){
    if(cached && Clock::now()-idle_since>=std::chrono::seconds(60))clear_cache();
}
// Observed cache state/counters, or explicit unload; never loads a model.
extern "C" int32_t triade_llama_resident_control_v1(int32_t op) noexcept {
    try {
        std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
        if(!lock.owns_lock())return -2;
        expire_cache();
        switch(op){
            case 0:return cached?1:0;
            case 1:clear_cache();return 0;
            case 2:return resident_loads;
            case 3:return resident_reuses;
            default:return -1;
        }
    }catch(...){return -3;}
}
static bool expired(void *data) {
    return Clock::now() > *static_cast<Clock::time_point *>(data);
}
static void fill(llama_batch_ext *b, const llama_token *tokens, int count, llama_pos offset) {
    llama_batch_ext_clear(b);
    for (int i = 0; i < count; i++) {
        int idx = llama_batch_ext_add_token(b, 0, tokens[i]);
        llama_pos pos = offset + i;
        llama_batch_ext_set_pos(b, idx, &pos);
    }
    llama_batch_ext_set_output_logits(b, count - 1, true);
}

static int32_t generate_impl(
    const char *path, const char *system, const char *prompt,
    int32_t max_tokens, uint8_t *out, size_t capacity, int32_t *stats, bool retain, int32_t benchmark_layers=0, bool compatibility=false) noexcept {
    const char* stage = "admission";
    try {
        std::unique_lock<std::mutex> lock(gate, std::try_to_lock);
        if (!lock.owns_lock()) return -2;
        if (!path || !system || !prompt || !out || !stats ||
            max_tokens < 1 || max_tokens > 96 || capacity < 1 || capacity > 65536)
            return -1;
        std::string sys(system), question(prompt);
        if (sys.empty() || question.empty() || sys.size() + question.size() > 4096 ||
            sys.find("<|") != std::string::npos || question.find("<|") != std::string::npos)
            return -1;
        expire_cache();
        if(cached&&(!retain||cached_path!=path)){clear_cache();return -8;}
        stage = "backend_init";
        std::call_once(backend, [] { llama_backend_init(); });
        auto mp = llama_model_default_params();
        mp.n_gpu_layers = 0;
#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
        // Explicit device selection: the benchmark never silently selects
        // a different accelerator. Product builds keep their original CPU path.
        ggml_backend_dev_t devices[2]={nullptr,nullptr};
        if(benchmark_layers!=0){
            if(retain)return -1;
#ifdef TRIADE_HTP_BENCH
            devices[0]=ggml_backend_dev_by_name("HTP0");
#else
            for(size_t index=0;index<ggml_backend_dev_count();++index){
                auto dev=ggml_backend_dev_get(index);
                auto reg=ggml_backend_dev_backend_reg(dev);
                if(reg&&std::string(ggml_backend_reg_name(reg))=="Vulkan"){devices[0]=dev;break;}
            }
#endif
            if(!devices[0])return -9;
            mp.n_gpu_layers=benchmark_layers;
        }
        mp.devices=devices;
#else
        if(benchmark_layers!=0)return -9;
#endif
        // Move ownership out while decoding. On every error the local
        // RAII owner frees the model; only a successful call can restore it.
        ModelPtr model(nullptr,llama_model_free);
        if(cached){
            model=std::move(cached);cached_path.clear();
            if(resident_reuses==INT32_MAX)return -8;
            ++resident_reuses;
        }else{
            stage = "model_load";
            model.reset(llama_model_load_from_file(path,mp));
            if(retain&&model){
                if(resident_loads==INT32_MAX)return -8;
                ++resident_loads;
            }
        }
        if (!model || llama_model_has_encoder(model.get())) return -3;
        stage = "tokenize";
        auto vocab = llama_model_get_vocab(model.get());
        const char *tmpl = llama_model_chat_template(model.get(), nullptr);
        if (!tmpl) return -3;
        const llama_chat_message messages[] = {{"system", sys.c_str()}, {"user", question.c_str()}};
        int n = llama_chat_apply_template(tmpl, messages, 2, true, nullptr, 0);
        if (n <= 0 || n > 16384) return -4;
        std::vector<char> formatted(n + 1);
        int written = llama_chat_apply_template(tmpl, messages, 2, true, formatted.data(), formatted.size());
        if (written <= 0 || written > n) return -4;
        n = -llama_tokenize(vocab, formatted.data(), written, nullptr, 0, false, true);
        if (n < 1 || n > 512) return -4;
        std::vector<llama_token> tokens(n);
        if (llama_tokenize(vocab, formatted.data(), written, tokens.data(), n, false, true) != n)
            return -4;
        auto cp = llama_context_default_params();
#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
        if(compatibility)cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;
#endif
        cp.n_ctx = 1024; cp.n_batch = 512; cp.n_ubatch = 128;
        cp.n_threads = 2; cp.n_threads_batch = 2;
#ifdef TRIADE_HTP_BENCH
        // Match the bounded physical HTP experiments, not the product profile.
        cp.n_ubatch=32;
#endif
        auto deadline = Clock::now() + std::chrono::seconds(120);
        cp.abort_callback = expired; cp.abort_callback_data = &deadline;
        stage = "context_init";
        std::unique_ptr<llama_context, decltype(&llama_free)> ctx(llama_init_from_model(model.get(), cp), llama_free);
        if (!ctx) return -3;
        stage = "sampler_init";
        std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
            llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
        if (!sampler) return -3;
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_greedy());
        stage = "batch_init";
        std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
        if (!batch) return -3;
        fill(batch.get(), tokens.data(), n, 0);
        std::string answer;
        int generated = 0, pos = n;
        for (int i = 0; i < max_tokens; i++) {
            stage = "decode";
            if (expired(&deadline) || llama_process(ctx.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get()) != 0)
                return -5;
            stage = "sample";
            auto token = llama_sampler_sample(sampler.get(), ctx.get(), -1);
            if (llama_vocab_is_eog(vocab, token)) break;
            char piece[4096];
            int len = llama_token_to_piece(vocab, token, piece, sizeof(piece), 0, false);
            if (len < 0 || len > static_cast<int>(sizeof(piece)) ||
                answer.size() + static_cast<size_t>(len) > capacity) return -6;
            answer.append(piece, len);
            generated++;
            fill(batch.get(), &token, 1, pos++);
        }
        if (generated < 1 || answer.empty()) return -6;
        std::memcpy(out, answer.data(), answer.size());
        stats[0] = n; stats[1] = generated; stats[2] = 2; stats[3] = benchmark_layers; stats[4] = 1024;
        // Destroy objects referencing model before making it idle.
        batch.reset();sampler.reset();ctx.reset();
        if(retain){cached_path=path;cached=std::move(model);idle_since=Clock::now();}
        return static_cast<int32_t>(answer.size());
    } catch (const std::exception& e) {
#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
        std::fprintf(stderr,"BENCH_EXCEPTION stage=%s what=%.512s\n",stage,e.what());
#else
        (void)stage;
        (void)e;
#endif
        return -7;
    } catch (...) {
#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
        std::fprintf(stderr,"BENCH_EXCEPTION stage=%s what=unknown\n",stage);
#endif
        return -7;
    }
}

extern "C" int32_t triade_llama_generate_v1(const char* p,const char* s,const char* q,int32_t n,uint8_t* o,size_t c,int32_t* st) noexcept {
    return generate_impl(p,s,q,n,o,c,st,false);
}
extern "C" int32_t triade_llama_generate_resident_v1(const char* p,const char* s,const char* q,int32_t n,uint8_t* o,size_t c,int32_t* st) noexcept {
    return generate_impl(p,s,q,n,o,c,st,true);
}

#if defined(TRIADE_VULKAN_BENCH) || defined(TRIADE_HTP_BENCH)
extern "C" int32_t triade_llama_benchmark_v1(const char* p,const char* s,const char* q,int32_t n,uint8_t* o,size_t c,int32_t* st,int32_t gpu) noexcept {
    if(gpu!=0&&gpu!=1)return -1;
    return generate_impl(p,s,q,n,o,c,st,false,gpu==1?-1:0);
}
extern "C" int32_t triade_llama_profile_v1(const char* p,const char* s,const char* q,int32_t n,uint8_t* o,size_t c,int32_t* st,int32_t layers,int32_t compatibility) noexcept {
    if((layers< -1||layers>24)||(compatibility!=0&&compatibility!=1))return -1;
    return generate_impl(p,s,q,n,o,c,st,false,layers,compatibility==1);
}
#endif

// One-shot OpenCL public loader probe. No model, no vendor path bypass.
#define CL_TARGET_OPENCL_VERSION 120
#include <CL/cl.h>
#include <dlfcn.h>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <string>
#include <vector>
#include "opencl_identity.h"

struct Api {
    void* lib=nullptr;
#define FN(n) decltype(&::n) n=nullptr
    FN(clGetPlatformIDs); FN(clGetDeviceIDs); FN(clGetDeviceInfo);
    FN(clCreateContext); FN(clCreateCommandQueue); FN(clCreateProgramWithSource);
    FN(clBuildProgram); FN(clCreateKernel); FN(clCreateBuffer);
    FN(clSetKernelArg); FN(clEnqueueNDRangeKernel); FN(clEnqueueReadBuffer);
    FN(clReleaseMemObject); FN(clReleaseKernel); FN(clReleaseProgram);
    FN(clReleaseCommandQueue); FN(clReleaseContext);
#undef FN
    bool open(){
#ifdef __ANDROID__
        lib=dlopen("libOpenCL.so",RTLD_NOW|RTLD_LOCAL);
#else
        lib=dlopen("libOpenCL.so.1",RTLD_NOW|RTLD_LOCAL);
#endif
        if(!lib)return false;
#define LOAD(n) n=reinterpret_cast<decltype(n)>(dlsym(lib,#n));if(!n)return false
        LOAD(clGetPlatformIDs);LOAD(clGetDeviceIDs);LOAD(clGetDeviceInfo);
        LOAD(clCreateContext);LOAD(clCreateCommandQueue);LOAD(clCreateProgramWithSource);
        LOAD(clBuildProgram);LOAD(clCreateKernel);LOAD(clCreateBuffer);
        LOAD(clSetKernelArg);LOAD(clEnqueueNDRangeKernel);LOAD(clEnqueueReadBuffer);
        LOAD(clReleaseMemObject);LOAD(clReleaseKernel);LOAD(clReleaseProgram);
        LOAD(clReleaseCommandQueue);LOAD(clReleaseContext);
#undef LOAD
        return true;
    }
    ~Api(){if(lib)dlclose(lib);}
};
struct Objects {
    Api& a; cl_context ctx=nullptr;cl_command_queue queue=nullptr;
    cl_program program=nullptr;cl_kernel kernel=nullptr;cl_mem buffer=nullptr;
    ~Objects(){
        if(buffer){a.clReleaseMemObject(buffer);}
        if(kernel){a.clReleaseKernel(kernel);}
        if(program){a.clReleaseProgram(program);}
        if(queue){a.clReleaseCommandQueue(queue);}
        if(ctx){a.clReleaseContext(ctx);}
    }
};
static std::string info(Api& a,cl_device_id d,cl_device_info key){
    char s[256]={};size_t n=0;
    if(a.clGetDeviceInfo(d,key,sizeof(s),s,&n)!=CL_SUCCESS||n==0||n>sizeof(s)||s[n-1]!=0)return "unknown";
    std::string result(s);
    for(char& c:result)if(c<32||c>126||c=='"')c='_';
    return result;
}
static void emit(std::string* receipt,const char* value){
    if(receipt){*receipt=value;}else{std::puts(value);}
}
static bool exact_info(Api& a,cl_device_id d,cl_device_info key,std::string& result){
    char s[256]={};size_t n=0;
    if(a.clGetDeviceInfo(d,key,sizeof(s),s,&n)!=CL_SUCCESS||n<2||n>sizeof(s)||s[n-1]!=0)return false;
    for(size_t i=0;i<n-1;++i)if(static_cast<unsigned char>(s[i])<32||static_cast<unsigned char>(s[i])>126)return false;
    result.assign(s,n-1);
    return result!="unknown";
}
static int run(bool cpu_test,std::string* receipt=nullptr,triade::diagnostic::OpenClIdentity* identity=nullptr){
    Api a;
    if(!a.open()){emit(receipt,"OPENCL_NOT_VERIFIED reason=loader_or_symbols");return 2;}
    cl_uint np=0;
    if(a.clGetPlatformIDs(0,nullptr,&np)!=CL_SUCCESS||np==0||np>32){emit(receipt,"OPENCL_NOT_VERIFIED reason=platform");return 3;}
    std::vector<cl_platform_id> platforms(np);
    if(a.clGetPlatformIDs(np,platforms.data(),nullptr)!=CL_SUCCESS)return 3;
    const cl_device_type requested=cpu_test?CL_DEVICE_TYPE_CPU:CL_DEVICE_TYPE_GPU;
    cl_device_id dev=nullptr;
    for(auto platform:platforms){
        if(identity){
            cl_uint count=0;
            const auto code=a.clGetDeviceIDs(platform,CL_DEVICE_TYPE_GPU,0,nullptr,&count);
            if(code==CL_DEVICE_NOT_FOUND)continue;
            if(code!=CL_SUCCESS||count!=1||dev)return 4;
            if(a.clGetDeviceIDs(platform,CL_DEVICE_TYPE_GPU,1,&dev,nullptr)!=CL_SUCCESS||!dev)return 4;
        }else{
            if(a.clGetDeviceIDs(platform,requested,1,&dev,nullptr)==CL_SUCCESS&&dev)break;
            dev=nullptr;
        }
    }
    if(!dev){emit(receipt,"OPENCL_NOT_VERIFIED reason=requested_device_absent");return 4;}
    cl_device_type actual=0;cl_bool available=CL_FALSE,compiler=CL_FALSE;
    if(a.clGetDeviceInfo(dev,CL_DEVICE_TYPE,sizeof(actual),&actual,nullptr)!=CL_SUCCESS||
       !(actual&requested)||a.clGetDeviceInfo(dev,CL_DEVICE_AVAILABLE,sizeof(available),&available,nullptr)!=CL_SUCCESS||
       a.clGetDeviceInfo(dev,CL_DEVICE_COMPILER_AVAILABLE,sizeof(compiler),&compiler,nullptr)!=CL_SUCCESS||
       !available||!compiler){emit(receipt,"OPENCL_NOT_VERIFIED reason=device_capability");return 5;}
    if(identity&&(actual!=CL_DEVICE_TYPE_GPU||
        !exact_info(a,dev,CL_DEVICE_NAME,identity->device)||
        !exact_info(a,dev,CL_DRIVER_VERSION,identity->driver)||
        identity->device.find("Adreno")==std::string::npos))return 5;
    Objects o{a};cl_int err=0;
    o.ctx=a.clCreateContext(nullptr,1,&dev,nullptr,nullptr,&err);
    if(!o.ctx||err!=CL_SUCCESS)return 6;
    o.queue=a.clCreateCommandQueue(o.ctx,dev,0,&err);
    if(!o.queue||err!=CL_SUCCESS)return 6;
    const char* source="__kernel void sums(__global int* out,int x,int y){uint i=get_global_id(0);out[i]=x+y+(int)i;}";
    o.program=a.clCreateProgramWithSource(o.ctx,1,&source,nullptr,&err);
    if(!o.program||err!=CL_SUCCESS||a.clBuildProgram(o.program,1,&dev,"-cl-std=CL1.2",nullptr,nullptr)!=CL_SUCCESS)return 7;
    o.kernel=a.clCreateKernel(o.program,"sums",&err);
    if(!o.kernel||err!=CL_SUCCESS)return 7;
    cl_int values[64]={},x=20,y=22;
    o.buffer=a.clCreateBuffer(o.ctx,CL_MEM_WRITE_ONLY,sizeof(values),nullptr,&err);
    if(!o.buffer||err!=CL_SUCCESS)return 8;
    if(a.clSetKernelArg(o.kernel,0,sizeof(o.buffer),&o.buffer)!=CL_SUCCESS||
       a.clSetKernelArg(o.kernel,1,sizeof(x),&x)!=CL_SUCCESS||
       a.clSetKernelArg(o.kernel,2,sizeof(y),&y)!=CL_SUCCESS)return 8;
    size_t count=64;
    if(a.clEnqueueNDRangeKernel(o.queue,o.kernel,1,nullptr,&count,nullptr,0,nullptr,nullptr)!=CL_SUCCESS||
       a.clEnqueueReadBuffer(o.queue,o.buffer,CL_TRUE,0,sizeof(values),values,0,nullptr,nullptr)!=CL_SUCCESS)return 9;
    for(int j=0;j<64;++j)if(values[j]!=42+j){emit(receipt,"OPENCL_NOT_VERIFIED reason=incorrect_compute");return 10;}
    char result[960]={};
    int size=std::snprintf(result,sizeof(result),"OPENCL_COMPUTE_PASS device_type=%s vectors=64 first=%d last=%d name=\"%s\" vendor=\"%s\" driver=\"%s\" version=\"%s\" inference=false\n",
        cpu_test?"CPU":"GPU",values[0],values[63],info(a,dev,CL_DEVICE_NAME).c_str(),info(a,dev,CL_DEVICE_VENDOR).c_str(),
        info(a,dev,CL_DRIVER_VERSION).c_str(),info(a,dev,CL_DEVICE_VERSION).c_str());
    if(size<0||size>=int(sizeof(result))){emit(receipt,"OPENCL_NOT_VERIFIED reason=receipt_size");return 11;}
    emit(receipt,result);
    return 0;
}
#ifdef TRIADE_OPENCL_IDENTITY
bool triade::diagnostic::preflight_opencl(OpenClIdentity& result) noexcept {
    result={};
    try{
        OpenClIdentity observed;
        std::string receipt;
        if(run(false,&receipt,&observed)!=0)return false;
        result=std::move(observed);
        return true;
    }catch(...){return false;}
}
#elif defined(TRIADE_OPENCL_JNI)
#include <jni.h>
extern "C" JNIEXPORT jstring JNICALL
Java_co_wataboo_triade_cognitivelab_GpuProbeService_openclProbe(JNIEnv* env,jclass){
    std::string receipt;
    try{
        int code=run(false,&receipt);
        if(receipt.empty())receipt="OPENCL_NOT_VERIFIED reason=compute_stage code="+std::to_string(code);
        if(code!=0&&receipt.rfind("OPENCL_COMPUTE_PASS",0)==0)receipt="OPENCL_NOT_VERIFIED reason=invalid_result";
    }catch(...){receipt="OPENCL_NOT_VERIFIED reason=native_exception";}
    return env->NewStringUTF(receipt.c_str());
}
#else
int main(int argc,char** argv){
#ifdef __ANDROID__
    (void)argv;
#endif
    if(argc==1)return run(false);
#ifndef __ANDROID__
    if(argc==2&&std::strcmp(argv[1],"--cpu-test")==0)return run(true);
#endif
    return 1;
}

#endif

#include <jni.h>
#include <stdint.h>
#include <stddef.h>
typedef int32_t (*platform_read)(void*,int64_t*);
typedef struct {JNIEnv* env;jobject self;jmethodID method;} platform_context;
static int32_t read_platform(void* opaque,int64_t* out){
    platform_context* ctx=(platform_context*)opaque;
    JNIEnv* env=ctx->env;
    jlongArray array=(jlongArray)(*env)->CallObjectMethod(env,ctx->self,ctx->method);
    if((*env)->ExceptionCheck(env)){(*env)->ExceptionClear(env);return -1;}
    if(!array)return -1;
    if((*env)->GetArrayLength(env,array)!=2){(*env)->DeleteLocalRef(env,array);return -1;}
    jlong values[2];(*env)->GetLongArrayRegion(env,array,0,2,values);
    (*env)->DeleteLocalRef(env,array);
    if((*env)->ExceptionCheck(env)){(*env)->ExceptionClear(env);return -1;}
    out[0]=values[0];out[1]=values[1];return 0;
}
static int platform_init(JNIEnv* env,jobject self,platform_context* ctx){
    jclass cls=(*env)->GetObjectClass(env,self);
    if(!cls)return -1;
    jmethodID method=(*env)->GetMethodID(env,cls,"platformReading","()[J");
    (*env)->DeleteLocalRef(env,cls);
    if(!method||(*env)->ExceptionCheck(env))return -1;
    *ctx=(platform_context){env,self,method};return 0;
}
extern int32_t triade_cognitive_call_android(const uint8_t*, size_t, int32_t, int32_t,
    const uint8_t*, size_t, const uint8_t*, size_t,void*,platform_read);

JNIEXPORT jint JNICALL Java_co_wataboo_triade_h1385_Bridge_callNative(
    JNIEnv *env, jobject self, jbyteArray root, jint op, jboolean authorized,
    jbyteArray ref, jbyteArray input) {
    if (authorized != JNI_TRUE) return -1;
    if (!root || !ref || !input) return -2;
    jsize n=(*env)->GetArrayLength(env,root);
    jsize r=(*env)->GetArrayLength(env,ref);
    jsize i=(*env)->GetArrayLength(env,input);
    if(n<1||n>1024||r<0||r>96||i<0||i>2048) return -2;
    uint8_t rb[1024],fb[96],ib[2048];
    (*env)->GetByteArrayRegion(env,root,0,n,(jbyte*)rb);
    if((*env)->ExceptionCheck(env)) return -2;
    (*env)->GetByteArrayRegion(env,ref,0,r,(jbyte*)fb);
    if((*env)->ExceptionCheck(env)) return -2;
    (*env)->GetByteArrayRegion(env,input,0,i,(jbyte*)ib);
    if((*env)->ExceptionCheck(env)) return -2;
    platform_context ctx;if(platform_init(env,self,&ctx)!=0)return -2;
    return triade_cognitive_call_android(rb,(size_t)n,op,1,fb,(size_t)r,ib,(size_t)i,&ctx,read_platform);
}


extern int64_t triade_cognitive_pulse_android(const uint8_t*,size_t,int32_t,int64_t,int64_t,int32_t,int32_t,int32_t,int32_t,int32_t,void*,platform_read);
JNIEXPORT jlong JNICALL Java_co_wataboo_triade_h1385_Bridge_pulseNative(
 JNIEnv *env,jobject self,jbyteArray root,jint op,jlong now,jlong ram,jint thermal,jint battery,jint plugged,jboolean low){
 if(!root)return -2;
 jsize len=(*env)->GetArrayLength(env,root);if(len<1||len>1024)return -2;
 uint8_t data[1024];(*env)->GetByteArrayRegion(env,root,0,len,(jbyte*)data);
 if((*env)->ExceptionCheck(env))return -2;
 platform_context ctx;if(platform_init(env,self,&ctx)!=0)return -2;
 // This APK has no inference engine: residency is empty by construction.
 return triade_cognitive_pulse_android(data,(size_t)len,op,now,ram,thermal,battery,plugged,low,0,&ctx,read_platform);
}

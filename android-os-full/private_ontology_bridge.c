#include <jni.h>
#include <stdint.h>
#include <stddef.h>
extern int32_t triade_private_ontology_v1(const uint8_t*,size_t,int32_t,int32_t);
JNIEXPORT jint JNICALL Java_co_wataboo_triade_rustcore_PrivateOntology_callNative(
 JNIEnv *env,jclass cls,jbyteArray path,jint op,jboolean authorized){
 (void)cls;
 if(authorized!=JNI_TRUE)return -1;
 if(!path||op<0||op>4)return -2;
 jsize n=(*env)->GetArrayLength(env,path);
 if(n<1||n>1024)return -2;
 uint8_t b[1024];
 (*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)b);
 if((*env)->ExceptionCheck(env))return -2;
 return triade_private_ontology_v1(b,(size_t)n,op,1);
}

typedef int32_t (*platform_read)(void*,int64_t*);
typedef struct {JNIEnv* env;jobject self;jmethodID method;} platform_context;
static int32_t read_platform(void* opaque,int64_t* out){
 platform_context* ctx=(platform_context*)opaque;JNIEnv* env=ctx->env;
 jlongArray a=(jlongArray)(*env)->CallObjectMethod(env,ctx->self,ctx->method);
 if((*env)->ExceptionCheck(env)){(*env)->ExceptionClear(env);return -1;}
 if(!a)return -1;
 if((*env)->GetArrayLength(env,a)!=2){(*env)->DeleteLocalRef(env,a);return -1;}
 jlong v[2];(*env)->GetLongArrayRegion(env,a,0,2,v);(*env)->DeleteLocalRef(env,a);
 if((*env)->ExceptionCheck(env)){(*env)->ExceptionClear(env);return -1;}
 out[0]=v[0];out[1]=v[1];return 0;
}
extern int64_t triade_cognitive_pulse_android(const uint8_t*,size_t,int32_t,int64_t,int64_t,int32_t,int32_t,int32_t,int32_t,int32_t,void*,platform_read);
extern int32_t triade_dashboard(const uint8_t*,size_t,int64_t*,size_t);
JNIEXPORT jlong JNICALL Java_co_wataboo_triade_ResidentRust_pulseNative(JNIEnv* env,jobject self,jbyteArray path,jint op,jlong now,jlong ram,jint thermal,jint battery,jint plug,jboolean low){
 if(!path||op<0||op>4)return -2;
 jsize n=(*env)->GetArrayLength(env,path);if(n<1||n>1024)return -2;
 uint8_t bytes[1024];(*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env))return -2;
 jclass cls=(*env)->GetObjectClass(env,self);if(!cls)return -2;
 jmethodID method=(*env)->GetMethodID(env,cls,"platformReading","()[J");(*env)->DeleteLocalRef(env,cls);
 if(!method||(*env)->ExceptionCheck(env))return -2;
 platform_context ctx={env,self,method};
 // Existing model engine is not connected to this observer; unknown residency.
 return triade_cognitive_pulse_android(bytes,n,op,now,ram,thermal,battery,plug,low,2,&ctx,read_platform);
}
JNIEXPORT jlongArray JNICALL Java_co_wataboo_triade_ResidentRust_dashboardNative(JNIEnv* env,jclass cls,jbyteArray path){
 (void)cls;if(!path)return NULL;
 jsize n=(*env)->GetArrayLength(env,path);if(n<1||n>1024)return NULL;
 uint8_t bytes[1024];int64_t values[18];(*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env)||triade_dashboard(bytes,n,values,18)!=0)return NULL;
 jlongArray a=(*env)->NewLongArray(env,18);
 if(a)(*env)->SetLongArrayRegion(env,a,0,18,(const jlong*)values);
 return a;
}

extern int32_t triade_resident_curriculum_v132(const uint8_t*,size_t,int32_t,int32_t,int64_t,int64_t,int64_t,int32_t,int32_t,int32_t,int32_t);
JNIEXPORT jint JNICALL Java_co_wataboo_triade_ResidentRust_curriculumNative(JNIEnv* env,jclass cls,jbyteArray path,jint id,jboolean authorized,jlong now,jlong sampled,jlong ram,jint thermal,jint battery,jint plug,jboolean low){
 (void)cls;if(authorized!=JNI_TRUE)return -1;
 if(!path||id<1||id>2)return -2;
 jsize n=(*env)->GetArrayLength(env,path);if(n<1||n>1024)return -2;
 uint8_t bytes[1024];(*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env))return -2;
 return triade_resident_curriculum_v132(bytes,n,id,1,now,sampled,ram,thermal,battery,plug,low?1:0);
}

extern int32_t triade_resident_needs_v132(const uint8_t*,size_t,int64_t*,size_t,int32_t);
JNIEXPORT jlongArray JNICALL Java_co_wataboo_triade_ResidentRust_needsNative(JNIEnv* env,jclass cls,jbyteArray path,jboolean authorized){
 (void)cls;if(authorized!=JNI_TRUE||!path)return NULL;
 jsize n=(*env)->GetArrayLength(env,path);if(n<1||n>1024)return NULL;
 uint8_t bytes[1024];int64_t values[8];(*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env)||triade_resident_needs_v132(bytes,n,values,8,1)!=0)return NULL;
 jlongArray a=(*env)->NewLongArray(env,8);
 if(a)(*env)->SetLongArrayRegion(env,a,0,8,(const jlong*)values);
 return a;
}

extern int32_t triade_resident_symbolic_preview_v133(const uint8_t*,size_t,const uint8_t*,size_t,int64_t*,size_t,int32_t);
JNIEXPORT jlongArray JNICALL Java_co_wataboo_triade_ResidentRust_previewNative(JNIEnv* env,jclass cls,jbyteArray path,jbyteArray question,jboolean authorized){
 (void)cls;if(authorized!=JNI_TRUE||!path||!question)return NULL;
 jsize n=(*env)->GetArrayLength(env,path),q=(*env)->GetArrayLength(env,question);
 if(n<1||n>1024||q<1||q>512)return NULL;
 uint8_t bytes[1024],input[512];int64_t values[3];
 (*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env))return NULL;
 (*env)->GetByteArrayRegion(env,question,0,q,(jbyte*)input);
 if((*env)->ExceptionCheck(env)||triade_resident_symbolic_preview_v133(bytes,n,input,q,values,3,1)!=0)return NULL;
 jlongArray a=(*env)->NewLongArray(env,3);
 if(a)(*env)->SetLongArrayRegion(env,a,0,3,(const jlong*)values);
 return a;
}

extern int32_t triade_resident_route_v134(const uint8_t*,size_t,const uint8_t*,size_t,int64_t*,size_t,int32_t);
JNIEXPORT jlongArray JNICALL Java_co_wataboo_triade_ResidentRust_routeNative(JNIEnv* env,jclass cls,jbyteArray path,jbyteArray question,jboolean authorized){
 (void)cls;if(authorized!=JNI_TRUE||!path||!question)return NULL;
 jsize n=(*env)->GetArrayLength(env,path),q=(*env)->GetArrayLength(env,question);
 if(n<1||n>1024||q<1||q>512)return NULL;
 uint8_t bytes[1024],input[512];int64_t values[5];
 (*env)->GetByteArrayRegion(env,path,0,n,(jbyte*)bytes);
 if((*env)->ExceptionCheck(env))return NULL;
 (*env)->GetByteArrayRegion(env,question,0,q,(jbyte*)input);
 if((*env)->ExceptionCheck(env)||triade_resident_route_v134(bytes,n,input,q,values,5,1)!=0)return NULL;
 jlongArray a=(*env)->NewLongArray(env,5);
 if(a)(*env)->SetLongArrayRegion(env,a,0,5,(const jlong*)values);
 return a;
}

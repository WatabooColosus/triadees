#include <jni.h>
#include <stdint.h>
#include <stddef.h>
extern int32_t triade_cognitive_call(const uint8_t*, size_t, int32_t, int32_t,
    const uint8_t*, size_t, const uint8_t*, size_t);

JNIEXPORT jint JNICALL Java_co_wataboo_triade_cognitivelab_CognitiveBridge_callNative(
    JNIEnv *env, jclass klass, jbyteArray root, jint op, jboolean authorized,
    jbyteArray ref, jbyteArray input) {
    (void)klass;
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
    return triade_cognitive_call(rb,(size_t)n,op,1,fb,(size_t)r,ib,(size_t)i);
}

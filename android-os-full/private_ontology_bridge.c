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

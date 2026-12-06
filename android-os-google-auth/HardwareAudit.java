package co.wataboo.triade;

import android.app.ActivityManager;
import android.app.usage.UsageStatsManager;
import android.content.Context;
import android.content.pm.FeatureInfo;
import android.content.pm.PackageManager;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.os.Build;
import android.os.PowerManager;
import java.nio.ByteBuffer;
import org.json.JSONObject;

/** Public Android observations. Capability advertisement != accelerated inference. */
final class HardwareAudit {
 static JSONObject snapshot(Context c) throws Exception {
  JSONObject j=new JSONObject();
  PackageManager pm=c.getPackageManager();
  if(Build.VERSION.SDK_INT>=31){
   j.put("socManufacturer",Build.SOC_MANUFACTURER);
   j.put("socModel",Build.SOC_MODEL);
  }
  j.put("cpuLogical",Runtime.getRuntime().availableProcessors());
  j.put("abi",Build.SUPPORTED_ABIS[0]);
  ActivityManager am=c.getSystemService(ActivityManager.class);
  j.put("glesVersion",am.getDeviceConfigurationInfo().getGlEsVersion());
  if(Build.VERSION.SDK_INT>=28)j.put("backgroundRestricted",am.isBackgroundRestricted());
  PowerManager power=c.getSystemService(PowerManager.class);
  j.put("batteryAllowlisted",power.isIgnoringBatteryOptimizations(c.getPackageName()));
  j.put("powerSave",power.isPowerSaveMode());
  if(Build.VERSION.SDK_INT>=34)j.put("lowPowerStandbyExempt",power.isExemptFromLowPowerStandby());
  UsageStatsManager usage=c.getSystemService(UsageStatsManager.class);
  if(Build.VERSION.SDK_INT>=28&&usage!=null)try{j.put("standbyBucket",usage.getAppStandbyBucket());}catch(RuntimeException ignored){}
  for(FeatureInfo f:pm.getSystemAvailableFeatures()){
   if("android.hardware.vulkan.version".equals(f.name)){
    int v=f.version;j.put("vulkanVersion",(v>>>22)+"."+((v>>>12)&1023)+"."+(v&4095));
   }
   if("android.hardware.vulkan.level".equals(f.name))j.put("vulkanLevel",f.version);
  }
  j.put("nativeInferenceReadiness",nativeInferenceReadiness(Build.VERSION.SDK_INT,Build.SUPPORTED_ABIS));
  j.put("nativeModelMetabolism",nativeModelObservation());
  j.put("gpuInference","not_integrated");
  j.put("npuInference","not_integrated");
  j.put("hyperosPolicy","not_observable_by_standard_api");
  return j;
 }

 /**
  * Build evidence only. No inference engine is packaged or started by this
  * audit. Device capability advertisement cannot grant execution authority.
  */
 static JSONObject nativeInferenceReadiness(int api,String[] abis) throws Exception {
  boolean arm64=false;
  if(abis!=null)for(String abi:abis)if("arm64-v8a".equals(abi))arm64=true;
  return new JSONObject()
    .put("scope","laboratory_build_evidence")
    .put("cpuBuild","PASS").put("vulkanBuild","PASS")
    .put("rustSlotHostProof","PASS").put("androidSlotPhysicalProof",false)
    .put("minimumLabApi",34).put("arm64Supported",arm64)
    .put("labAbiApiCompatible",arm64&&api>=34)
    .put("physicalCpuVerified",false).put("physicalGpuVerified",false)
    .put("nativeRuntimeIntegrated",false).put("autoGpuEnabled",false)
    .put("inferenceAuthorized",false).put("modelIncluded",false)
    .put("labCertificationRun","47688521478")
    .put("labArtifactId","16004276501");
 }

 /** Cached acquisition observation; no file hashing, sensors or networking. */
 static JSONObject nativeModelObservation() throws Exception {
  NativeModelLifecycle.Observation o=NativeModelLifecycle.observe();
  long age=o.ageMillis();
  return new JSONObject().put("scope","process_local_last_acquisition_observation")
    .put("phase",o.phase).put("reason",o.reason).put("ageMillis",age)
    .put("fresh",!o.phase.equals("unknown")&&age<=5000)
    .put("currentFileVerified",false).put("inferenceAuthorized",false)
    .put("authorizesDownload",false);
 }

 /** Actual tiny offscreen GLES operation, no inference, no screen capture. */
 static JSONObject graphicsProbe() throws Exception {
  JSONObject out=new JSONObject().put("scope","OpenGL ES offscreen clear/readback; not Vulkan or model inference");
  EGLDisplay display=EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
  EGLContext ctx=EGL14.EGL_NO_CONTEXT;
  EGLSurface surface=EGL14.EGL_NO_SURFACE;
  if(display==EGL14.EGL_NO_DISPLAY)return out.put("status","BLOCKED").put("reason","egl_display_unavailable");
  try{
   int[] version=new int[2];
   if(!EGL14.eglInitialize(display,version,0,version,1))return out.put("status","BLOCKED").put("reason","egl_initialize_failed");
   int[] attrs={EGL14.EGL_SURFACE_TYPE,EGL14.EGL_PBUFFER_BIT,EGL14.EGL_RENDERABLE_TYPE,EGL14.EGL_OPENGL_ES2_BIT,
       EGL14.EGL_RED_SIZE,8,EGL14.EGL_GREEN_SIZE,8,EGL14.EGL_BLUE_SIZE,8,EGL14.EGL_ALPHA_SIZE,8,EGL14.EGL_NONE};
   EGLConfig[] configs=new EGLConfig[1];int[] count=new int[1];
   if(!EGL14.eglChooseConfig(display,attrs,0,configs,0,1,count,0)||count[0]==0)return out.put("status","BLOCKED").put("reason","egl_config_unavailable");
   ctx=EGL14.eglCreateContext(display,configs[0],EGL14.EGL_NO_CONTEXT,new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION,2,EGL14.EGL_NONE},0);
   surface=EGL14.eglCreatePbufferSurface(display,configs[0],new int[]{EGL14.EGL_WIDTH,1,EGL14.EGL_HEIGHT,1,EGL14.EGL_NONE},0);
   if(ctx==EGL14.EGL_NO_CONTEXT||surface==EGL14.EGL_NO_SURFACE||!EGL14.eglMakeCurrent(display,surface,surface,ctx))return out.put("status","BLOCKED").put("reason","egl_context_failed");
   out.put("renderer",GLES20.glGetString(GLES20.GL_RENDERER));
   out.put("vendor",GLES20.glGetString(GLES20.GL_VENDOR));
   out.put("gles",GLES20.glGetString(GLES20.GL_VERSION));
   GLES20.glViewport(0,0,1,1);GLES20.glClearColor(1,0,0,1);GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
   ByteBuffer pixels=ByteBuffer.allocateDirect(4);
   GLES20.glReadPixels(0,0,1,1,GLES20.GL_RGBA,GLES20.GL_UNSIGNED_BYTE,pixels);
   boolean ok=GLES20.glGetError()==GLES20.GL_NO_ERROR&&(pixels.get(0)&255)>240&&(pixels.get(1)&255)<16&&(pixels.get(2)&255)<16;
   out.put("status",ok?"PASS":"BLOCKED").put("readback_ok",ok);
   return out;
  }finally{
   EGL14.eglMakeCurrent(display,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_CONTEXT);
   if(surface!=EGL14.EGL_NO_SURFACE)EGL14.eglDestroySurface(display,surface);
   if(ctx!=EGL14.EGL_NO_CONTEXT)EGL14.eglDestroyContext(display,ctx);
   EGL14.eglReleaseThread();
   EGL14.eglTerminate(display);
  }
 }
}

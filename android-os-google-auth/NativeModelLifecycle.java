package co.wataboo.triade;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/** Bounded acquisition lifecycle. No execution authorization or background scheduler. */
final class NativeModelLifecycle {
 interface Resources { Sample current()throws IOException; }
 static final class Sample {
  final long ageMillis,freeDiskBytes,availableRamMiB;
  final int battery,thermal;
  final boolean lowMemory,metered,networkValidated;
  Sample(long age,long disk,long ram,int battery,int thermal,boolean lowMemory,boolean metered,boolean networkValidated){
   ageMillis=age;freeDiskBytes=disk;availableRamMiB=ram;this.battery=battery;this.thermal=thermal;
   this.lowMemory=lowMemory;this.metered=metered;this.networkValidated=networkValidated;
  }
 }
 static String policy(Sample s,boolean allowMetered){
  if(s==null||s.ageMillis<0||s.ageMillis>5000)return "telemetry_unknown_or_stale";
  if(!s.networkValidated)return "network_not_validated";
  if(s.metered&&!allowMetered)return "metered_network_denied";
  if(s.battery<25||s.battery>100)return "battery_denied";
  if(s.thermal!=0)return "thermal_denied";
  if(s.lowMemory||s.availableRamMiB<512)return "ram_denied";
  if(s.freeDiskBytes<128L*1024*1024)return "disk_denied";
  return "allowed";
 }
 static final class Outcome {
  final String state,reason;
  final boolean inferenceAuthorized=false;
  Outcome(String state,String reason){this.state=state;this.reason=reason;}
 }
 private final NativeModelStore store;
 // One acquisition owner per application process. The store additionally
 // holds a filesystem lease during download across processes.
 private static final AtomicBoolean busy=new AtomicBoolean();
 static final class Observation {
  final String phase,reason;
  final long observedNanos;
  final boolean inferenceAuthorized=false;
  Observation(String phase,String reason){
   this.phase=phase;this.reason=reason;observedNanos=System.nanoTime();
  }
  long ageMillis(){return Math.max(0,(System.nanoTime()-observedNanos)/1000000L);}
 }
 private static final AtomicReference<Observation> observation=
  new AtomicReference<>(new Observation("unknown","not_observed"));
 static Observation observe(){return observation.get();}
 private static void publish(String phase,String reason){observation.set(new Observation(phase,reason));}
 private static Outcome finish(String state,String reason){
  publish(state,reason);return new Outcome(state,reason);
 }
 NativeModelLifecycle(NativeModelStore store){this.store=store;}
 /** No supplier or network call if not requested, or if verified model exists. */
 Outcome request(String modelId,boolean explicitRequest,boolean allowMetered,Resources resources,NativeModelStore.DownloadSource source,NativeModelStore.Cancellation cancellation)throws IOException{
  if(!NativeModelStore.MODEL_ID.equals(modelId))return new Outcome("denied","model_not_in_catalog");
  if(!explicitRequest)return new Outcome("denied","explicit_request_required");
  if(cancellation==null||cancellation.cancelled())return new Outcome("denied","cancelled");
  if(!busy.compareAndSet(false,true))return new Outcome("busy","acquisition_in_progress");
  try{
   publish("checking","verify_local_model");
   String local=store.reuseLegacy();
   if(!local.equals("not_available"))return finish("stored_verified",local);
   if(resources==null||source==null)return finish("deferred","resource_or_transport_unavailable");
   String decision=policy(resources.current(),allowMetered);
   if(!decision.equals("allowed"))return finish("deferred",decision);
   // Check again immediately before the transport opens. The store checks
   // cancellation between chunks and commits only a fully verified model.
   NativeModelStore.DownloadSource guarded=offset->{
    if(cancellation.cancelled()||!policy(resources.current(),allowMetered).equals("allowed"))throw new IOException("resource_gate_changed");
    publish("acquiring","transfer_open");
    return source.open(offset);
   };
   // Recheck at most once per second during streaming, independent of
   // the initial admission. Unknown resources fail closed.
   final long[] checked={System.nanoTime()};
   final String[] stopped={null};
   NativeModelStore.Cancellation monitored=()->{
    if(cancellation.cancelled())return true;
    if(stopped[0]!=null)return true;
    long now=System.nanoTime();
    if(now-checked[0]<1000000000L)return false;
    checked[0]=now;
    try{
     String current=policy(resources.current(),allowMetered);
     if(!current.equals("allowed"))stopped[0]=current;
     else publish("acquiring","resource_sample_allowed");
    }catch(IOException|RuntimeException e){stopped[0]="telemetry_unavailable";}
    return stopped[0]!=null;
   };
   String result;
   try{result=store.acquire(guarded,monitored);}
   catch(IOException e){
    if(stopped[0]!=null)return finish("deferred",stopped[0]);
    throw e;
   }
   return finish("stored_verified",result);
  }catch(IOException|RuntimeException e){
   publish("interrupted","acquisition_failed");throw e;
  }finally{busy.set(false);}
 }
}

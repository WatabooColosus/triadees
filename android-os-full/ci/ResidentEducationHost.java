package co.wataboo.triade;

import android.content.Context;
import android.os.SystemClock;
import co.wataboo.triade.standalone.ProviderTransport;
import co.wataboo.triade.standalone.ResidentModelScope;
import java.io.File;
import java.nio.file.Files;
import org.json.JSONObject;

/** Experimental synthetic curriculum host; never a personal conversation transport. */
public final class ResidentEducationHost implements AutoCloseable {
 private final Context context;
 private final ResidentEducationAuthority authority;
 private final ProviderTransport transport;
 ResidentEducationHost(Context context,ResidentEducationAuthority authority){
  this.context=context.getApplicationContext();this.authority=authority;
  this.transport=new ProviderTransport(this.context);
 }
 public boolean allowed(){return authority.allowed();}
 public boolean foregroundPending(){return Monitor.interactiveWorkPending();}
 // The session fence is created only after the user accepts the education/retry dialog.
 public boolean recoveryAllowed(){return allowed()&&!foregroundPending()&&getCalls()==0;}
 public int getCalls(){return transport.getCalls();}
 public long elapsedMillis(){return SystemClock.elapsedRealtime();}
 public boolean modelPresent()throws Exception{
  if(!allowed()||foregroundPending())return false;
  File root=context.getFilesDir().getCanonicalFile();
  File models=new File(root,"models"),file=new File(models,"qwen.gguf");
  return !Files.isSymbolicLink(models.toPath())&&models.equals(models.getCanonicalFile())
   &&!Files.isSymbolicLink(file.toPath())&&file.equals(file.getCanonicalFile())
   &&file.isFile()&&file.length()==491400032L;
 }
 public String readResources()throws Exception{
  if(!allowed()||foregroundPending())throw new SecurityException("education authority");
  return ResidentChatRoute.sampleResources(context);
 }
 public String restLedgerPath()throws Exception{
  if(!allowed()||foregroundPending())throw new SecurityException("education authority");
  return ResidentChatRoute.metabolicLedgerPath(context.getFilesDir());
 }
 private boolean resourcesAllowed()throws Exception{
  JSONObject r=new JSONObject(readResources());
  return r.getLong("ageMillis")>=0&&r.getLong("ageMillis")<=5000&&r.getDouble("ramMiB")>=2048
   &&r.getDouble("diskGiB")>=2&&r.getInt("thermal")==0&&!r.getBoolean("lowMemory")
   &&!r.getBoolean("powerSave")&&(r.getBoolean("charging")||r.getDouble("batteryPercent")>=50);
 }
 public String generate(String system,String prompt,int limit)throws Exception{
  if(limit!=8||system==null||prompt==null||!allowed()||foregroundPending()||
     !modelPresent()||!resourcesAllowed()||getCalls()!=0||!authority.claimGeneration())
   throw new SecurityException("educational generation denied");
  String raw;
  try(ResidentModelScope scope=ResidentModelScope.open()){
   if(!allowed()||foregroundPending()||!resourcesAllowed())
    throw new SecurityException("education admission changed");
   raw=transport.generate(system,prompt,limit);
  }
  int[] released=ResidentModelScope.snapshot();
  if(released[0]!=0||released[1]!=0||getCalls()!=1||!allowed()||foregroundPending()||!resourcesAllowed())
   throw new IllegalStateException("education result not admitted");
  return raw;
 }
 @Override public void close(){authority.close();}
}

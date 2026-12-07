package co.wataboo.triade.standalone;

import org.json.JSONObject;

/** Instantaneous state of the existing Qwen/Nomic engine. No model file
 * hashing, extraction, acquisition, inference or lock reservation. */
public final class BloodEngineObservation {
 private BloodEngineObservation(){}
 public static JSONObject read() throws org.json.JSONException{
  long start=android.os.SystemClock.elapsedRealtime();
  int state=-1;
  try{state=NativeInference.engineStateNative();}catch(RuntimeException|LinkageError ignored){}
  long end=android.os.SystemClock.elapsedRealtime();
  String value=end-start>5000?"unknown":state==0?"empty_at_sample":state==1?"busy_unknown_model":"unknown";
  return new JSONObject().put("scope","shared_native_engine_instantaneous")
    .put("state",value).put("sampleElapsedMs",end).put("sampleDurationMs",end-start)
    .put("retainsModelBetweenCalls",false).put("authorizesInference",false)
    .put("authorizesDownload",false).put("reservation",false);
 }
}

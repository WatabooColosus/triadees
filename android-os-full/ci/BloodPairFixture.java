package co.wataboo.triade.standalone;

import android.content.Context;
import org.json.JSONObject;

/** Separate test APK, synthetic inputs only. */
public final class BloodPairFixture {
 public static String run(Context c)throws Exception{
  if(NativeInference.engineStateNative()!=0)throw new AssertionError("Engine not empty");
  JSONObject baseline=NativeInference.run(c,"Responde solo con el numero: 7 + 5",8);
  if(!"PASS".equals(baseline.getString("status"))||baseline.getInt("generated_tokens")<1)
   throw new AssertionError("Existing generation failed");
  if(NativeInference.engineStateNative()!=0)throw new AssertionError("Baseline retained model");
  long[] pair=NativeInference.pairProbe(c);
  if(NativeInference.engineStateNative()!=0)throw new AssertionError("Pair retained model");
  return "V133_BLOOD_PAIR_PASS loads="+pair[0]+" reuses="+pair[1]+" tokens1="+pair[2]+" tokens2="+pair[3]+
    " load_ms="+pair[4]+" first_decode_ms="+pair[5]+" second_decode_ms="+pair[6]+" released=true baseline_load_ms="+baseline.getLong("model_load_ms");
 }
}

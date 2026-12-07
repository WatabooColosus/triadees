package co.wataboo.triade.standalone;

import android.content.Context;
import android.os.SystemClock;
import org.json.JSONObject;

/** Separate test APK, fixed synthetic inputs only. CPU, no retained model. */
public final class BloodPairFixture {
 private static final String SYSTEM="Answer in Spanish. Return only the number.";
 private static boolean exact(String answer,String expected){
  String value=answer.trim();
  return expected.equals(value)||(expected+".").equals(value);
 }
 private static JSONObject baseline(Context c,String prompt)throws Exception{
  JSONObject result=NativeInference.run(c,SYSTEM,prompt,8);
  if(!"PASS".equals(result.getString("status"))||result.getInt("generated_tokens")<1||
     result.getInt("gpu_layers")!=0||NativeInference.engineStateNative()!=0)
   throw new AssertionError("Independent generation or engine release failed");
  return result;
 }
 public static String run(Context c)throws Exception{
  if(NativeInference.engineStateNative()!=0)throw new AssertionError("Engine not empty");
  long start=SystemClock.elapsedRealtime();
  JSONObject first=baseline(c,"Responde solo con el numero: 7 + 5");
  JSONObject second=baseline(c,"Responde solo con el numero: 8 + 6");
  long independentWall=SystemClock.elapsedRealtime()-start;
  int baselineCorrect=(exact(first.getString("response"),"12")?1:0)+(exact(second.getString("response"),"14")?1:0);
  start=SystemClock.elapsedRealtime();
  long[] pair=NativeInference.pairProbe(c);
  long pairedWall=SystemClock.elapsedRealtime()-start;
  if(NativeInference.engineStateNative()!=0)throw new AssertionError("Pair retained model");
  long pairCorrect=pair[7]+pair[8];
  // No speed threshold from a single emulator trial. Semantic failure is
  // a real failed acceptance, even if the model generated non-empty text.
  String metrics=" baseline_correct="+baselineCorrect+"/2 paired_correct="+pairCorrect+"/2 independent_wall_ms="+independentWall+
    " paired_wall_ms="+pairedWall+" independent_load_ms="+(first.getLong("model_load_ms")+second.getLong("model_load_ms"))+
    " paired_native_wall_ms="+pair[11]+" setup1_ms="+pair[9]+" setup2_ms="+pair[10];
  if(baselineCorrect!=2||pairCorrect!=2)throw new AssertionError("V134_BLOOD_PAIR_QUALITY_FAIL"+metrics);
  return "V133_BLOOD_PAIR_PASS loads="+pair[0]+" reuses="+pair[1]+" tokens1="+pair[2]+" tokens2="+pair[3]+
    " load_ms="+pair[4]+" first_decode_ms="+pair[5]+" second_decode_ms="+pair[6]+" released=true"+
    "\nV134_BLOOD_PAIR_QUALITY_PASS"+metrics;
 }
}

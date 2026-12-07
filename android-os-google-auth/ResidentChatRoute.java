package co.wataboo.triade;

import java.util.function.BooleanSupplier;
import org.json.JSONObject;

/** Internal Java-to-Python callback. Not exposed to JavaScript. */
public final class ResidentChatRoute {
 private final String token;
 private final BooleanSupplier permit;
 ResidentChatRoute(String token,BooleanSupplier permit){this.token=token;this.permit=permit;}
 public String query(String question) throws org.json.JSONException {
  if(!permit.getAsBoolean())return "{}";
  long[] result=Monitor.routeForChat(token,question,permit);
  if(result==null||result.length!=5||result[3]!=0||result[4]!=0||!permit.getAsBoolean())return "{}";
  return new JSONObject().put("scope","resident_symbolic_chat_v134")
    .put("status",result[0]).put("proof_steps",result[1]).put("demand",result[2])
    .put("model_calls",result[3]).put("inference_permit",result[4]).toString();
 }
}

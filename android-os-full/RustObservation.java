package co.wataboo.triade.rustcore;

import org.json.JSONObject;
import org.json.JSONException;

/** Independent observation only. Never grants execution or overrides Python. */
public final class RustObservation {
 private RustObservation(){}
 public static JSONObject observe(long ram,int thermal,boolean authorized)throws JSONException{
  JSONObject result=new JSONObject().put("scope","rust_scalar_policy_diagnostic")
   .put("authorizesInference",false).put("authorizesMaintenance",false)
   .put("overridesPythonGovernor",false);
  if(!authorized)return result.put("status","PAUSED").put("reason","session_not_restored");
  try{
   int version=NativeCore.contractVersion(),self=NativeCore.selfTest();
   result.put("contractVersion",version).put("selfTest",self);
   if(version!=1||self!=1)return result.put("status","BLOCKED").put("reason","contract_mismatch");
   int code=NativeCore.evaluateResources(ram,thermal,0,true);
   return result.put("status","OBSERVED").put("maintenancePolicyCode",code)
    .put("policyWouldAllow",code==0);
  }catch(LinkageError|RuntimeException e){return result.put("status","BLOCKED").put("reason","native_bridge_unavailable");}
 }
}

package co.wataboo.triade;

/** Presentation only. Never authorizes inference or reports full OS health. */
final class NativeHealth {
 static String classify(boolean lowMemory,long ramMiB,int thermal,String phase,long ageMillis){
  if(lowMemory||ramMiB<1536||thermal>=3)return "blocked";
  if(thermal<0||thermal>6||ageMillis<0)return "unknown";
  if(thermal>0)return "deferred";
  if(ageMillis>5000||phase==null||phase.equals("unknown"))return "partial";
  switch(phase){
   case "acquiring":return "acquiring";
   case "deferred":return "deferred";
   case "interrupted":return "interrupted";
   case "checking":return "checking";
   case "stored_verified":return "partial";
   default:return "unknown";
  }
 }
 static String label(String status){
  if(status==null)return "Sin observación";
  switch(status){
   case "blocked":return "Límite preventivo de recursos";
   case "acquiring":return "Adquisición neuronal observada";
   case "deferred":return "Adquisición aplazada";
   case "interrupted":return "Adquisición interrumpida";
   case "checking":return "Comprobación neuronal";
   case "partial":return "Vigilancia activa; motor nativo pendiente";
   default:return "Sin observación confiable";
  }
 }
}

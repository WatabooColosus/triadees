package co.wataboo.triade.standalone;

import android.content.Context;
import org.json.JSONArray;
import org.json.JSONObject;

/** CI-only synthetic conversation benchmark. No production profile data. */
final class RetrievalCalibration {
 private static final String[] DOCS={
  "¿Qué tareas puedes realizar y cuáles son tus límites?",
  "¿Puedes aprender nuevos conceptos con el tiempo?",
  "Hola, ¿cómo te encuentras esta mañana?",
  "Anoche soñé con una zanahoria gigante.",
  "¿Por qué el firmamento se ve azul durante el día?",
  "Mi nombre es Valeria y me alegra conocerte.",
  "Quiero cocinar una sopa con verduras frescas.",
  "¿Cómo hago una copia de seguridad de mis archivos?",
  "¿Por qué se calienta el procesador cuando juego?",
  "¿Cuánto tarda en descargarse la batería?"
 };
 private static final String[] SHORT={"funciones","aprendizaje","saludo","sueños","atmósfera","Valeria","cocina","respaldo","temperatura","autonomía de batería"};
 private static final String[] LONG={
  "¿Qué sabe hacer este asistente?",
  "¿Puede adquirir conocimientos nuevos?",
  "¿Cómo está mi interlocutor hoy?",
  "¿Qué experiencia tuve mientras dormía?",
  "¿Por qué el cielo tiene ese color?",
  "¿Cómo se llama la persona que se presentó?",
  "¿Qué plato quiero preparar?",
  "¿Cómo recupero documentos tras perderlos?",
  "¿Qué ocurre con el chip cuando se eleva el calor?",
  "¿Cuánto dura la carga de mi equipo?"
 };
 private static final String[] NEGATIVE={"contratos de arrendamiento","partituras de violín","órbitas de satélites"};
 private static double[] vector(Context c,String role,String text)throws Exception{
  JSONArray a=NomicProbe.vector(c,role,text).getJSONArray("vector");
  if(a.length()!=768)throw new IllegalStateException("Dimension mismatch");
  double[] v=new double[768];for(int i=0;i<v.length;i++)v[i]=a.getDouble(i);return v;
 }
 private static double dot(double[] a,double[] b){double sum=0;for(int i=0;i<a.length;i++)sum+=a[i]*b[i];return sum;}
 private static JSONObject evaluate(double[] q,double[][] docs,int expected)throws Exception{
  double[] scores=new double[docs.length];
  int top=0;for(int i=0;i<docs.length;i++){scores[i]=dot(q,docs[i]);if(scores[i]>scores[top])top=i;}
  double second=-2;for(int i=0;i<scores.length;i++)if(i!=top)second=Math.max(second,scores[i]);
  int rank=expected<0?0:1;
  if(expected>=0)for(int i=0;i<scores.length;i++)if(scores[i]>scores[expected]||(scores[i]==scores[expected]&&i<expected))rank++;
  return new JSONObject().put("top",top).put("top_score",scores[top]).put("margin",scores[top]-second).put("rank",rank)
   .put("expected_score",expected<0?JSONObject.NULL:scores[expected]);
 }
 static JSONObject run(Context c)throws Exception{
  double[][] docs=new double[DOCS.length][];
  for(int i=0;i<DOCS.length;i++)docs[i]=vector(c,"document",DOCS[i]);
  JSONArray cases=new JSONArray();
  int rawTop=0,expandedTop=0,longTop=0;
  double rawMrr=0,expandedMrr=0,longMrr=0;
  for(int i=0;i<SHORT.length;i++){
   JSONObject raw=evaluate(vector(c,"query",SHORT[i]),docs,i);
   JSONObject expanded=evaluate(vector(c,"query","Busco una conversación anterior sobre "+SHORT[i]),docs,i);
   JSONObject full=evaluate(vector(c,"query",LONG[i]),docs,i);
   int a=raw.getInt("rank"),b=expanded.getInt("rank"),d=full.getInt("rank");
   rawTop+=a==1?1:0;expandedTop+=b==1?1:0;longTop+=d==1?1:0;
   rawMrr+=1.0/a;expandedMrr+=1.0/b;longMrr+=1.0/d;
   cases.put(new JSONObject().put("query",SHORT[i]).put("expected",i).put("raw",raw).put("expanded",expanded).put("full",full));
  }
  JSONArray negatives=new JSONArray();
  for(String q:NEGATIVE)negatives.put(new JSONObject().put("query",q).put("raw",evaluate(vector(c,"query",q),docs,-1)).put("expanded",evaluate(vector(c,"query","Busco una conversación anterior sobre "+q),docs,-1)));
  return new JSONObject().put("scope","synthetic exploratory benchmark; no release threshold")
    .put("documents",new JSONArray(java.util.Arrays.asList(DOCS))).put("cases",cases).put("negative",negatives)
    .put("raw_top1",rawTop).put("expanded_top1",expandedTop).put("long_top1",longTop).put("total",SHORT.length)
    .put("raw_mrr",rawMrr/SHORT.length).put("expanded_mrr",expandedMrr/SHORT.length).put("long_mrr",longMrr/SHORT.length);
 }
}

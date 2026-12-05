package co.wataboo.triade;

import android.content.Context;
import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import org.json.*;

/** Bounded local copies of explicitly selected documents. No background scanning. */
final class DocumentInbox {
 private static final long LIMIT=8L*1024*1024, TOTAL=64L*1024*1024;
 private static final int MAX_ITEMS=20;
 private static File root(Context c)throws IOException{
  File f=new File(c.getFilesDir(),"admin-document-inbox-v1");
  if(!f.isDirectory()&&!f.mkdirs())throw new IOException("Inbox unavailable");
  return f;
 }
 private static String hex(byte[] bytes){
  StringBuilder s=new StringBuilder();
  for(byte b:bytes)s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
  return s.toString();
 }
 private static String displayName(ContentResolver resolver,Uri uri){
  String name="Documento";
  try(Cursor cursor=resolver.query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
   if(cursor!=null&&cursor.moveToFirst()&&!cursor.isNull(0))name=cursor.getString(0);
  }catch(RuntimeException ignored){}
  name=name.replaceAll("[\\p{Cntrl}]"," ").trim();
  return name.isEmpty()?"Documento":name.substring(0,Math.min(name.length(),120));
 }
 private static JSONObject metadata(File dir)throws Exception{
  File file=new File(dir,"meta.json");
  if(file.length()>4096)throw new IOException("Invalid metadata");
  try(InputStream in=new FileInputStream(file)){
   ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[1024];int n;
   while((n=in.read(buf))!=-1){out.write(buf,0,n);if(out.size()>4096)throw new IOException("Invalid metadata");}
   return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
  }
 }
 private static File[] entries(File root)throws IOException{
  File[] list=root.listFiles(f->f.isDirectory()&&f.getName().matches("[a-f0-9-]{36}"));
  if(list==null)throw new IOException("Inbox unreadable");
  return list;
 }
 static synchronized JSONArray list(Context c)throws Exception{
  JSONArray result=new JSONArray();
  for(File dir:entries(root(c)))result.put(metadata(dir));
  return result;
 }
 private static void discard(File dir){
  new File(dir,"payload").delete();new File(dir,"meta.json").delete();dir.delete();
 }
 static synchronized JSONObject importOne(Context c,Uri uri)throws Exception{
  if(uri==null||!"content".equals(uri.getScheme()))throw new IOException("Select a document");
  File root=root(c);File[] existing=entries(root);
  long used=0;
  for(File entry:existing)used+=new File(entry,"payload").length();
  if(existing.length>=MAX_ITEMS||used>=TOTAL)throw new IOException("Inbox limit");
  long budget=Math.min(LIMIT,TOTAL-used);
  String id=UUID.randomUUID().toString();
  File stage=new File(root,"stage-"+id),dest=new File(root,id);
  if(!stage.mkdir())throw new IOException("Cannot stage");
  try{
   ContentResolver resolver=c.getContentResolver();
   String name=displayName(resolver,uri);
   String mime=resolver.getType(uri);
   MessageDigest hash=MessageDigest.getInstance("SHA-256");
   long size=0;
   try(InputStream in=resolver.openInputStream(uri);FileOutputStream out=new FileOutputStream(new File(stage,"payload"))){
    if(in==null)throw new IOException("Unreadable document");
    byte[] buf=new byte[32768];int n;
    while((n=in.read(buf))!=-1){
     if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
     size+=n;if(size>budget)throw new IOException("Document exceeds inbox limit");
     out.write(buf,0,n);hash.update(buf,0,n);
    }
    out.getFD().sync();
   }
   JSONObject meta=new JSONObject().put("id",id).put("name",name).put("bytes",size)
    .put("sha256",hex(hash.digest())).put("mime",mime==null?"application/octet-stream":mime.substring(0,Math.min(mime.length(),150)))
    .put("imported_at_ms",System.currentTimeMillis()).put("indexed",false);
   try(FileOutputStream out=new FileOutputStream(new File(stage,"meta.json"))){
    out.write(meta.toString().getBytes(StandardCharsets.UTF_8));out.getFD().sync();
   }
   if(!stage.renameTo(dest))throw new IOException("Commit failed");
   return meta;
  }finally{if(stage.exists())discard(stage);}
 }
 static synchronized boolean remove(Context c,String id)throws Exception{
  if(id==null||!id.matches("[a-f0-9-]{36}"))return false;
  File dir=new File(root(c),id);if(!dir.isDirectory())return false;
  discard(dir);return !dir.exists();
 }
}

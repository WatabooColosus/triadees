package co.wataboo.triade.standalone;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.UUID;

/** Shared app-private GGUF store. Independent from APK version.
 * Only known models are admitted. An incomplete or corrupt file is never
 * returned to inference. No network transport in this first laboratory.
 */
final class VerifiedModelStore {
 enum Model {
  QWEN("qwen.gguf","qwen.gguf",600L*1048576,
    "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"),
  NOMIC("nomic-v2.gguf","nomic.gguf",400L*1048576,
    "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22");
  final String filename,asset,sha; final long limit;
  Model(String f,String a,long l,String s){filename=f;asset=a;limit=l;sha=s;}
 }
 interface Source { InputStream open() throws Exception; }
 private static String hex(byte[] bytes){
  StringBuilder b=new StringBuilder();
  for(byte v:bytes)b.append(String.format(Locale.ROOT,"%02x",v&255));
  return b.toString();
 }
 static String digest(File f)throws Exception{
  MessageDigest d=MessageDigest.getInstance("SHA-256");
  try(InputStream in=new FileInputStream(f)){
   byte[] buf=new byte[131072];int n;
   while((n=in.read(buf))!=-1)d.update(buf,0,n);
  }
  return hex(d.digest());
 }
 static synchronized File acquire(Context c,Model m)throws Exception{
  File folder=new File(c.getFilesDir(),"models");
  if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("model directory");
  File target=new File(folder,m.filename);
  if(target.isFile()&&target.length()>0&&target.length()<=m.limit&&m.sha.equals(digest(target)))return target;
  if(folder.getUsableSpace()<m.limit+100L*1048576)throw new IOException("Insufficient storage");
  return install(target,m.sha,m.limit,()->c.getAssets().open(m.asset));
 }
 static File install(File target,String expected,long limit,Source source)throws Exception{
  File partial=new File(target.getParentFile(),target.getName()+"."+UUID.randomUUID()+".part");
  try{
   MessageDigest d=MessageDigest.getInstance("SHA-256");
   long total=0;
   try(InputStream in=source.open();FileOutputStream out=new FileOutputStream(partial)){
    byte[] buf=new byte[131072];int n;
    while((n=in.read(buf))!=-1){
     total+=n;
     if(total>limit)throw new IOException("model size limit");
     out.write(buf,0,n);d.update(buf,0,n);
    }
    out.getFD().sync();
   }
   if(total==0||!expected.equals(hex(d.digest())))throw new SecurityException("Model SHA-256 mismatch");
   Files.move(partial.toPath(),target.toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
   return target;
  }finally{partial.delete();}
 }
 static void certify(Context c)throws Exception{
  File folder=new File(c.getCacheDir(),"model-store-"+UUID.randomUUID());
  if(!folder.mkdir())throw new IOException("fixture directory");
  File target=new File(folder,"fixture.gguf");
  byte[] good="synthetic model fixture".getBytes(java.nio.charset.StandardCharsets.UTF_8);
  String expected=hex(MessageDigest.getInstance("SHA-256").digest(good));
  try{
   install(target,expected,1024,()->new ByteArrayInputStream(good));
   boolean corrupt=false,oversize=false;
   try{install(target,expected,1024,()->new ByteArrayInputStream(new byte[]{1,2,3}));}
   catch(SecurityException e){corrupt=true;}
   try{install(target,expected,2,()->new ByteArrayInputStream(good));}
   catch(IOException e){oversize=true;}
   if(!corrupt||!oversize||!expected.equals(digest(target))||folder.list().length!=1)
    throw new IllegalStateException("model store transaction failed");
  }finally{File[] children=folder.listFiles();if(children!=null)for(File f:children)f.delete();folder.delete();}
 }
}

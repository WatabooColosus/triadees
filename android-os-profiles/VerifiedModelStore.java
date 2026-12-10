package co.wataboo.triade.standalone;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.UUID;

/** Shared app-private GGUF store. Independent from APK version.
 * Only known models are admitted. An incomplete or corrupt file is never
 * returned to inference. Explicit acquisition only; no automatic network from inference.
 */
final class VerifiedModelStore {
 enum Model {
  QWEN("qwen.gguf","qwen.gguf",600L*1048576,491400032L,
    "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"),
  NOMIC("nomic-v2.gguf","nomic.gguf",400L*1048576,344120288L,
    "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22");
  final String filename,asset,sha; final long limit,size;
  Model(String f,String a,long l,long n,String s){filename=f;asset=a;limit=l;size=n;sha=s;}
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
 private static File folder(File root)throws IOException{
  File dir=new File(root.getCanonicalFile(),"models");
  if(!dir.isDirectory()&&!dir.mkdir())throw new IOException("model directory");
  if(Files.isSymbolicLink(dir.toPath())||!dir.getCanonicalFile().equals(dir))throw new IOException("invalid model directory");
  return dir;
 }
 static boolean verified(File f,long size,String sha)throws Exception{
  if(Files.isSymbolicLink(f.toPath())||!f.isFile()||f.length()!=size)return false;
  try(InputStream in=new FileInputStream(f)){
   if(in.read()!='G'||in.read()!='G'||in.read()!='U'||in.read()!='F')return false;
  }
  return sha.equals(digest(f));
 }
 static synchronized File acquire(Context c,Model m)throws Exception{
  File folder=folder(c.getFilesDir());
  File target=new File(folder,m.filename);
  if(verified(target,m.size,m.sha))return target;
  if(folder.getUsableSpace()<m.limit+100L*1048576)throw new IOException("Insufficient storage");
  return install(target,m.sha,m.limit,()->{
   try{return c.getAssets().open(m.asset);}
   catch(FileNotFoundException e){throw new IOException("Model acquisition required: "+m.name(),e);}
  });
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
 interface Cancellation { boolean cancelled(); }
 interface Transfer { Response open(long offset)throws IOException; }
 static final class Response implements Closeable {
  final int status; final long length; final String range,encoding;
  final InputStream body; final Closeable connection;
  Response(int status,long length,String range,String encoding,InputStream body,Closeable connection){
   this.status=status;this.length=length;this.range=range;this.encoding=encoding;this.body=body;this.connection=connection;
  }
  public void close()throws IOException{try{if(body!=null)body.close();}finally{if(connection!=null)connection.close();}}
 }
 private static final java.util.concurrent.locks.ReentrantLock DOWNLOAD=new java.util.concurrent.locks.ReentrantLock();
 static String acquireExplicit(Context c,Model model,Transfer source,Cancellation cancel)throws Exception{
  return acquireExplicit(c.getFilesDir(),model.filename,model.size,model.sha,source,cancel);
 }
 /** Same canonical directory used by V129 CPU and Nomic. No writes to memory DB. */
 static String acquireExplicit(File root,String name,long size,String sha,Transfer source,Cancellation cancel)throws Exception{
  if(!name.matches("qwen\\.gguf|nomic-v2\\.gguf")||size<4||size>600L*1048576||!sha.matches("[a-f0-9]{64}")||source==null||cancel==null)throw new IOException("invalid contract");
  if(cancel.cancelled())throw new IOException("cancelled");
  if(DOWNLOAD.isHeldByCurrentThread()||!DOWNLOAD.tryLock())throw new IOException("download_busy");
  try{
   File dir=folder(root),target=new File(dir,name),partial=new File(dir,name+".download"),lock=new File(dir,"acquisition.lock");
   if(verified(target,size,sha))return "already_verified";
   if(Files.isSymbolicLink(lock.toPath())||Files.isSymbolicLink(partial.toPath())||(partial.exists()&&!partial.isFile()))throw new IOException("invalid staging");
   try(RandomAccessFile lf=new RandomAccessFile(lock,"rw")){
    java.nio.channels.FileLock lease;
    try{lease=lf.getChannel().tryLock();}catch(java.nio.channels.OverlappingFileLockException e){throw new IOException("download_busy",e);}
    if(lease==null)throw new IOException("download_busy");
    try(java.nio.channels.FileLock held=lease){
     if(verified(target,size,sha))return "already_verified";
     long offset=partial.length();
     if(offset>size){Files.delete(partial.toPath());throw new IOException("partial_oversize");}
     if(offset<size){
      if(dir.getUsableSpace()<size-offset+128L*1048576)throw new IOException("disk_reserve");
      try(Response r=source.open(offset)){
       if(r==null||r.body==null||r.encoding!=null&&!r.encoding.equalsIgnoreCase("identity"))throw new IOException("invalid_response");
       if(r.status==206){
        if(!("bytes "+offset+"-"+(size-1)+"/"+size).equals(r.range))throw new IOException("invalid_range");
       }else if(r.status==200){
        if(r.range!=null&&!r.range.isEmpty())throw new IOException("unexpected_range");
        offset=0;
       }else throw new IOException("http_status");
       if(r.length!=-1&&r.length!=size-offset)throw new IOException("invalid_length");
       if(dir.getUsableSpace()<size-offset+128L*1048576||cancel.cancelled())throw new IOException("deferred");
       try(RandomAccessFile out=new RandomAccessFile(partial,"rw")){
        out.setLength(offset);out.seek(offset);long count=offset;byte[] b=new byte[65536];
        try{
         while(count<size){
          if(cancel.cancelled())throw new IOException("cancelled");
          int n=r.body.read(b,0,(int)Math.min(b.length,size-count));
          if(n<=0)throw new IOException("interrupted");
          out.write(b,0,n);count+=n;
         }
         if(r.body.read()!=-1){out.setLength(0);throw new IOException("oversize");}
        }finally{out.getFD().sync();}
       }
      }
     }
     if(!verified(partial,size,sha)){Files.deleteIfExists(partial.toPath());throw new IOException("integrity");}
     if(cancel.cancelled())throw new IOException("cancelled");
     // Existing asset extraction and final promotion share this monitor.
     synchronized(VerifiedModelStore.class){
      if(verified(target,size,sha)){Files.deleteIfExists(partial.toPath());return "already_verified";}
      Files.move(partial.toPath(),target.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
     }
     return "download_verified";
    }
   }
  }finally{DOWNLOAD.unlock();}
 }
 /** Explicit local import: bounded streaming, exact identity, shared acquisition lock. */
 static String importLocal(File root,String name,long size,String sha,Source source,Cancellation cancel)throws Exception{
  if(!name.matches("qwen\\.gguf|nomic-v2\\.gguf")||size<4||size>600L*1048576||
     !sha.matches("[a-f0-9]{64}")||source==null||cancel==null)throw new IOException("invalid_contract");
  if(cancel.cancelled())throw new IOException("cancelled");
  if(DOWNLOAD.isHeldByCurrentThread()||!DOWNLOAD.tryLock())throw new IOException("download_busy");
  try{
   File dir=folder(root),target=new File(dir,name),lock=new File(dir,"acquisition.lock");
   if(Files.isSymbolicLink(lock.toPath()))throw new IOException("invalid_staging");
   try(RandomAccessFile lf=new RandomAccessFile(lock,"rw")){
    java.nio.channels.FileLock lease;
    try{lease=lf.getChannel().tryLock();}catch(java.nio.channels.OverlappingFileLockException e){throw new IOException("download_busy");}
    if(lease==null)throw new IOException("download_busy");
    try(java.nio.channels.FileLock held=lease){
     if(cancel.cancelled())throw new IOException("cancelled");
     if(verified(target,size,sha))return "already_verified";
     if(dir.getUsableSpace()<size+128L*1048576)throw new IOException("disk_reserve");
     File stage=File.createTempFile(name+"-import-",".part",dir);
     try{
      MessageDigest md=MessageDigest.getInstance("SHA-256");
      long count=0;
      try(InputStream in=source.open();FileOutputStream out=new FileOutputStream(stage)){
       if(in==null)throw new IOException("source_unavailable");
       byte[] buf=new byte[65536];
       while(count<size){
        if(cancel.cancelled())throw new IOException("cancelled");
        int n=in.read(buf,0,(int)Math.min(buf.length,size-count));
        if(n<=0)throw new IOException("invalid_length");
        out.write(buf,0,n);md.update(buf,0,n);count+=n;
       }
       if(in.read()!=-1)throw new IOException("invalid_length");
       out.getFD().sync();
      }
      if(!sha.equals(hex(md.digest()))||!verified(stage,size,sha))throw new IOException("integrity");
      synchronized(VerifiedModelStore.class){
       if(cancel.cancelled())throw new IOException("cancelled");
       if(verified(target,size,sha))return "already_verified";
       Files.move(stage.toPath(),target.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
      }
      return "import_verified";
     }finally{Files.deleteIfExists(stage.toPath());}
    }
   }
  }finally{DOWNLOAD.unlock();}
 }
 static void certifyImport(Context c)throws Exception{
  File root=Files.createTempDirectory(c.getCacheDir().toPath(),"local-model-import-").toFile();
  byte[] good=new byte[]{'G','G','U','F',1,2,3,4};
  String sha=hex(MessageDigest.getInstance("SHA-256").digest(good));
  try{
   boolean invalid=false,cancelled=false,oversize=false;
   try{importLocal(root,"qwen.gguf",good.length,sha,()->new ByteArrayInputStream(new byte[good.length]),()->false);}catch(IOException e){invalid="integrity".equals(e.getMessage());}
   try{importLocal(root,"qwen.gguf",good.length,sha,()->new ByteArrayInputStream(new byte[good.length+1]),()->false);}catch(IOException e){oversize="invalid_length".equals(e.getMessage());}
   java.util.concurrent.atomic.AtomicBoolean stop=new java.util.concurrent.atomic.AtomicBoolean();
   try{importLocal(root,"qwen.gguf",good.length,sha,()->{stop.set(true);return new ByteArrayInputStream(good);},stop::get);}catch(IOException e){cancelled="cancelled".equals(e.getMessage());}
   File target=new File(new File(root,"models"),"qwen.gguf");
   if(!invalid||!cancelled||!oversize||target.exists())throw new AssertionError("import rejection");
   if(!"import_verified".equals(importLocal(root,"qwen.gguf",good.length,sha,()->new ByteArrayInputStream(good),()->false))||!verified(target,good.length,sha))throw new AssertionError("import identity");
   if(!"already_verified".equals(importLocal(root,"qwen.gguf",good.length,sha,()->{throw new AssertionError("unnecessary import");},()->false)))throw new AssertionError("import reuse");
   String[] files=target.getParentFile().list();
   if(files==null||files.length!=2)throw new AssertionError("staging cleanup");
  }finally{
   File dir=new File(root,"models");File[] files=dir.listFiles();if(files!=null)for(File f:files)f.delete();dir.delete();root.delete();
  }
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

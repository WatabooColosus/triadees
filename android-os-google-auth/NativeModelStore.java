package co.wataboo.triade;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Private model store. Explicit import and acquisition; never loads or authorizes inference. */
final class NativeModelStore {
 static final String MODEL_ID="qwen2.5-0.5b-instruct-q4_k_m";
 static final String SHA256="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
 static final long SIZE=491400032L;
 static final String URL="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf";
 private static final long RESERVE=128L*1024*1024;
 private final File directory;
 private final long expectedSize;
 private final String expectedHash;

 NativeModelStore(File privateFilesDir)throws IOException{
  this(privateFilesDir,SIZE,SHA256);
 }

 // Package-private fixture constructor; production callers use pinned constants.
 NativeModelStore(File privateFilesDir,long size,String hash)throws IOException{
  if(size<4||size>SIZE||hash==null||!hash.matches("[a-f0-9]{64}"))throw new IOException("invalid_model_contract");
  File root=privateFilesDir.getCanonicalFile();
  if(!root.isDirectory())throw new IOException("private_root_missing");
  directory=new File(root,"native-models");
  if(!directory.isDirectory()&&!directory.mkdir())throw new IOException("model_directory_unavailable");
  if(!directory.getCanonicalFile().equals(directory)||Files.isSymbolicLink(directory.toPath()))throw new IOException("invalid_model_directory");
  expectedSize=size;expectedHash=hash;
 }
 private File target(){return new File(directory,"qwen.gguf");}
 private static MessageDigest digest(){
  try{return MessageDigest.getInstance("SHA-256");}
  catch(NoSuchAlgorithmException e){throw new IllegalStateException(e);}
 }
 private static String hex(byte[] bytes){
  StringBuilder result=new StringBuilder();
  for(byte b:bytes)result.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
  return result.toString();
 }
 private boolean verify(File file)throws IOException{
  if(Files.isSymbolicLink(file.toPath())||!file.isFile()||file.length()!=expectedSize)return false;
  MessageDigest d=digest();
  long count=0;
  try(InputStream in=new FileInputStream(file)){
   byte[] header=new byte[4];
   new java.io.DataInputStream(in).readFully(header);
   if(header[0]!='G'||header[1]!='G'||header[2]!='U'||header[3]!='F')return false;
   d.update(header);count=4;
   byte[] buffer=new byte[65536];int n;
   while((n=in.read(buffer))!=-1){
    if(n==0||count>expectedSize-n)return false;
    d.update(buffer,0,n);count+=n;
   }
  }
  return count==expectedSize&&expectedHash.equals(hex(d.digest()));
 }
 synchronized boolean verified()throws IOException{return verify(target());}

 /** Reuse a verified old private cache without copying or deleting it.
  * If hard links are unavailable, the old provider path remains usable.
  * Never overwrite an existing Bodega file in this migration.
  */
 synchronized String reuseLegacy()throws IOException{
  if(verified())return "already_verified";
  File root=directory.getParentFile(),oldDir=new File(root,"models"),legacy=new File(oldDir,"qwen.gguf");
  if(Files.isSymbolicLink(oldDir.toPath())||!oldDir.getCanonicalFile().equals(oldDir)
      ||!legacy.getCanonicalFile().equals(legacy)||!verify(legacy))return "not_available";
  if(Files.exists(target().toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS))return "legacy_verified";
  try{
   Files.createLink(target().toPath(),legacy.toPath());
  }catch(java.nio.file.FileAlreadyExistsException e){
   return verified()?"already_verified":"legacy_verified";
  }catch(IOException|UnsupportedOperationException|SecurityException e){
   return "legacy_verified";
  }
  return verified()?"legacy_linked_verified":"legacy_verified";
 }

 /** Diagnostic snapshot only. Verification hashes the full stored file. */
 synchronized String storageState()throws IOException{
  if(verified())return "stored_verified";
  if(Files.exists(target().toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS))return "stored_invalid";
  File partial=new File(directory,"qwen.download");
  if(Files.isSymbolicLink(partial.toPath())||(partial.exists()&&!partial.isFile()))return "staging_invalid";
  if(partial.length()>expectedSize)return "staging_invalid";
  return partial.length()>0?"staging_partial":"missing";
 }


 interface Cancellation{boolean cancelled();}

 synchronized void importVerified(InputStream input,Cancellation cancellation)throws IOException{
  if(input==null||cancellation==null)throw new IOException("missing_input");
  if(directory.getUsableSpace()<expectedSize+RESERVE)throw new IOException("disk_reserve");
  File temporary=File.createTempFile("incoming-",".gguf",directory);
  try{
   long count=0;
   try(FileOutputStream out=new FileOutputStream(temporary)){
    byte[] buffer=new byte[65536];int n;
    while((n=input.read(buffer))!=-1){
     if(cancellation.cancelled()||n==0||count>expectedSize-n)throw new IOException("cancelled_or_size");
     out.write(buffer,0,n);count+=n;
    }
    out.getFD().sync();
   }
   if(count!=expectedSize||!verify(temporary)||cancellation.cancelled())throw new IOException("model_not_verified");
   // Same-directory atomic replacement; failed import preserves prior model.
   Files.move(temporary.toPath(),target().toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
  }finally{Files.deleteIfExists(temporary.toPath());}
 }

 /** Transport contract for the pinned model. No automatic retries. */
 interface DownloadSource {
  DownloadResponse open(long offset)throws IOException;
 }
 static final class DownloadResponse implements java.io.Closeable {
  final int status;
  final long length;
  final String contentRange,encoding;
  final InputStream body;
  final java.io.Closeable connection;
  DownloadResponse(int status,long length,String range,String encoding,InputStream body,java.io.Closeable connection){
   this.status=status;this.length=length;this.contentRange=range;this.encoding=encoding;
   this.body=body;this.connection=connection;
  }
  @Override public void close()throws IOException{
   try{if(body!=null)body.close();}finally{if(connection!=null)connection.close();}
  }
 }

 /** Explicit request only. A partial file is never a usable model. */
 synchronized String acquire(DownloadSource source,Cancellation cancellation)throws IOException{
  if(source==null||cancellation==null)throw new IOException("missing_download_contract");
  if(cancellation.cancelled())throw new IOException("cancelled");
  File lock=new File(directory,"download.lock");
  if(Files.isSymbolicLink(lock.toPath()))throw new IOException("invalid_download_lock");
  try(java.io.RandomAccessFile lf=new java.io.RandomAccessFile(lock,"rw")){
   java.nio.channels.FileLock lease;
   try{lease=lf.getChannel().tryLock();}
   catch(java.nio.channels.OverlappingFileLockException e){throw new IOException("download_busy",e);}
   if(lease==null)throw new IOException("download_busy");
   try(java.nio.channels.FileLock held=lease){
    if(verified())return "already_verified";
    File partial=new File(directory,"qwen.download");
    if(Files.isSymbolicLink(partial.toPath())||(partial.exists()&&!partial.isFile()))throw new IOException("invalid_partial");
    long offset=partial.length();
    if(offset>expectedSize){Files.deleteIfExists(partial.toPath());throw new IOException("partial_oversize");}
    if(offset==expectedSize){
     if(!verify(partial)){Files.deleteIfExists(partial.toPath());throw new IOException("download_integrity");}
     if(cancellation.cancelled())throw new IOException("cancelled");
     Files.move(partial.toPath(),target().toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
     return "recovered_verified";
    }
    // Reserve the entire remaining write plus headroom. A server that ignores
    // Range will restart, so check its full size separately before truncation.
    if(directory.getUsableSpace()<expectedSize-offset+RESERVE)throw new IOException("disk_reserve");
    try(DownloadResponse response=source.open(offset)){
     if(response==null||response.body==null)throw new IOException("missing_response");
     if(response.encoding!=null&&!response.encoding.equalsIgnoreCase("identity"))throw new IOException("content_encoding");
     if(response.status==206){
      String expected="bytes "+offset+"-"+(expectedSize-1)+"/"+expectedSize;
      if(!expected.equals(response.contentRange))throw new IOException("content_range");
     }else if(response.status==200){
      if(response.contentRange!=null&&!response.contentRange.isEmpty())throw new IOException("unexpected_range");
      offset=0;
     }else throw new IOException("download_status_"+response.status);
     if(response.length!=-1&&response.length!=expectedSize-offset)throw new IOException("content_length");
     if(directory.getUsableSpace()<expectedSize-offset+RESERVE)throw new IOException("disk_reserve");
     if(cancellation.cancelled())throw new IOException("cancelled");
     try(java.io.RandomAccessFile out=new java.io.RandomAccessFile(partial,"rw")){
      out.setLength(offset);out.seek(offset);
      byte[] buffer=new byte[65536];long count=offset;
      try{
       while(count<expectedSize){
        if(cancellation.cancelled())throw new IOException("cancelled");
        int n=response.body.read(buffer,0,(int)Math.min(buffer.length,expectedSize-count));
        if(n<1)throw new IOException("download_interrupted");
        out.write(buffer,0,n);count+=n;
       }
       if(cancellation.cancelled())throw new IOException("cancelled");
       if(response.body.read()!=-1){
        out.setLength(0);
        throw new IOException("download_oversize");
       }
      }finally{out.getFD().sync();}
     }
    }
    if(!verify(partial)){Files.deleteIfExists(partial.toPath());throw new IOException("download_integrity");}
    if(cancellation.cancelled())throw new IOException("cancelled");
    Files.move(partial.toPath(),target().toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
    return "download_verified";
   }
  }
 }
}

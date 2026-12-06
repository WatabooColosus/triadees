package co.wataboo.triade.standalone;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.security.MessageDigest;

/** Read-only resolver. The existing CPU provider retains all its admission checks. */
final class NativeModelResolver {
 static final long SIZE=491400032L;
 static final String SHA="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
 static File verifiedBodega(File root)throws IOException{
  return verifiedBodega(root,SIZE,SHA);
 }
 static File verifiedBodega(File root,long size,String sha)throws IOException{
  if(root==null||size<4||size>SIZE||sha==null||!sha.matches("[a-f0-9]{64}"))return null;
  File canonical=root.getCanonicalFile();
  File directory=new File(canonical,"native-models");
  File candidate=new File(directory,"qwen.gguf");
  if(Files.isSymbolicLink(directory.toPath())||Files.isSymbolicLink(candidate.toPath())
      ||!directory.getCanonicalFile().equals(directory)
      ||!candidate.getCanonicalFile().equals(candidate)
      ||!candidate.isFile()||candidate.length()!=size)return null;
  try(FileInputStream in=new FileInputStream(candidate)){
   MessageDigest d=MessageDigest.getInstance("SHA-256");
   byte[] header=new byte[4];
   new java.io.DataInputStream(in).readFully(header);
   if(header[0]!='G'||header[1]!='G'||header[2]!='U'||header[3]!='F')return null;
   d.update(header);long count=4;
   byte[] b=new byte[131072];int n;
   while((n=in.read(b))!=-1){
    if(n==0||count>size-n)return null;
    count+=n;d.update(b,0,n);
   }
   StringBuilder hex=new StringBuilder();
   for(byte v:d.digest())hex.append(String.format(java.util.Locale.ROOT,"%02x",v&255));
   if(count!=size||!sha.equals(hex.toString()))return null;
   return candidate;
  }catch(java.security.NoSuchAlgorithmException e){throw new IOException("sha256_unavailable",e);}
  catch(java.io.FileNotFoundException|java.io.EOFException e){return null;}
 }
 static String storageSource(File root,File selected)throws IOException{
  return new File(root.getCanonicalFile(),"native-models/qwen.gguf").equals(selected)
      ?"bodega_verified":"legacy_private_cache";
 }
}

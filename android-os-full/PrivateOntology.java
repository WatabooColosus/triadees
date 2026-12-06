package co.wataboo.triade.rustcore;
import android.content.Context;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Fixed private laboratory path; no bridge access to personal profile databases. */
public final class PrivateOntology {
 private PrivateOntology(){}
 private static native int callNative(byte[] path,int op,boolean authorized);
 public static synchronized int run(Context context,int op,boolean authorized)throws IOException{
  if(!authorized)return -1;
  if(op<0||op>2)return -2;
  File parent=context.getNoBackupFilesDir().getCanonicalFile();
  File dir=new File(parent,"rust-ontology-fixture-v1");
  if(!dir.isDirectory()&&!dir.mkdir())throw new IOException("private directory");
  if(Files.isSymbolicLink(dir.toPath())||!dir.getCanonicalFile().equals(dir))throw new IOException("private directory invalid");
  File db=new File(dir,"knowledge.sqlite3");
  for(String suffix:new String[]{"","-wal","-shm","-journal"}){
   File f=new File(dir,"knowledge.sqlite3"+suffix);
   if(Files.isSymbolicLink(f.toPath())||(f.exists()&&!f.isFile()))throw new IOException("private file invalid");
  }
  System.loadLibrary("triade_private_ontology");
  return callNative(db.getAbsolutePath().getBytes(StandardCharsets.UTF_8),op,true);
 }
}

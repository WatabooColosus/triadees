package co.wataboo.triade.cognitivelab;

import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.nio.charset.StandardCharsets;

/** Single private, bounded checkpoint. No credential or session token stored. */
final class DiagnosticDraft {
    final String reference, state, payload;
    DiagnosticDraft(String reference,String state,String payload){
        if(reference==null||!reference.matches("lab-observation:[a-f0-9-]{36}")||
            !("ready".equals(state)||"inflight".equals(state)||"interrupted".equals(state)||"committing".equals(state))||
            payload==null||payload.length()>4120||!StandardCharsets.US_ASCII.newEncoder().canEncode(payload))
            throw new IllegalArgumentException("draft");
        this.reference=reference;this.state=state;this.payload=payload;
    }
    private static AtomicFile file(Context c){return new AtomicFile(new File(c.getNoBackupFilesDir(),"motor-draft-v1.txt"));}
    static boolean exists(Context c){
        File base=file(c).getBaseFile();
        // Include legacy backup and an interrupted atomic write. Do not
        // silently start a new draft over an uncertain prior checkpoint.
        return base.exists()||new File(base.getPath()+".bak").exists()||new File(base.getPath()+".new").exists();
    }
    static DiagnosticDraft load(Context c)throws IOException{
        AtomicFile f=file(c);
        try(FileInputStream input=f.openRead()){
            byte[] buffer=new byte[4352];int n=0,read;
            while(n<buffer.length&&(read=input.read(buffer,n,buffer.length-n))>0)n+=read;
            if(n==buffer.length)throw new IOException("draft bounds");
            String s=new String(buffer,0,n,StandardCharsets.US_ASCII);
            String[] parts=s.split("\n",3);
            if(parts.length!=3)throw new IOException("draft format");
            return new DiagnosticDraft(parts[0],parts[1],parts[2]);
        }
    }
    void save(Context c)throws IOException{
        AtomicFile f=file(c);FileOutputStream out=null;
        try{
            out=f.startWrite();
            out.write((reference+"\n"+state+"\n"+payload).getBytes(StandardCharsets.US_ASCII));
            out.getFD().sync();
            f.finishWrite(out);out=null;
        }finally{if(out!=null)f.failWrite(out);}
    }
    static void delete(Context c){file(c).delete();}
}

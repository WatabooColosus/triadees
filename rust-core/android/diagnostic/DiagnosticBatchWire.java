package co.wataboo.triade.cognitivelab;

import java.nio.charset.StandardCharsets;

/** In-memory batch encoder. One session, explicit trials; no scheduling. */
final class DiagnosticBatchWire {
    private final boolean vulkan;
    private final StringBuilder wire;
    private int count;
    private boolean stopped;
    DiagnosticBatchWire(boolean vulkan,String installation){
        if(installation==null||!installation.matches("[A-Za-z0-9._:-]{1,64}"))
            throw new IllegalArgumentException("installation");
        this.vulkan=vulkan;
        wire=new StringBuilder("h64-v1\t"+(vulkan?"vulkan-safe-12":"cpu")+"\t"+installation);
    }
    String checkpoint(){return wire.toString();}
    static DiagnosticBatchWire restore(String payload,String installation){
        if(payload==null||payload.length()>2048)throw new IllegalArgumentException("payload");
        String[] lines=payload.split("\n",-1);
        if(lines.length<1||lines.length>13)throw new IllegalArgumentException("slots");
        boolean gpu=lines[0].equals("h64-v1\tvulkan-safe-12\t"+installation);
        DiagnosticBatchWire w=new DiagnosticBatchWire(gpu,installation);
        if(!w.checkpoint().equals(lines[0]))throw new IllegalArgumentException("installation");
        for(int i=1;i<lines.length;i++){
            String line=lines[i];
            if("T".equals(line)||"X".equals(line)){w.workerLost("T".equals(line));continue;}
            String[] f=line.split("\t",-1);
            if(f.length!=4||!"C".equals(f[0])||f[3].length()>64||f[3].length()%2!=0||!f[3].matches("[0-9a-f]*"))
                throw new IllegalArgumentException("line");
            String[] m=f[2].split(",",-1);long[] metrics=new long[m.length];
            for(int j=0;j<m.length;j++)metrics[j]=Long.parseLong(m[j]);
            byte[] out=new byte[f[3].length()/2];
            for(int j=0;j<out.length;j++)out[j]=(byte)Integer.parseInt(f[3].substring(j*2,j*2+2),16);
            w.completed(w.nextCase(),Integer.parseInt(f[1]),metrics,out);
        }
        if(!w.checkpoint().equals(payload))throw new IllegalArgumentException("noncanonical");
        return w;
    }
    boolean gpu(){return vulkan;}
    int count(){return count;}
    int nextCase(){return count/3;}
    boolean canContinue(){return !stopped&&count<12;}
    private void append(String line){
        if(!canContinue()||line.length()>160||wire.length()+line.length()+1>2048)
            throw new IllegalStateException("batch bounds");
        wire.append('\n').append(line);count++;
    }
    void completed(int testCase,int samples,long[] metrics,byte[] output){
        if(testCase!=nextCase()||metrics==null||metrics.length!=(vulkan?9:6)||samples<1||samples>10000||output==null)
            throw new IllegalArgumentException("receipt");
        // Long unexpected output is a retained incorrect observation.
        byte[] bounded=output.length>32?new byte[0]:output;
        StringBuilder line=new StringBuilder("C\t"+samples+"\t");
        for(int i=0;i<metrics.length;i++){if(i>0)line.append(',');line.append(metrics[i]);}
        line.append('\t');
        final char[] digits="0123456789abcdef".toCharArray();
        for(byte b:bounded){line.append(digits[(b&255)>>4]).append(digits[b&15]);}
        append(line.toString());
        String text=new String(bounded,StandardCharsets.UTF_8).replaceAll("^[ \\r\\n\\t]+|[. \\r\\n\\t]+$","");
        StringBuilder norm=new StringBuilder();
        for(char c:text.toCharArray())norm.append(c>='A'&&c<='Z'?(char)(c+32):c);
        String a=norm.toString();
        String[] expected={"blue","4","a","caliente"};
        if(!expected[testCase].equals(a)&&!(testCase==3&&"cálido".equals(a)))stopped=true;
    }
    void workerLost(boolean timeout){append(timeout?"T":"X");stopped=true;}
    String snapshot(){if(count==0)throw new IllegalStateException("empty");return wire.toString();}
}

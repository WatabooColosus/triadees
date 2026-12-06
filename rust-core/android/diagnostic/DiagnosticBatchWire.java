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

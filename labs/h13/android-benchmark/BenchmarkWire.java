package triade.benchmark;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Fixed diagnostic contract, not a general JSON parser or hardware attestation. */
public final class BenchmarkWire {
    private static final Pattern TOKEN=Pattern.compile("TOKEN ([0-9]{1,10}) (-|[0-9a-f]{2,2048})");
    private static final Pattern OFFLOAD=Pattern.compile("offloaded\\s+(\\d+)/(\\d+)\\s+layers to GPU",Pattern.CASE_INSENSITIVE);
    private BenchmarkWire(){}
    public static void verify(byte[] stdout,byte[] stderr,String mode)throws IOException{
        if(!"cpu".equals(mode)&&!"vulkan".equals(mode))throw new IOException("Backend inválido.");
        if(stdout.length>140000||stderr.length>1000000)throw new IOException("Evidencia demasiado extensa.");
        String[] lines=new String(stdout,StandardCharsets.US_ASCII).split("\\r?\\n",-1);
        int end=lines.length-1;
        if(end>=0&&lines[end].isEmpty())end--;
        if(end<2||end>65||!"TRIADE_GENERATION_V1".equals(lines[0])||!lines[end].equals("END "+(end-1)))throw new IOException("Protocolo inválido.");
        ByteArrayOutputStream raw=new ByteArrayOutputStream();
        for(int i=1;i<end;i++){
            Matcher m=TOKEN.matcher(lines[i]);
            if(!m.matches()||Long.parseLong(m.group(1))>4294967295L)throw new IOException("Token inválido.");
            String hex=m.group(2);
            if(hex.equals("-"))continue;
            if(hex.length()%2!=0)throw new IOException("Hex inválido.");
            for(int j=0;j<hex.length();j+=2)raw.write(Integer.parseInt(hex.substring(j,j+2),16));
        }
        // Exact fixed grammar and known answer; reject duplicate keys or coercions.
        if(!java.util.Arrays.equals(raw.toByteArray(),"{\"value\":39}".getBytes(StandardCharsets.US_ASCII)))throw new IOException("Resultado neuronal incorrecto.");
        boolean offloaded=false;
        Matcher m=OFFLOAD.matcher(new String(stderr,StandardCharsets.UTF_8));
        while(m.find()){
            try{
                long count=Long.parseLong(m.group(1)),total=Long.parseLong(m.group(2));
                if(count>total||total<1)throw new IOException("Registro GPU inválido.");
                if(count>0)offloaded=true;
            }catch(NumberFormatException e){throw new IOException("Registro GPU inválido.",e);}
        }
        if(offloaded!="vulkan".equals(mode))throw new IOException("Descarga de capas no compatible con el motor.");
    }
}

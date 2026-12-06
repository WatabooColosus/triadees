package co.wataboo.triade.cognitivelab;
import android.content.Context;
import android.net.Uri;
import android.os.SystemClock;
import java.io.*;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.atomic.AtomicBoolean;

/** Fixed catalog, no arbitrary remote URL, no model bytes in the APK. */
final class ModelProvisioner {
    private static final long MAX=600L*1024*1024;
    private static final String SOURCE="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf";
    private static final AtomicBoolean busy=new AtomicBoolean();
    private static final AtomicBoolean cancel=new AtomicBoolean();
    private static volatile String status="Sin verificar";
    static String status(){return status;}
    static boolean busy(){return busy.get();}
    static void cancel(){cancel.set(true);}
    private interface Source {InputStream open()throws Exception;}
    private static final class Download implements Closeable{
        HttpsURLConnection connection;
        InputStream open()throws Exception{
            URL url=new URL(SOURCE);
            for(int n=0;n<6;n++){
                if(!"https".equals(url.getProtocol())||url.getUserInfo()!=null)throw new IOException("redirect");
                connection=(HttpsURLConnection)url.openConnection();
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(15000);connection.setReadTimeout(15000);
                int code=connection.getResponseCode();
                if(code>=300&&code<400){
                    String location=connection.getHeaderField("Location");connection.disconnect();
                    if(location==null)throw new IOException("redirect");
                    url=new URL(url,location);continue;
                }
                if(code!=200||connection.getContentLengthLong()>MAX)throw new IOException("HTTP");
                return connection.getInputStream();
            }
            throw new IOException("redirect limit");
        }
        public void close(){if(connection!=null)connection.disconnect();}
    }
    static void download(Context context){
        launch(context,null,true);
    }
    static void importUri(Context context,Uri uri){
        if(uri==null||!"content".equals(uri.getScheme())){status="Origen no permitido";return;}
        launch(context,uri,false);
    }
    private static void launch(Context context,Uri uri,boolean remote){
        if(!busy.compareAndSet(false,true))return;
        cancel.set(false);status="Verificando almacenamiento";
        Context app=context.getApplicationContext();
        new Thread(()->{
            try{
                File target=new File(app.getFilesDir(),"qwen.gguf");
                if(BloodResources.verify(target)){status="Modelo verificado · disponible";return;}
                BloodResources.Sample sample=new BloodResources.Sample(app);
                if(sample.low||sample.memory<512||sample.thermal<0||sample.thermal>2
                    ||sample.battery<0||(sample.plugged!=1&&sample.battery<20)){
                    status="Recursos insuficientes o no verificados";return;
                }
                if(remote){try(Download d=new Download()){install(app,d::open,cancel);}}
                else install(app,()->app.getContentResolver().openInputStream(uri),cancel);
                status="Modelo verificado · disponible";
            }catch(Exception error){
                status=cancel.get()?"Adquisición cancelada":"Adquisición rechazada · "+error.getClass().getSimpleName();
            }finally{busy.set(false);}
        },"triade-model-provision").start();
    }
    // Same bounded install transaction used by the instrumentation fixture.
    static void installFixture(Context app,File source)throws Exception{
        if(!busy.compareAndSet(false,true))throw new IOException("busy");
        try{install(app,()->new FileInputStream(source),new AtomicBoolean());}
        finally{busy.set(false);}
    }
    private static void install(Context app,Source source,AtomicBoolean cancelled)throws Exception{
        File dir=app.getFilesDir().getCanonicalFile();
        File target=new File(dir,"qwen.gguf");
        if(BloodResources.verify(target))return;
        if(target.exists())throw new IOException("existing unverified file; no overwrite");
        if(dir.getUsableSpace()<MAX+64L*1024*1024)throw new IOException("storage");
        File part=File.createTempFile("qwen-", ".part",dir);
        long start=SystemClock.elapsedRealtime();
        try{
            try(InputStream in=source.open();FileOutputStream out=new FileOutputStream(part)){
                if(in==null)throw new IOException("source");
                byte[] buffer=new byte[65536];long count=0;int n;
                while((n=in.read(buffer))!=-1){
                    if(cancelled.get()||SystemClock.elapsedRealtime()-start>600000)throw new IOException("cancelled or timeout");
                    count+=n;if(count>MAX)throw new IOException("size limit");
                    out.write(buffer,0,n);status="Recibidos "+(count/1048576)+" MiB · sin verificar";
                }
                out.getFD().sync();
            }
            if(cancelled.get()||!BloodResources.verify(part))throw new IOException("SHA-256 mismatch");
            if(cancelled.get()||target.exists())throw new IOException("cancelled or target exists");
            Files.move(part.toPath(),target.toPath(),StandardCopyOption.ATOMIC_MOVE);
        }finally{if(part.exists())part.delete();}
    }
}

package triade.benchmark;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.widget.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.json.*;
import triade.telemetry.AndroidCollector;

/** Separate, offline, opt-in physical diagnostic. No production admission. */
public final class MainActivity extends Activity {
    private static final String MODEL_SHA="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    private static final long MODEL_BYTES=491400032L;
    private static final String[] ORDER={"cpu","vulkan","vulkan","cpu","cpu","vulkan"};
    private static final AtomicBoolean BUSY=new AtomicBoolean();
    private volatile boolean cancelled;
    private volatile boolean benchmarking;
    private volatile java.lang.Process child;
    private TextView status;
    private Button importModel, run, export;
    private File lastReport;
    private static native String gpuIdentity();

    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        LinearLayout panel=new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);panel.setPadding(24,24,24,24);
        TextView title=new TextView(this);title.setText("TRÍADE • Laboratorio CPU / Vulkan");title.setTextSize(24);panel.addView(title);
        TextView note=new TextView(this);
        note.setText("Agencia Digital Wataboo. Diagnóstico experimental. Sin root, sin red, sin modificar Tríade OS. Importa Qwen 0.5B Q4_K_M verificado; ejecuta seis pruebas y exporta sus evidencias.");
        panel.addView(note);
        importModel=new Button(this);importModel.setText("Importar modelo GGUF");panel.addView(importModel);
        run=new Button(this);run.setText("Iniciar comparación física");panel.addView(run);
        export=new Button(this);export.setText("Exportar informe ZIP");panel.addView(export);
        status=new TextView(this);status.setTextIsSelectable(true);panel.addView(status);
        ScrollView scroll=new ScrollView(this);scroll.addView(panel);setContentView(scroll);
        String previous=getPreferences(MODE_PRIVATE).getString("last_report","");
        if(previous.matches("report-[a-f0-9-]{36}")){
            File f=new File(getFilesDir(),previous);
            if(new File(f,"report.json").isFile())lastReport=f;
        }
        refresh("Importa el modelo o inicia una prueba explícita.");
        importModel.setOnClickListener(v->{
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("*/*");
            startActivityForResult(i,1);
        });
        run.setOnClickListener(v->launch(()->{
            benchmarking=true;
            try{benchmark();}finally{benchmarking=false;}
        }));
        export.setOnClickListener(v->{
            Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("application/zip");i.putExtra(Intent.EXTRA_TITLE,"triade-benchmark.zip");startActivityForResult(i,2);
        });
    }
    private void refresh(String text){
        status.setText(text);
        boolean idle=!BUSY.get();
        importModel.setEnabled(idle);run.setEnabled(idle&&new File(getFilesDir(),"qwen.gguf").isFile());export.setEnabled(idle&&lastReport!=null);
    }
    private interface Job{void run()throws Exception;}
    private void launch(Job job){
        if(!BUSY.compareAndSet(false,true))return;
        cancelled=false;
        refresh("Procesando. Mantén abierto el laboratorio.");
        new Thread(()->{
            String message;
            try{job.run();message="Operación completada.";}
            catch(Exception|LinkageError e){message="DETENIDO: "+e.getClass().getSimpleName()+" "+e.getMessage();}
            finally{BUSY.set(false);}
            final String result=message;
            runOnUiThread(()->{if(!isDestroyed())refresh(result);});
        },"triade-benchmark").start();
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK||data==null||data.getData()==null)return;
        Uri uri=data.getData();
        if(request==1)launch(()->importFile(uri));
        if(request==2&&lastReport!=null){File directory=lastReport;launch(()->exportZip(uri,directory));}
    }
    private static String hex(byte[] bytes){
        StringBuilder out=new StringBuilder();for(byte b:bytes)out.append(String.format(java.util.Locale.ROOT,"%02x",b&255));return out.toString();
    }
    private static String sha(File f)throws Exception{
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] buffer=new byte[65536];int n;while((n=in.read(buffer))!=-1)d.update(buffer,0,n);}
        return hex(d.digest());
    }
    private void importFile(Uri uri)throws Exception{
        File tmp=new File(getFilesDir(),"qwen.import");File dest=new File(getFilesDir(),"qwen.gguf");
        if(getFilesDir().getUsableSpace()<MODEL_BYTES+128L*1024*1024)throw new IOException("Espacio insuficiente.");
        long count=0;
        try{
            MessageDigest d=MessageDigest.getInstance("SHA-256");
            try(InputStream in=getContentResolver().openInputStream(uri);FileOutputStream out=new FileOutputStream(tmp)){
                if(in==null)throw new IOException("No se pudo abrir el modelo.");
                byte[] buf=new byte[65536];int n;
                while((n=in.read(buf))!=-1){
                    if(cancelled||count+n>MODEL_BYTES)throw new IOException("Importación cancelada o tamaño inválido.");
                    out.write(buf,0,n);d.update(buf,0,n);count+=n;
                }
                out.getFD().sync();
            }
            if(count!=MODEL_BYTES||!MODEL_SHA.equals(hex(d.digest())))throw new IOException("SHA256 o tamaño no coinciden.");
            android.system.Os.rename(tmp.getAbsolutePath(),dest.getAbsolutePath());
        }finally{if(tmp.exists())tmp.delete();}
    }
    private static final class Sample{
        final long ram;final int battery,thermal;final String wire;
        Sample(String value,long now)throws Exception{
            wire=value;String[] p=value.split(",",-1);
            if(p.length!=7||!p[0].equals("TRIADE_TELEMETRY_V1"))throw new IOException("Telemetría inválida.");
            long age=now-Long.parseLong(p[1]);ram=Long.parseLong(p[2]);battery=Integer.parseInt(p[4]);thermal=Integer.parseInt(p[6]);
            if(age<0||age>5000||!p[3].equals("0")||battery<25||battery>100||thermal!=0)throw new IOException("Recursos no autorizados: "+value);
        }
    }
    private Sample sample(long min)throws Exception{
        String wire=AndroidCollector.collect(this);
        Sample s=new Sample(wire,SystemClock.elapsedRealtime());
        if(s.ram<min)throw new IOException("RAM disponible insuficiente: "+s.ram+" MiB");
        return s;
    }
    private void benchmark()throws Exception{
        File model=new File(getFilesDir(),"qwen.gguf");
        if(model.length()!=MODEL_BYTES||!MODEL_SHA.equals(sha(model)))throw new IOException("Modelo no verificado.");
        System.loadLibrary("triade_benchmark_identity");
        String driver=gpuIdentity();
        if(driver==null||driver.isEmpty())throw new IOException("GPU física única no identificada.");
        String session=UUID.randomUUID().toString();
        File root=new File(getFilesDir(),"report-"+session);
        if(!root.mkdir())throw new IOException("No se pudo crear informe.");
        File slot=new File(getFilesDir(),"native.slot");
        File launcher=new File(getApplicationInfo().nativeLibraryDir,"libtriade_benchmark_launcher.so");
        if(!launcher.canExecute())throw new IOException("Lanzador nativo no ejecutable.");
        JSONArray samples=new JSONArray();
        for(int i=0;i<ORDER.length;i++){
            if(cancelled)throw new IOException("Cancelado.");
            String mode=ORDER[i];
            if(!driver.equals(gpuIdentity()))throw new IOException("Identidad GPU cambió.");
            Sample before=sample(1792);
            File stdout=new File(root,i+"-"+mode+".stdout"),stderr=new File(root,i+"-"+mode+".stderr");
            final String progress="Prueba "+(i+1)+"/6 • "+mode;
            runOnUiThread(()->{if(!isDestroyed())status.setText(progress);});
            long start=SystemClock.elapsedRealtime();
            java.lang.Process p=new ProcessBuilder(launcher.getAbsolutePath(),mode,model.getAbsolutePath(),slot.getAbsolutePath())
                .redirectOutput(stdout).redirectError(stderr).start();
            child=p;
            int exit;
            try{
                try(OutputStream input=p.getOutputStream()){input.write('G');input.flush();}
                long deadline=start+90000;
                while(!p.waitFor(200,TimeUnit.MILLISECONDS)){
                    if(cancelled||SystemClock.elapsedRealtime()>deadline||stdout.length()>1000000||stderr.length()>1000000){
                        throw new IOException("Tiempo, tamaño o cancelación.");
                    }
                    sample(1024);
                }
                exit=p.exitValue();
            }finally{
                if(p.isAlive()){p.destroyForcibly();p.waitFor(5,TimeUnit.SECONDS);}
                child=null;
            }
            long elapsed=SystemClock.elapsedRealtime()-start;
            if(exit!=0||stdout.length()>1000000||stderr.length()>1000000)throw new IOException("Motor "+mode+" exit="+exit);
            if(cancelled)throw new IOException("Cancelado.");
            BenchmarkWire.verify(java.nio.file.Files.readAllBytes(stdout.toPath()),java.nio.file.Files.readAllBytes(stderr.toPath()),mode);
            Sample after=sample(1024);
            if(!driver.equals(gpuIdentity()))throw new IOException("Identidad GPU cambió.");
            JSONObject row=new JSONObject();
            row.put("mode",mode).put("session",session).put("driver",driver).put("exit",exit).put("wall_ms",elapsed)
               .put("thermal_before",before.thermal).put("thermal_after",after.thermal)
               .put("battery_before",before.battery).put("battery_after",after.battery)
               .put("ram_mib_before",before.ram).put("ram_mib_after",after.ram)
               .put("telemetry_before",before.wire).put("telemetry_after",after.wire)
               .put("stdout_sha256",sha(stdout)).put("stderr_sha256",sha(stderr));
            samples.put(row);
        }
        JSONObject report=new JSONObject().put("model_sha256",MODEL_SHA).put("backend_order",new JSONArray(java.util.Arrays.asList(ORDER)))
            .put("session",session).put("driver",driver).put("android_api",Build.VERSION.SDK_INT)
            .put("build_fingerprint",Build.FINGERPRINT).put("device",Build.MODEL).put("samples",samples)
            .put("physical_certified",false).put("production",false);
        File reportFile=new File(root,"report.json");
        try(FileOutputStream out=new FileOutputStream(reportFile)){out.write(report.toString(2).getBytes(java.nio.charset.StandardCharsets.UTF_8));out.getFD().sync();}
        lastReport=root;
        getPreferences(MODE_PRIVATE).edit().putString("last_report",root.getName()).commit();
    }
    private void exportZip(Uri uri,File directory)throws Exception{
        try(OutputStream stream=getContentResolver().openOutputStream(uri,"w")){
            if(stream==null)throw new IOException("No se pudo exportar.");
            try(ZipOutputStream zip=new ZipOutputStream(stream)){
                byte[] buf=new byte[65536];
                File[] files=directory.listFiles();
                if(files==null)throw new IOException("Informe no disponible.");
                for(File f:files){
                    if(!f.isFile()||f.length()>1000000)throw new IOException("Archivo inválido.");
                    zip.putNextEntry(new ZipEntry(f.getName()));
                    try(InputStream in=new FileInputStream(f)){int n;while((n=in.read(buf))!=-1)zip.write(buf,0,n);}
                    zip.closeEntry();
                }
            }
        }
    }
    @Override protected void onStop(){
        if(benchmarking){
            cancelled=true;
            java.lang.Process p=child;if(p!=null&&p.isAlive())p.destroyForcibly();
        }
        super.onStop();
    }
    @Override protected void onDestroy(){
        cancelled=true;
        java.lang.Process p=child;if(p!=null&&p.isAlive())p.destroyForcibly();
        super.onDestroy();
    }
}

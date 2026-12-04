#!/usr/bin/env bash
set -euo pipefail
# Applied after the pinned, certified convergence bootstrap.
python3 - <<'PY'
from pathlib import Path
def edit(path,pairs):
    p=Path(path);s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a[:100])
        s=s.replace(a,b,1)
    p.write_text(s)
edit("app/src/main/java/co/wataboo/triade/Updates.java",[
    (" static final AtomicBoolean busy=new AtomicBoolean();"," static final AtomicBoolean busy=new AtomicBoolean();\n static final DownloadProgress progress=new DownloadProgress();"),
    (" static void download(String raw,OutputStream out,long limit) throws Exception{"," static void download(String raw,OutputStream out,long limit) throws Exception{download(raw,out,limit,null);}\n static void download(String raw,OutputStream out,long limit,DownloadProgress tracker) throws Exception{"),
    ("out.write(b,0,n);}}\n    return;","out.write(b,0,n);if(tracker!=null)tracker.advance(count,android.os.SystemClock.elapsedRealtime());}}\n    return;"),
    ('   j.put("version",p.versionName','''   if(!busy.get()&&(message.startsWith("Descargando versión ")||message.startsWith("Verificando descarga")||message.equals("Consultando canal firmado")||message.equals("Guardando actualización"))){
    message="Operación anterior interrumpida. Pulsa Buscar y descargar para reintentar.";
   }
   if(busy.get()){
    DownloadProgress.Snapshot d=progress.snapshot(android.os.SystemClock.elapsedRealtime());
    if(d.total>0)j.put("progress",new JSONObject().put("phase",d.phase).put("received",d.received).put("total",d.total).put("percent",d.percent).put("bytesPerSecond",d.bytesPerSecond).put("etaSeconds",d.etaSeconds).put("idleSeconds",d.idleSeconds));
   }
   j.put("version",p.versionName'''),
    ('  File tmp=new File(folder(c),"download.tmp.apk");','  progress.clear();\n  File tmp=new File(folder(c),"download.tmp.apk");'),
    ('   status(c,"Descargando versión "+best+" ("+(size/1048576)+" MiB)");\n   try(FileOutputStream out=new FileOutputStream(tmp)){download(base+ASSET,out,LIMIT);out.getFD().sync();}\n   if(tmp.length()!=size)throw new IOException("Tamaño descargado inconsistente");\n   verify(c,tmp,best,hash);','''   progress.begin(size,android.os.SystemClock.elapsedRealtime());
   status(c,"Descargando versión "+best+" ("+(size/1048576)+" MiB)");
   try(FileOutputStream out=new FileOutputStream(tmp)){download(base+ASSET,out,size,progress);out.getFD().sync();}
   if(tmp.length()!=size)throw new IOException("Tamaño descargado inconsistente");
   progress.phase("verifying");status(c,"Verificando descarga: SHA-256, identidad y firma");
   verify(c,tmp,best,hash);'''),
    ('   Files.move(tmp.toPath(),apk(c).toPath(),','   progress.phase("saving");status(c,"Guardando actualización");\n   Files.move(tmp.toPath(),apk(c).toPath(),'),
    ('busy.set(false);}\n }\n static void notifyReady','busy.set(false);progress.clear();}\n }\n static void notifyReady'),
])
edit("ui.jsx",[
    ("function App(){","""function DownloadStatus({update}){
 const p=update?.progress;
 if(!update?.busy||!p||!(p.total>0))return null;
 const mib=v=>(v/1048576).toFixed(1);
 const waiting=p.phase==='downloading'&&p.idleSeconds>=8;
 const eta=p.etaSeconds>=0? (p.etaSeconds>=60?Math.ceil(p.etaSeconds/60)+' min':Math.ceil(p.etaSeconds)+' s'):'Calculando';
 const phase=p.phase==='verifying'?'Verificando integridad y firma':p.phase==='saving'?'Guardando APK verificada':waiting?'Esperando datos de GitHub':'Descargando actualización';
 return <div className="download-progress">
   <div className="row"><strong>{phase}</strong><strong>{p.percent.toFixed(1)} %</strong></div>
   <progress max={p.total} value={p.received} aria-label="Progreso de descarga de la APK"/>
   <div className="row"><span>{mib(p.received)} de {mib(p.total)} MiB</span>{p.phase==='downloading'&&!waiting&&<span>{p.bytesPerSecond>0?mib(p.bytesPerSecond)+' MiB/s':'Calculando velocidad'}</span>}</div>
   {p.phase==='downloading'&&<small>{waiting?'Sin datos nuevos durante '+p.idleSeconds+' s. Si persiste, se mostrará un error de conexión.':'Tiempo restante estimado: '+eta}</small>}
   {p.phase!=='downloading'&&<small>Descarga completa. Esperando comprobaciones de seguridad.</small>}
 </div>
}
function App(){"""),
    ("{s.update?.scheduleWarning&&<p className=\"warn\">","<DownloadStatus update={s.update}/>{s.update?.scheduleWarning&&<p className=\"warn\">"),
])
with Path("app/src/main/assets/style.css").open("a") as f:
    f.write("\n.download-progress{padding:14px;margin:14px 0;border:1px solid #36536e;border-radius:14px;background:#0d2033}.download-progress progress{display:block;width:100%;height:18px;margin:12px 0;accent-color:#45cfc3;appearance:none;border:0;border-radius:12px;overflow:hidden;background:#253d50}.download-progress progress::-webkit-progress-bar{background:#253d50;border-radius:12px}.download-progress progress::-webkit-progress-value{background:linear-gradient(90deg,#8778e8,#45cfc3);border-radius:12px}.download-progress small{display:block;margin-top:9px;color:#b2c8db}\n")
PY
cat > app/src/main/java/co/wataboo/triade/DownloadProgress.java <<'EOF'
package co.wataboo.triade;

/** Thread-safe, actual byte counts, monotonic clock. No network or Android dependency. */
final class DownloadProgress {
 private long total,received,started,last,windowStart,windowBytes;
 private double speed;
 private String stage="idle";
 synchronized void clear(){total=received=started=last=windowStart=windowBytes=0;speed=0;stage="idle";}
 synchronized void begin(long size,long now){
  if(size<=0)throw new IllegalArgumentException("invalid download size");
  clear();total=size;started=last=windowStart=now;stage="downloading";
 }
 synchronized void advance(long count,long now){
  if(!"downloading".equals(stage)||count<received||count>total||now<last)throw new IllegalArgumentException("invalid byte progress");
  if(count>received)last=now;
  received=count;
  if(now-windowStart>=1000){
   double sample=(received-windowBytes)*1000.0/(now-windowStart);
   speed=speed>0?0.65*speed+0.35*sample:sample;
   windowStart=now;windowBytes=received;
  }
 }
 synchronized void phase(String value){
  if(received!=total||total<=0)throw new IllegalStateException("incomplete transfer");
  if(("verifying".equals(value)&&"downloading".equals(stage))||("saving".equals(value)&&"verifying".equals(stage)))stage=value;
  else throw new IllegalArgumentException("invalid phase");
 }
 synchronized Snapshot snapshot(long now){
  long idle=Math.max(0,now-last)/1000;
  boolean downloading="downloading".equals(stage);
  double rate=downloading&&idle<8?speed:0;
  long eta=rate>0&&received<total?(long)Math.ceil((total-received)/rate):-1;
  return new Snapshot(stage,received,total,total>0?100.0*received/total:0,rate,eta,idle);
 }
 static final class Snapshot {
  final String phase;
  final long received,total,etaSeconds,idleSeconds;
  final double percent,bytesPerSecond;
  Snapshot(String p,long r,long t,double pc,double b,long e,long i){
   phase=p;received=r;total=t;percent=pc;bytesPerSecond=b;etaSeconds=e;idleSeconds=i;
  }
 }
}
EOF
cat > /tmp/DownloadProgressTest.java <<'EOF'
package co.wataboo.triade;
public class DownloadProgressTest {
 static void require(boolean ok){if(!ok)throw new AssertionError("download progress contract");}
 public static void main(String[] args){
  DownloadProgress p=new DownloadProgress();
  require(p.snapshot(1000).total==0);
  p.begin(1000,1000);
  require(p.snapshot(1000).percent==0);
  p.advance(250,2000);
  DownloadProgress.Snapshot a=p.snapshot(2000);
  require(a.received==250&&a.percent==25&&a.bytesPerSecond==250&&a.etaSeconds==3);
  require(p.snapshot(10000).idleSeconds==8&&p.snapshot(10000).bytesPerSecond==0&&p.snapshot(10000).etaSeconds==-1);
  try{p.phase("verifying");throw new AssertionError("premature verification");}catch(IllegalStateException expected){}
  try{p.advance(1001,11000);throw new AssertionError("oversize accepted");}catch(IllegalArgumentException expected){}
  try{p.advance(249,11000);throw new AssertionError("nonmonotonic count");}catch(IllegalArgumentException expected){}
  p.advance(1000,11000);require(p.snapshot(11000).percent==100);
  p.phase("verifying");require(p.snapshot(11001).phase.equals("verifying"));
  p.phase("saving");require(p.snapshot(11002).phase.equals("saving"));
  p.clear();require(p.snapshot(11003).total==0);
  System.out.println("DOWNLOAD_PROGRESS_CONTRACT: PASS");
 }
}
EOF
TEST_DIR="$(mktemp -d)"
javac -d "$TEST_DIR" app/src/main/java/co/wataboo/triade/DownloadProgress.java /tmp/DownloadProgressTest.java
java -cp "$TEST_DIR" co.wataboo.triade.DownloadProgressTest
rm -rf "$TEST_DIR" /tmp/DownloadProgressTest.java

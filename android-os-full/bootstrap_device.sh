#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../android-native"
bash ../android-os-cognition/bootstrap.sh
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
python3 ../android-os-full/package_full.py .. "$STAGE/package"
(cd "$STAGE/package" && python3 -m zipfile -c "$STAGE/full-runner.zip" .)
# Rebuild archive with exact file-only names from the manifest.
python3 - "$STAGE/package" app/src/main/assets/full-runner.zip <<'PY'
import json,sys,zipfile
from pathlib import Path
src=Path(sys.argv[1])
names=json.loads((src/"FULL_PACKAGE_MANIFEST.json").read_text())["sha256"]
with zipfile.ZipFile(sys.argv[2],"w",compression=zipfile.ZIP_DEFLATED) as z:
    for name in sorted([*names,"FULL_PACKAGE_MANIFEST.json"]):
        z.write(src/name,name)
PY
cp ../android-os-full/device_probe.py app/src/main/python/
python3 - <<'PY'
from pathlib import Path
def edit(path,a,b):
    p=Path(path); s=p.read_text()
    assert s.count(a)==1,(path,a)
    p.write_text(s.replace(a,b,1))
edit("app/build.gradle","buildPython 'python3.13'","buildPython 'python3.13'; pip { install 'psutil>=7.0.0'; install 'pydantic>=2.0'; install 'httpx>=0.27'; install 'fastapi>=0.115'; install 'cryptography>=42.0'; install 'argon2-cffi>=23.1'; install 'email-validator>=2.2'; install 'uvicorn>=0.30' }")
edit("app/src/main/AndroidManifest.xml",'  <activity android:name="co.wataboo.triade.standalone.MainActivity"', '  <activity android:name="co.wataboo.triade.standalone.FullProbeActivity" android:exported="false" android:process=":full_probe"/>\n  <activity android:name="co.wataboo.triade.standalone.MainActivity"')
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java",'page.addView(button("Probar ciclo cognitivo",','page.addView(button("Probar Runner original",()->{if(!active)startActivity(new android.content.Intent(this,FullProbeActivity.class));}));\n  page.addView(button("Probar ciclo cognitivo",')
PY
cat > app/src/main/java/co/wataboo/triade/standalone/FullProbeActivity.java <<'EOF'
package co.wataboo.triade.standalone;

import android.app.Activity;
import android.app.ActivityManager;
import android.os.Bundle;
import android.os.Build;
import android.os.StatFs;
import android.widget.TextView;
import android.widget.LinearLayout;
import android.widget.Button;
import android.widget.ScrollView;
import android.graphics.Color;
import android.util.Log;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONObject;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

public final class FullProbeActivity extends Activity {
 private TextView status;
 private static boolean used=false;
 @Override public void onCreate(Bundle b){
  super.onCreate(b);
  ScrollView scroll=new ScrollView(this);LinearLayout page=new LinearLayout(this);page.setOrientation(1);
  page.setPadding(24,32,24,24);page.setBackgroundColor(Color.rgb(10,23,40));scroll.addView(page);setContentView(scroll);
  status=new TextView(this);status.setTextColor(Color.WHITE);status.setTextSize(17);
  status.setText("Runner original · prueba aislada. No usa memoria estable ni historial real.");
  Button run=new Button(this);run.setText("Ejecutar Runner completo");page.addView(run);page.addView(status);
  run.setOnClickListener(v->{if(used)return;used=true;run.setEnabled(false);status.setText("Ejecutando certificación local…");new Thread(this::probe,"full-runner-probe").start();});
 }
 private void probe(){
  String message;
  try{
   if(!ApplicationProcess.isFullProbe())throw new IllegalStateException("isolated process required");
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   getSystemService(ActivityManager.class).getMemoryInfo(m);
   StatFs disk=new StatFs(getCacheDir().getAbsolutePath());
   JSONObject t=new JSONObject().put("source","android_java").put("cpu_count",Runtime.getRuntime().availableProcessors()).put("ram_total_bytes",m.totalMem).put("ram_available_bytes",m.availMem).put("disk_total_bytes",disk.getTotalBytes()).put("disk_free_bytes",disk.getAvailableBytes()).put("machine",Build.SUPPORTED_ABIS[0]).put("os_name","Android");
   File archive=File.createTempFile("full-source-",".zip",getCacheDir());
   try(InputStream in=getAssets().open("full-runner.zip");FileOutputStream out=new FileOutputStream(archive)){byte[] buffer=new byte[65536];for(int n;(n=in.read(buffer))!=-1;)out.write(buffer,0,n);}
   if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));
   String raw=Python.getInstance().getModule("device_probe").callAttr("run",archive.getAbsolutePath(),getCacheDir().getAbsolutePath(),t.toString(),new ProviderTransport(getApplicationContext())).toString();
   JSONObject result=new JSONObject(raw);
   if(!"DEVICE_RUNNER_PASS".equals(result.optString("status")))throw new IllegalStateException(result.optString("blocker","Runner blocked"));
   if(!result.optBoolean("real_android_inference")||result.getInt("native_calls")<1)throw new IllegalStateException("native evidence missing");
   Log.i("TriadeFull","DEVICE_RUNNER_PASS calls="+result.getInt("native_calls")+" trace="+result.getString("trace")+" sqlite="+result.getString("sqlite_integrity"));
   message="Runner original aprobado en perfil de certificación. Memoria estable no modificada.";
  }catch(Exception|LinkageError e){Log.e("TriadeFull","DEVICE_RUNNER_BLOCKED",e);message="Bloqueado: "+e.getClass().getSimpleName()+" "+e.getMessage();}
  final String result=message;runOnUiThread(()->status.setText(result));
 }
 static final class ApplicationProcess {
  static boolean isFullProbe(){
   if(Build.VERSION.SDK_INT>=28)return android.app.Application.getProcessName().endsWith(":full_probe");
   return false;
  }
 }
}
EOF
echo "FULL_RUNNER_DEVICE_PROBE_GENERATED"

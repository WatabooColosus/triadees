#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p app/src/main/java/co/wataboo/triade/standalone app/src/main/python/triade/core app/src/main/res/drawable
# Copy only audited, pure-Python core modules from the checked-out revision.
for p in triade/__init__.py triade/core/__init__.py triade/core/contracts.py triade/core/triadic_cycle.py triade/core/verification.py; do
    cp "../$p" "app/src/main/python/$p"
done
git -C .. rev-parse HEAD > app/src/main/python/core_revision.txt
cat > settings.gradle <<'EOF'
pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }
rootProject.name = 'TriadeStandalone'
include ':app'
EOF
cat > build.gradle <<'EOF'
plugins {
 id 'com.android.application' version '8.7.3' apply false
 id 'com.chaquo.python' version '17.2.0' apply false
}
EOF
cat > app/build.gradle <<'EOF'
plugins {
 id 'com.android.application'
 id 'com.chaquo.python'
}
android {
 namespace 'co.wataboo.triade.standalone'
 compileSdk 35
 defaultConfig {
  applicationId 'co.wataboo.triade.standalone'
  minSdk 26
  targetSdk 35
  versionCode 1
  versionName '0.1-runtime-lab'
  ndk { abiFilters 'arm64-v8a', 'x86_64' }
 }
 compileOptions { sourceCompatibility JavaVersion.VERSION_17; targetCompatibility JavaVersion.VERSION_17 }
}
chaquopy {
 defaultConfig {
  version = '3.13'
  buildPython 'python3.13'
 }
}
EOF
cat > app/src/main/AndroidManifest.xml <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
 <application android:label="Tríade Runtime Lab" android:icon="@drawable/logo" android:allowBackup="false" android:theme="@android:style/Theme.Material.NoActionBar">
  <activity android:name=".MainActivity" android:exported="true">
   <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
  </activity>
 </application>
</manifest>
EOF
cat > app/src/main/res/drawable/logo.xml <<'EOF'
<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
 <path android:fillColor="#0A1728" android:pathData="M0,0H108V108H0Z"/>
 <path android:strokeColor="#36E6DC" android:strokeWidth="4" android:fillColor="#00000000" android:pathData="M54,18L89,79L19,79Z"/>
 <path android:strokeColor="#A78BFA" android:strokeWidth="4" android:fillColor="#00000000" android:pathData="M54,31L54,62L31,75M54,62L77,75"/>
 <path android:fillColor="#36E6DC" android:pathData="M54,10A8,8 0,1 1,54,26A8,8 0,1 1,54,10M19,71A8,8 0,1 1,19,87A8,8 0,1 1,19,71M89,71A8,8 0,1 1,89,87A8,8 0,1 1,89,71"/>
</vector>
EOF
cat > app/src/main/python/standalone_runtime.py <<'EOF'
"""Native Android runtime foundation, not a conversational or inference engine."""
import hashlib
import json
import platform
import sqlite3
import sys
import uuid
from contextlib import closing
from pathlib import Path
from triade.core.contracts import InputPacket, SignalPacket, MemoryPacket, CrystalPacket, SafetyPacket, OutputPacket
from triade.core.triadic_cycle import build_triadic_cycle_trace, verify_triadic_cycle_trace
from triade.core.verification import Verifier

REVISION = Path(__file__).with_name("core_revision.txt").read_text().strip()

def connect(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "runtime.sqlite3", timeout=5)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, body TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
        con.commit()
        return con
    except BaseException:
        con.close()
        raise

def core_probe():
    packet = InputPacket("offline runtime fixture", source="android-runtime-test")
    rid = packet.run_id
    signals = SignalPacket(rid, "diagnostic", "neutral", "low", "low")
    memory = MemoryPacket(rid, semantic_recall={"status":"unavailable"})
    crystal = CrystalPacket(rid)
    safety = SafetyPacket(rid, "approved", "low")
    output = OutputPacket(rid, "fixture only", model_ok=False)
    trace = build_triadic_cycle_trace(
        input_packet=packet, signals=signals, memory=memory, crystal=crystal,
        plan={"run_id":rid,"goal":"runtime fixture","steps":[],"tools":[]},
        safety=safety, output=output, hypothalamus_model_result={"ok":False})
    assert verify_triadic_cycle_trace(trace)["status"] == "verified"
    assert "central_model" in trace.degraded_components
    trace.final_action["response"] = "tampered"
    assert verify_triadic_cycle_trace(trace)["status"] == "failed"
    report = Verifier().verify(output, safety, crystal, memory)
    assert report.run_id == rid
    return {"contracts":"PASS","trace_integrity":"PASS","tamper_detection":"PASS","verifier":"PASS","fixture":True,"inference":False}

def probe(root):
    with closing(connect(root)) as con:
        old = con.execute("SELECT value FROM checks WHERE id=1").fetchone()
        if old is None:
            marker = uuid.uuid4().hex
            con.execute("INSERT INTO checks VALUES (1,?)",(marker,))
            con.commit()
            recovered = False
        else:
            marker = old[0]
            recovered = True
        con.execute("CREATE VIRTUAL TABLE temp.fts_probe USING fts5(body)")
        con.execute("INSERT INTO fts_probe VALUES (?)",("triade runtime",))
        assert con.execute("SELECT count(*) FROM fts_probe WHERE fts_probe MATCH ?",("triade",)).fetchone()[0] == 1
        integrity = con.execute("PRAGMA quick_check").fetchone()[0]
        assert integrity == "ok"
    with closing(connect(root)) as con:
        assert con.execute("SELECT value FROM checks WHERE id=1").fetchone()[0] == marker
    return {"status":"PASS","python":sys.version.split()[0],"architecture":platform.machine(),"sqlite":sqlite3.sqlite_version,"fts5":True,"quick_check":integrity,"persistent_marker":marker,"recovered_previous":recovered,"core":core_probe(),"source_revision":REVISION,"termux_dependency":False,"llm_loaded":False}

def dispatch(root, command):
    if not isinstance(command,str) or len(command)>2048:
        raise ValueError("command limit")
    name, _, arg = command.strip().partition(" ")
    if name == "help":
        result = {"commands":["help","doctor","version","memory.list","memory.add <texto>","memory.read <id>","memory.delete <id>","sha256 <texto>"],"shell":False,"arbitrary_code":False}
    elif name == "doctor":
        result = probe(root)
    elif name == "version":
        result = {"python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"source_revision":REVISION}
    elif name == "sha256":
        result = {"sha256":hashlib.sha256(arg.encode()).hexdigest()}
    elif name in ("memory.list","memory.add","memory.read","memory.delete"):
        with closing(connect(root)) as con:
            if name == "memory.add":
                if not arg.strip() or len(arg)>2000: raise ValueError("note length")
                ident=uuid.uuid4().hex
                con.execute("INSERT INTO notes(id,body) VALUES (?,?)",(ident,arg))
                con.commit()
                result={"saved":ident}
            elif name == "memory.list":
                rows=con.execute("SELECT id,created FROM notes ORDER BY rowid DESC LIMIT 100").fetchall()
                result={"notes":[{"id":a,"created":b} for a,b in rows]}
            elif name == "memory.read":
                row=con.execute("SELECT body FROM notes WHERE id=?",(arg,)).fetchone()
                result={"body":row[0]} if row else {"error":"not found"}
            else:
                count=con.execute("DELETE FROM notes WHERE id=?",(arg,)).rowcount
                con.commit()
                result={"deleted":count}
    else:
        result={"error":"unknown command; use help"}
    return json.dumps(result,ensure_ascii=False)
EOF
cat > app/src/main/java/co/wataboo/triade/standalone/MainActivity.java <<'EOF'
package co.wataboo.triade.standalone;

import android.app.*;
import android.os.*;
import android.content.*;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONObject;
import java.io.File;
import java.util.concurrent.*;

public class MainActivity extends Activity {
 private static final int BG=Color.rgb(10,23,40), CARD=Color.rgb(32,57,80), ACCENT=Color.rgb(120,221,235), TEXT=Color.rgb(239,248,255);
 private static final ExecutorService worker=Executors.newSingleThreadExecutor();
 private LinearLayout page;
 private TextView console;
 private EditText command;
 private boolean active;
 private volatile boolean destroyed;
 private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
 private GradientDrawable shape(int color){GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(16));return g;}
 private TextView label(String text,int size,int color){TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setTextColor(color);v.setPadding(dp(8),dp(8),dp(8),dp(8));return v;}
 private Button button(String text,Runnable r){Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setTextColor(TEXT);b.setBackground(shape(CARD));b.setMinHeight(dp(54));b.setPadding(dp(10),dp(8),dp(10),dp(8));b.setOnClickListener(v->r.run());return b;}
 @Override public void onCreate(Bundle b){
  super.onCreate(b);
  ScrollView sc=new ScrollView(this);sc.setBackgroundColor(BG);sc.setFillViewport(true);
  page=new LinearLayout(this);page.setOrientation(LinearLayout.VERTICAL);page.setPadding(dp(18),dp(16),dp(18),dp(28));sc.addView(page);setContentView(sc);
  if(Build.VERSION.SDK_INT>=35){sc.setOnApplyWindowInsetsListener((v,in)->{android.graphics.Insets i=in.getInsets(WindowInsets.Type.systemBars());v.setPadding(i.left,i.top,i.right,i.bottom);return in;});sc.requestApplyInsets();}
  TextView title=label("Ω TRÍADE",34,ACCENT);title.setGravity(Gravity.CENTER);title.setTypeface(null,Typeface.BOLD);page.addView(title);
  TextView sub=label("Agencia Digital Wataboo · Runtime Lab",15,TEXT);sub.setGravity(Gravity.CENTER);page.addView(sub);
  page.addView(label("Instancia experimental independiente. Sin Termux, sin servidor HTTP, sin permisos de red. No incluye todavía un LLM.",14,TEXT));
  LinearLayout row=new LinearLayout(this);page.addView(row);
  addTile(row,"Runtime\nPython + SQLite",()->run("doctor"));
  addTile(row,"Bodega\nNotas locales",()->run("memory.list"));
  addTile(row,"Neuronas\nContratos y verificación",()->run("doctor"));
  LinearLayout row2=new LinearLayout(this);page.addView(row2);
  addTile(row2,"Recursos\nAndroid",()->resources());
  addTile(row2,"Terminal\nHerramientas internas",()->{command.requestFocus();run("help");});
  addTile(row2,"Modelos\nPendiente de inferencia",()->show("No hay modelo ni motor de inferencia instalado."));
  page.addView(label("Terminal interna de diagnóstico",20,ACCENT));
  command=new EditText(this);command.setTextColor(TEXT);command.setHintTextColor(Color.LTGRAY);command.setHint("help · doctor · memory.add texto");command.setSingleLine(true);command.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(2048)});page.addView(command);
  page.addView(button("Ejecutar",()->{
    String c=command.getText().toString();
    if(c.trim().startsWith("memory.delete "))new AlertDialog.Builder(this).setMessage("¿Eliminar la nota indicada de esta instancia de laboratorio?").setNegativeButton("Cancelar",null).setPositiveButton("Eliminar",(d,w)->run(c)).show();else run(c);
  }));
  console=label("Inicializando Python…",14,TEXT);console.setTypeface(Typeface.MONOSPACE);console.setTextIsSelectable(true);page.addView(console);
  run("doctor");
 }
 private void addTile(LinearLayout row,String text,Runnable r){Button b=button(text,r);LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,dp(100),1);p.setMargins(dp(3),dp(5),dp(3),dp(5));row.addView(b,p);}
 private void show(String text){if(!destroyed)console.setText(text);}
 private void resources(){
  ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();getSystemService(ActivityManager.class).getMemoryInfo(m);
  PowerManager p=getSystemService(PowerManager.class);
  show("RAM disponible: "+m.availMem/1048576+" MiB\nCPU lógicas: "+Runtime.getRuntime().availableProcessors()+"\nABI: "+Build.SUPPORTED_ABIS[0]+"\nEspacio disponible: "+new StatFs(getFilesDir().getPath()).getAvailableBytes()/1048576+" MiB\nEstado térmico: "+(Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1));
 }
 private void run(String cmd){
  if(active){show("Operación en curso");return;}active=true;show("Ejecutando…");
  Context ctx=getApplicationContext();
  worker.execute(()->{String result;try{
   if(!Python.isStarted())Python.start(new AndroidPlatform(ctx));
   File root=new File(ctx.getFilesDir(),"standalone");
   String raw=Python.getInstance().getModule("standalone_runtime").callAttr("dispatch",root.getAbsolutePath(),cmd).toString();
   JSONObject json=new JSONObject(raw);result=json.toString(2);
   if("doctor".equals(cmd)){
    if(!"PASS".equals(json.optString("status")))throw new IllegalStateException("Runtime probe failed");
    android.util.Log.i("TriadeRuntime","RUNTIME_PROBE_PASS recovered="+json.optBoolean("recovered_previous")+" marker="+json.getString("persistent_marker"));
   }
  }catch(Exception|LinkageError e){result="Runtime bloqueado: "+e.getClass().getSimpleName()+"\n"+e.getMessage();android.util.Log.e("TriadeRuntime","Runtime failure",e);}
  final String value=result;runOnUiThread(()->{active=false;show(value);});});
 }
 @Override protected void onDestroy(){destroyed=true;super.onDestroy();}
}
EOF
cat > test_runtime.py <<'EOF'
import json
import tempfile
import unittest
from standalone_runtime import dispatch, probe

class RuntimeTests(unittest.TestCase):
    def test_core_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            a=probe(d); b=probe(d)
            self.assertFalse(a["recovered_previous"])
            self.assertTrue(b["recovered_previous"])
            self.assertEqual(a["persistent_marker"],b["persistent_marker"])
            self.assertEqual(a["core"]["tamper_detection"],"PASS")
            self.assertFalse(a["llm_loaded"])
    def test_private_notes(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as e:
            ident=json.loads(dispatch(d,"memory.add Ω nota"))["saved"]
            self.assertEqual(json.loads(dispatch(d,"memory.read "+ident))["body"],"Ω nota")
            self.assertIn("error",json.loads(dispatch(e,"memory.read "+ident)))
            self.assertEqual(json.loads(dispatch(d,"memory.delete "+ident))["deleted"],1)
    def test_no_arbitrary_execution(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("error",json.loads(dispatch(d,"import os")))
            self.assertIn("error",json.loads(dispatch(d,"sh -c id")))
            self.assertEqual(json.loads(dispatch(d,"sha256 abc"))["sha256"],"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
if __name__=="__main__":unittest.main()
EOF
echo "Standalone project generated (runtime foundation only)."

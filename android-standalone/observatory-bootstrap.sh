#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash inference-bootstrap.sh

python3 - <<'PY'
from pathlib import Path
p=Path("build.gradle")
s=p.read_text()
assert s.count(" id 'com.android.application' version '8.7.3' apply false")==1
s=s.replace(" id 'com.android.application' version '8.7.3' apply false"," id 'com.android.application' version '8.7.3' apply false\n id 'org.jetbrains.kotlin.android' version '2.1.21' apply false\n id 'org.jetbrains.kotlin.plugin.compose' version '2.1.21' apply false")
p.write_text(s)
p=Path("app/build.gradle")
s=p.read_text()
assert s.count(" id 'com.chaquo.python'")==1
s=s.replace(" id 'com.chaquo.python'"," id 'com.chaquo.python'\n id 'org.jetbrains.kotlin.android'\n id 'org.jetbrains.kotlin.plugin.compose'")
s=s.replace("applicationId 'co.wataboo.triade.standalone.inference'","applicationId 'co.wataboo.triade.os.observatory'")
s=s.replace("versionName '0.3-performance-lab'","versionName '0.4-observatory-lab'")
s=s.replace(" compileSdk 35"," compileSdk 35\n buildFeatures { compose true }\n kotlinOptions { jvmTarget = '17' }")
s += """
dependencies {
 implementation platform('androidx.compose:compose-bom:2025.05.01')
 implementation 'androidx.compose.material3:material3'
 implementation 'androidx.compose.foundation:foundation'
 implementation 'androidx.activity:activity-compose:1.10.1'
 implementation 'androidx.lifecycle:lifecycle-viewmodel-ktx:2.8.7'
}
"""
p.write_text(s)
p=Path("app/src/main/AndroidManifest.xml")
s=p.read_text().replace("Tríade Inference Lab","Tríade OS Lab")
p.write_text(s)
Path("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java").unlink()
PY
mkdir -p app/src/main/java/co/wataboo/triade/standalone
cat > app/src/main/java/co/wataboo/triade/standalone/MainActivity.kt <<'EOF'
package co.wataboo.triade.standalone

import android.app.ActivityManager
import android.app.Application
import android.content.Context
import android.os.*
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File

private val Ink=Color(0xFF080F1C)
private val Panel=Color(0xFF142236)
private val Aqua=Color(0xFF83E9E4)
private val Muted=Color(0xFFAAC0D7)
private val Violet=Color(0xFFB49AFB)
private val Amber=Color(0xFFFFD18A)
private val Scheme=darkColorScheme(primary=Aqua,onPrimary=Ink,background=Ink,surface=Panel,onSurface=Color(0xFFE5EDF8),secondary=Violet)

class ObservatoryModel(app:Application):AndroidViewModel(app) {
    var busy by mutableStateOf(false); private set
    var operation by mutableStateOf("Inicializando"); private set
    var runtime by mutableStateOf<JSONObject?>(null); private set
    var inference by mutableStateOf<JSONObject?>(null); private set
    var terminal by mutableStateOf(""); private set
    var notes by mutableStateOf("Sin consultar"); private set
    var failure by mutableStateOf(""); private set
    private var started=false
    private val context: Context get() = getApplication()
    fun start(smoke:Boolean) {
        if(started)return
        started=true
        if(smoke) infer("Complete this sentence: The sky is",16) else command("doctor")
    }
    private fun submit(name:String, task:()->JSONObject, done:(JSONObject)->Unit) {
        if(busy)return
        busy=true;operation=name;failure=""
        viewModelScope.launch {
            try { val result=withContext(Dispatchers.IO){task()};done(result) }
            catch(e:Exception){failure=e.javaClass.simpleName+": "+(e.message?:"Error");Log.e("TriadeRuntime",name+" failed",e)}
            catch(e:LinkageError){failure=e.javaClass.simpleName+": "+(e.message?:"Error");Log.e("TriadeRuntime",name+" failed",e)}
            finally {busy=false;operation="Disponible"}
        }
    }
    fun command(cmd:String) {
        if(cmd.length>2048)return
        submit("Runtime · "+cmd.substringBefore(" "),{
            if(!Python.isStarted())Python.start(AndroidPlatform(context))
            val root=File(context.filesDir,"standalone")
            val raw=Python.getInstance().getModule("standalone_runtime").callAttr("dispatch",root.absolutePath,cmd).toString()
            JSONObject(raw)
        },{ result->
            terminal=result.toString(2)
            if(cmd=="doctor"){
                check(result.optString("status")=="PASS")
                runtime=result
                Log.i("TriadeRuntime","RUNTIME_PROBE_PASS recovered="+result.optBoolean("recovered_previous")+" marker="+result.getString("persistent_marker"))
            }
            if(cmd.startsWith("memory."))notes=terminal
        })
    }
    fun infer(prompt:String,max:Int=64) {
        if(busy||prompt.isBlank()||prompt.length>2048)return
        failure=""
        val mem=ActivityManager.MemoryInfo()
        context.getSystemService(ActivityManager::class.java).getMemoryInfo(mem)
        val power=context.getSystemService(PowerManager::class.java)
        if(mem.lowMemory||mem.availMem<1536L*1048576||(Build.VERSION.SDK_INT>=29&&power.currentThermalStatus>=3)){
            failure="Inferencia bloqueada por RAM disponible o estado térmico";return
        }
        inference=null
        submit("Modelo local · inferencia directa",{NativeInference.run(context,prompt,max)},{out->
            inference=out
            Log.i("TriadeRuntime","NATIVE_INFERENCE_PASS tokens="+out.getInt("generated_tokens")+" elapsed_ms="+out.getLong("elapsed_ms")+" load_ms="+out.getInt("model_load_ms")+" setup_ms="+out.getInt("context_setup_ms")+" first_token_ms="+out.getInt("first_token_ms")+" generation_ms="+out.getInt("generation_ms"))
        })
    }
    fun resources():String {
        val mem=ActivityManager.MemoryInfo()
        context.getSystemService(ActivityManager::class.java).getMemoryInfo(mem)
        val power=context.getSystemService(PowerManager::class.java)
        return "RAM disponible: "+mem.availMem/1048576+" MiB\nCPU lógicas: "+Runtime.getRuntime().availableProcessors()+"\nABI: "+Build.SUPPORTED_ABIS.first()+"\nDisco libre: "+StatFs(context.filesDir.path).availableBytes/1048576+" MiB\nEstado térmico Android: "+(if(Build.VERSION.SDK_INT>=29)power.currentThermalStatus else "No disponible")
    }
}

class MainActivity:ComponentActivity() {
    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val vm=ViewModelProvider(this)[ObservatoryModel::class.java]
        setContent { MaterialTheme(colorScheme=Scheme) { Observatory(vm) } }
        vm.start(intent.getBooleanExtra("lab_inference_smoke",false))
    }
}

private val modules=listOf("Observatorio","Central","Hipotálamo","Bodega","Neuronas","Cristal","Recursos","Modelos","Terminal","Permisos","Supervisor","Actualizar")
private val descriptions=mapOf(
    "Central" to "Inferencia local directa; Runner original aún no integrado.",
    "Hipotálamo" to "Contexto y señales. Integración cognitiva pendiente.",
    "Neuronas" to "Contratos originales disponibles; registro dinámico pendiente.",
    "Cristal" to "Prueba de integridad y verificador original; no equivale a Safety en vivo.",
    "Supervisor" to "Diagnóstico manual. Servicio persistente y recuperación automática pendientes.",
    "Actualizar" to "Candidato independiente; no tiene todavía canal de actualización propio.",
    "Permisos" to "Sin permiso de Internet ni puente Termux. Almacenamiento privado."
)

@Composable private fun Observatory(vm:ObservatoryModel){
    var page by rememberSaveable{mutableStateOf("Observatorio")}
    Surface(Modifier.fillMaxSize(),color=Ink){
        BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding().imePadding()){
            val wide=maxWidth>=760.dp
            Column(Modifier.fillMaxSize()){
                Row(Modifier.fillMaxWidth().padding(16.dp),verticalAlignment=Alignment.CenterVertically){
                    Text("Ω",fontSize=36.sp,color=Aqua,fontWeight=FontWeight.Bold)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)){Text("TRÍADE OS",fontSize=23.sp,fontWeight=FontWeight.Bold,color=Aqua);Text("Agencia Digital Wataboo · LAB",color=Muted,fontSize=12.sp)}
                    Text(if(vm.busy)"OCUPADO" else "LOCAL",color=if(vm.busy)Amber else Aqua,fontSize=12.sp)
                }
                if(vm.busy)LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(vm.operation,Modifier.padding(horizontal=16.dp,vertical=4.dp),color=Muted,fontSize=12.sp)
                if(vm.failure.isNotEmpty())Text(vm.failure,Modifier.padding(12.dp),color=Amber)
                HorizontalDivider(color=Panel)
                if(wide){
                    Row(Modifier.weight(1f)){
                        Column(Modifier.width(168.dp).fillMaxHeight().background(Panel).verticalScroll(rememberScrollState()).padding(8.dp),verticalArrangement=Arrangement.spacedBy(4.dp)){
                            modules.forEach{m->Nav(m,page==m){page=m}}
                        }
                        key(page){Pane(vm,page,{page=it},Modifier.weight(1f))}
                    }
                }else{
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(8.dp),horizontalArrangement=Arrangement.spacedBy(6.dp)){modules.forEach{m->Nav(m,page==m){page=m}}}
                    key(page){Pane(vm,page,{page=it},Modifier.weight(1f))}
                }
                Text("Ω · Toda alma cuenta · Experimental",Modifier.padding(10.dp),color=Muted,fontSize=11.sp)
            }
        }
    }
}
@Composable private fun Nav(name:String,selected:Boolean,onClick:()->Unit){
    if(selected)Button(onClick=onClick,contentPadding=PaddingValues(horizontal=12.dp,vertical=8.dp)){Text(name)}
    else TextButton(onClick=onClick,contentPadding=PaddingValues(horizontal=12.dp,vertical=8.dp)){Text(name,color=Muted)}
}
@Composable private fun Block(title:String,body:@Composable ColumnScope.()->Unit){
    Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=Panel)){
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
            Text(title,color=Aqua,fontWeight=FontWeight.SemiBold,fontSize=19.sp)
            body()
        }
    }
}
@Composable private fun Pane(vm:ObservatoryModel,page:String,navigate:(String)->Unit,modifier:Modifier=Modifier){
    var input by rememberSaveable{mutableStateOf("")}
    var resource by rememberSaveable{mutableStateOf("")}
    var confirm by remember{mutableStateOf(false)}
    Column(modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
        Text(page,fontSize=27.sp,fontWeight=FontWeight.Bold)
        when(page){
            "Observatorio"->{
                Block("Arquitectura cognitiva"){
                    Diagram()
                    Text("Mapa de arquitectura, no actividad neuronal en vivo.",color=Muted,fontSize=12.sp)
                    Text("Python y SQLite: "+(vm.runtime?.optString("status")?:"Sin verificar en esta sesión"))
                    Text("Inferencia: "+(if(vm.inference!=null)"Respuesta observada" else "Sin ejecución en esta sesión"))
                    Text("Runner integral: pendiente",color=Amber)
                }
                Block("Espacio de trabajo"){
                    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Button(onClick={navigate("Central")}){Text("Conversar")};OutlinedButton(onClick={navigate("Bodega")}){Text("Bodega")}}
                    OutlinedButton(onClick={vm.command("doctor")},enabled=!vm.busy){Text("Diagnosticar runtime")}
                }
            }
            "Central"->Block("Conversación local · laboratorio"){
                Text(descriptions.getValue(page),color=Amber)
                OutlinedTextField(input,{if(it.length<=2048)input=it},Modifier.fillMaxWidth(),label={Text("Mensaje")},minLines=2)
                Button(onClick={vm.infer(input)},enabled=!vm.busy&&input.isNotBlank()){Text("Enviar al modelo local")}
                vm.inference?.let{Text(it.optString("response"),fontSize=18.sp);Text("Respuesta experimental, no consolidada en Bodega.",color=Muted)}
            }
            "Bodega"->Block("Notas privadas"){
                Text("Notas explícitas de laboratorio. No es la Bodega cognitiva migrada.",color=Muted)
                OutlinedTextField(input,{if(it.length<=2000)input=it},Modifier.fillMaxWidth(),label={Text("Nota nueva")})
                Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Button(onClick={vm.command("memory.add "+input);input=""},enabled=!vm.busy&&input.isNotBlank()){Text("Guardar nota")};OutlinedButton(onClick={vm.command("memory.list")},enabled=!vm.busy){Text("Consultar")}}
                Text(vm.notes)
                Text("Usa memory.read ID en Terminal para leer una nota.",color=Muted,fontSize=12.sp)
            }
            "Modelos"->Block("Qwen 2.5 · 0.5B"){
                Text("GGUF Q4_K_M · CPU · 2 hilos · contexto 1024")
                Text("Pesos incorporados y verificados. GPU/NPU aún no implementadas.",color=Muted)
                Button(onClick={vm.infer("Responde en español: ¿cuánto es 7 más 5?",48)},enabled=!vm.busy){Text("Probar modelo")}
                vm.inference?.let{
                    Text(it.optString("response"),fontSize=18.sp)
                    val fields=listOf("asset_prepare_ms","model_load_ms","context_setup_ms","first_token_ms","generation_ms","decode_tokens_per_second")
                    fields.forEach{f->Text(f+": "+it.optString(f,"—"),color=Muted)}
                }
            }
            "Recursos"->Block("Hardware real"){
                LaunchedEffect(Unit){resource=vm.resources()}
                Text(resource)
                OutlinedButton(onClick={resource=vm.resources()}){Text("Actualizar lecturas")}
            }
            "Terminal"->Block("Herramientas internas"){
                Text("Comandos autorizados; no es una shell arbitraria.")
                OutlinedTextField(input,{if(it.length<=2048)input=it},Modifier.fillMaxWidth(),label={Text("help · doctor · memory.list")})
                Button(onClick={if(input.trim().startsWith("memory.delete "))confirm=true else vm.command(input)},enabled=!vm.busy&&input.isNotBlank()){Text("Ejecutar comando")}
                Text(vm.terminal)
                if(confirm)AlertDialog(onDismissRequest={confirm=false},title={Text("Eliminar nota local")},text={Text("¿Confirmas eliminar esta nota?")},confirmButton={TextButton(onClick={confirm=false;vm.command(input)}){Text("Eliminar")}},dismissButton={TextButton(onClick={confirm=false}){Text("Cancelar")}})
            }
            "Neuronas","Cristal"->Block("Verificación del núcleo"){
                Text(descriptions.getValue(page),color=Amber)
                Button(onClick={vm.command("doctor")},enabled=!vm.busy){Text("Verificar contratos")}
                Text(vm.runtime?.optJSONObject("core")?.toString(2)?:"Sin evidencia de esta sesión")
            }
            else->Block("Estado de integración"){Text(descriptions[page]?:"Pendiente",color=Amber)}
        }
    }
}
@Composable private fun Diagram(){
    Canvas(Modifier.fillMaxWidth().height(220.dp).semantics{contentDescription="Mapa estático de Central, Hipotálamo, Bodega y Cristal"}){
        val c=Offset(size.width/2,size.height/2)
        val r=minOf(size.width,size.height)*0.36f
        val nodes=listOf(Offset(c.x,c.y-r),Offset(c.x-r,c.y+r*0.50f),Offset(c.x+r,c.y+r*0.50f),Offset(c.x,c.y+r))
        for(i in 1..3)drawCircle(Color(0xFF304158),radius=r*i/3,center=c,style=Stroke(1.dp.toPx()))
        nodes.forEachIndexed{index,p->drawLine(Color(0xFF507483),c,p,2.dp.toPx(),StrokeCap.Round);drawCircle(if(index==3)Violet else Aqua,10.dp.toPx(),p);drawCircle(Panel,5.dp.toPx(),p)}
        drawCircle(Aqua,24.dp.toPx(),c,style=Stroke(2.dp.toPx()));drawCircle(Color(0xFF214956),18.dp.toPx(),c)
    }
    Text("Central  ·  Hipotálamo  ·  Bodega  ·  Cristal",color=Muted,fontSize=13.sp)
}
EOF
echo "Observatory Compose candidate generated."

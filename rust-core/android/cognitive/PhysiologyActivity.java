package co.wataboo.triade.cognitivelab;
import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.widget.*;
import android.view.View;
import android.view.ViewGroup;

/** Native lab dashboard. All counters originate in the running Rust instance. */
public final class PhysiologyActivity extends Activity{
    private final Handler main=new Handler(Looper.getMainLooper());
    private LinearLayout body;
    private final LinearLayout[] pages=new LinearLayout[5];
    private final Button[] tabs=new Button[5];
    private ScrollView scroll;
    private int selected;
    private Button diagnostic,showPresence,hidePresence,minimize;
    private TextView presenceStatus,modelStatus,hardwareStatus,permissionStatus,hardwareAdvice;
    private Button reviewHardware,reviewTools,launchTool,probeGpu,probeOpencl;
    private TextView gpuStatus,motorLearningStatus,motorLabStatus;
    private Button motorCpu,motorVulkan,motorNext,motorSave,motorCancel,motorResume,motorReconcile;
    private DiagnosticBatchRecorder motorBatch;
    private boolean motorCommit;
    private long motorGeneration;
    private GpuProbeClient gpuClient;
    private boolean gpuAdmission;
    private TextView toolsStatus;
    private Spinner toolChoice;
    private boolean toolBusy;
    private long toolGeneration;
    private long nextCapabilityRead;
    private LinearLayout authPanel,organism;
    private TextView identityStatus;
    private Button unlockButton,lockButton;
    private boolean credentialPending;
    private Button downloadModel,importModel,cancelModel;
    private TextView runnerResult,onboardingResult;
    private EditText subject,object,sourceRef;
    private Button onboard,curriculum,withdrawCurriculum;
    private Spinner curriculumChoice;
    private TextView status,central,hypo,resources,missions,answer;
    private EditText query;
    private CheckBox allowBlood;
    private TextView route;
    private Button start,stop,learn,cancel,send;
    private static final int BG=0xff101720, PANEL=0xff1d2937, FG=0xffe7eef5, MUTED=0xffa4b7c8, GREEN=0xff73e2b3;
    private int dp(int v){return Math.round(v*getResources().getDisplayMetrics().density);}
    private TextView text(String value,int size,int color){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setPadding(0,dp(4),0,dp(4));return t;
    }
    private TextView section(String tag,String title){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(16),dp(12),dp(16),dp(12));
        GradientDrawable bg=new GradientDrawable();bg.setColor(PANEL);bg.setCornerRadius(dp(12));card.setBackground(bg);
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=dp(10);body.addView(card,p);
        TextView h=text(title,15,GREEN);h.setTypeface(null,Typeface.BOLD);card.addView(h);
        TextView v=text("Sin lectura actual",14,FG);v.setTag(tag);card.addView(v);return v;
    }
    private Button button(String tag,String title,View.OnClickListener listener){
        Button b=new Button(this);b.setTag(tag);b.setText(title);b.setAllCaps(false);b.setOnClickListener(listener);body.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);getWindow().setNavigationBarColor(BG);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(BG);
        root.setPadding(dp(12),dp(12),dp(12),dp(8));
        body=root;
        authPanel=new LinearLayout(this);authPanel.setOrientation(LinearLayout.VERTICAL);
        root.addView(authPanel,new LinearLayout.LayoutParams(-1,-2));
        body=authPanel;
        identityStatus=section("identityStatus","IDENTIDAD LOCAL · TRÍADE");
        unlockButton=button("unlock","Desbloquear con credencial del dispositivo",v->requestCredential());
        lockButton=button("lock","Bloquear acceso",v->{LocalIdentity.lock();pauseMotorBatch();toolGeneration++;if(gpuClient!=null)gpuClient.cancel();query.setText("");ModelProvisioner.cancel();render();});
        organism=new LinearLayout(this);organism.setOrientation(LinearLayout.VERTICAL);
        root.addView(organism,new LinearLayout.LayoutParams(-1,0,1));body=organism;
        TextView header=text("TRÍADE  /  OS",25,FG);header.setTypeface(null,Typeface.BOLD);body.addView(header);
        body.addView(text("Agencia Digital Wataboo · laboratorio local",12,MUTED));
        status=section("status","●  SUPERVISOR");
        HorizontalScrollView nav=new HorizontalScrollView(this);nav.setHorizontalScrollBarEnabled(false);
        LinearLayout strip=new LinearLayout(this);strip.setOrientation(LinearLayout.HORIZONTAL);nav.addView(strip);organism.addView(nav);
        String[] labels={"Inicio","Central","Hipotálamo","Misiones","Recursos"};
        for(int k=0;k<labels.length;k++){
            final int index=k;Button tab=new Button(this);tab.setAllCaps(false);tab.setText(labels[k]);tab.setTag("nav:"+k);
            tab.setContentDescription("Abrir "+labels[k]);tab.setOnClickListener(v->showPage(index));strip.addView(tab);tabs[k]=tab;
        }
        scroll=new ScrollView(this);scroll.setFillViewport(true);organism.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout stack=new LinearLayout(this);stack.setOrientation(LinearLayout.VERTICAL);scroll.addView(stack);
        for(int k=0;k<pages.length;k++){pages[k]=new LinearLayout(this);pages[k].setOrientation(LinearLayout.VERTICAL);pages[k].setTag("page:"+k);stack.addView(pages[k]);}
        body=pages[0];
        body.addView(text("Organismo local · control de sesión",19,GREEN));
        start=button("start","Activar organismo",v->startPulse());
        stop=button("stop","Detener organismo",v->stopPulse());
        presenceStatus=section("presenceStatus","PRESENCIA FLOTANTE");
        showPresence=button("showPresence","Activar indicador flotante",v->{
            if(!android.provider.Settings.canDrawOverlays(this)){
                try{startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    android.net.Uri.parse("package:"+getPackageName())));}
                catch(RuntimeException error){presenceStatus.setText("Permiso no disponible");}
                return;
            }
            action(PhysiologyService.SHOW_PRESENCE);
        });
        hidePresence=button("hidePresence","Ocultar indicador",v->action(PhysiologyService.HIDE_PRESENCE));
        minimize=button("minimize","Minimizar · mantener organismo",v->moveTaskToBack(true));
        body.addView(text("El indicador requiere permiso de superposición. Tras concederlo, vuelve y actívalo. Mantén pulsado Ω para ocultarlo.",13,MUTED));
        body=pages[3];
        missions=section("missions","CREADORA · FORMATIVA · RUNNER");
        learn=button("learn","Autorizar 2 pasos educativos",v->action(PhysiologyService.EDUCATE));
        cancel=button("cancel","Cancelar autorización educativa",v->action(PhysiologyService.CANCEL_EDUCATION));
        diagnostic=button("diagnostic","Ejecutar diagnóstico de Runner",v->action(PhysiologyService.DIAGNOSTIC));
        runnerResult=section("runnerResult","ÚLTIMO DIAGNÓSTICO");
        body.addView(text("Enseñar una hipótesis a Creadora",16,GREEN));
        body.addView(text("Usa identificadores sencillos, sin tildes ni espacios. Indica una referencia de origen (por ejemplo libro1). No se considerará un hecho verificado.",13,MUTED));
        subject=knowledgeField("teachSubject","Concepto (ej. triangulo)");
        object=knowledgeField("teachObject","Categoría (ej. poligono)");
        sourceRef=knowledgeField("teachSource","Referencia de origen (ej. libro1)");
        onboard=button("onboard","Registrar hipótesis · es un tipo de",v->{
            if(!usable()||PhysiologyService.onboardingPending())return;
            String a=subject.getText().toString().trim(),b=object.getText().toString().trim(),src=sourceRef.getText().toString().trim();
            if(!a.matches("[a-z0-9]{1,48}")||!b.matches("[a-z0-9]{1,48}")||a.equals(b)||!src.matches("[a-zA-Z0-9_.:-]{1,64}")){
                onboardingResult.setText("Identificadores o referencia inválidos");return;
            }
            startService(new Intent(this,PhysiologyService.class).setAction(PhysiologyService.ONBOARD).putExtra("proposal",a+"\t"+b+"\tuser-source:"+src));
        });
        curriculumChoice=new Spinner(this);
        curriculumChoice.setTag("curriculumChoice");
        curriculumChoice.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"Geometría v1","Conjuntos numéricos v1"}));
        body.addView(curriculumChoice);
        curriculum=button("curriculum","Evaluar currículo seleccionado",v->new android.app.AlertDialog.Builder(this)
            .setTitle("Formativa · currículo revisado")
            .setMessage("Currículo fijo de OpenStax y MathWorld. Se evalúan relaciones directas, transferencia y control. No se verifican nuevas fuentes en línea.")
            .setNegativeButton("Cancelar",null).setPositiveButton("Evaluar",(d,k)->catalogAction(PhysiologyService.CURRICULUM)).show());
        withdrawCurriculum=button("withdrawCurriculum","Retirar primera relación del currículo",v->new android.app.AlertDialog.Builder(this)
            .setTitle("Retirar evidencia")
            .setMessage("Se retirará la primera relación revisada del currículo seleccionado. No se borra el historial de evaluación.")
            .setNegativeButton("Cancelar",null).setPositiveButton("Retirar",(d,k)->catalogAction(PhysiologyService.WITHDRAW_CURRICULUM)).show());
        onboardingResult=section("onboardingResult","ENTREGA A FORMATIVA");
        body=pages[1];central=section("central","CENTRAL · RED NEURONAL");
        body.addView(text("Conversación cognitiva local",16,GREEN));
        query=new EditText(this);query.setTag("query");query.setTextColor(FG);query.setHintTextColor(MUTED);
        query.setHint("¿Perro es un tipo de animal?");query.setMaxLines(3);query.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(2048)});body.addView(query);
        allowBlood=new CheckBox(this);allowBlood.setTextColor(FG);allowBlood.setText("Permitir interpretación con Blood si es necesaria");allowBlood.setTag("allowBlood");body.addView(allowBlood);
        send=button("send","Consultar Central",v->{
            String input=query.getText().toString();
            if(input.trim().isEmpty()){query.setError("Escribe una consulta");return;}
            if(!usable()||PhysiologyService.queryPending())return;
            startService(new Intent(this,PhysiologyService.class).setAction(PhysiologyService.QUERY).putExtra("input",input).putExtra("allowBlood",allowBlood.isChecked()));
            allowBlood.setChecked(false);
        });
        answer=section("answer","RESULTADO");route=section("queryRoute","RUTA COGNITIVA");
        body=pages[2];hypo=section("hypo","HIPOTÁLAMO · CRISTAL / ONTOLOGÍA / QUALIA");
        body=pages[4];resources=section("resources","METABOLISMO · BLOOD");
        modelStatus=section("modelStatus","MODELO QWEN · ADQUISICIÓN");
        downloadModel=button("downloadModel","Descargar modelo verificado",v->new android.app.AlertDialog.Builder(this)
            .setTitle("Descargar Qwen 2.5 0.5B")
            .setMessage("Se descargará un archivo de varios cientos de MiB desde Hugging Face. La APK no contiene el modelo. Se verificará SHA-256 antes de instalar.")
            .setNegativeButton("Cancelar",null).setPositiveButton("Descargar",(d,k)->{
                if(usable())ModelProvisioner.download(this);
            }).show());
        importModel=button("importModel","Importar GGUF local",v->{
            Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            startActivityForResult(pick,106);
        });
        cancelModel=button("cancelModel","Cancelar adquisición",v->ModelProvisioner.cancel());
        hardwareStatus=section("hardwareStatus","INVENTARIO DEL DISPOSITIVO");
        permissionStatus=section("permissionStatus","PERMISOS Y POLÍTICAS ANDROID");
        gpuStatus=section("gpuStatus","GPU · DIAGNÓSTICOS AISLADOS");
        gpuStatus.setText("Sin prueba · inferencia GPU no verificada");
        gpuClient=new GpuProbeClient(this);
        probeGpu=button("probeGpu","Comprobar cómputo Vulkan",v->beginGpuProbe(false));
        probeOpencl=button("probeOpencl","Comprobar cómputo OpenCL",v->beginGpuProbe(true));
        motorLearningStatus=section("motorLearningStatus","FORMATIVA · APRENDIZAJE MULTIMOTOR");
        motorLabStatus=section("motorLabStatus","LABORATORIO · INFERENCIA AISLADA");
        motorLabStatus.setText("Sin lote · no certificado físicamente");
        motorCpu=button("motorCpu","Nuevo lote CPU",v->newMotorBatch(false));
        motorVulkan=button("motorVulkan","Nuevo lote Vulkan safe-12",v->newMotorBatch(true));
        motorResume=button("motorResume","Recuperar borrador local",v->resumeMotorBatch());
        motorReconcile=button("motorReconcile","Verificar registro incierto",v->reconcileMotorBatch());
        motorNext=button("motorNext","Autorizar siguiente ensayo",v->nextMotorTrial());
        motorSave=button("motorSave","Guardar observaciones en Cristal",v->saveMotorBatch());
        motorCancel=button("motorCancel","Descartar lote no guardado",v->{cancelMotorBatch();render();});
        body.addView(text("12 ensayos por lote: 4 tareas × 3 repeticiones. Cada ensayo requiere autorización. Puedes guardar un lote parcial, que no certifica el motor. Los ensayos confirmados se conservan como borrador privado. Recupera el borrador tras autenticarte. Un ensayo interrumpido no se repite automáticamente. Vulkan solo en ARM64 compatible. No se activa GPU para conversar.",13,MUTED));
        hardwareAdvice=section("hardwareAdvice","QUALIA · REVISIÓN DE RECURSOS");
        reviewHardware=button("reviewHardware","Evaluar capacidades con Qualia",v->action(PhysiologyService.HARDWARE_REVIEW));
        toolsStatus=section("toolsStatus","QUALIA · HERRAMIENTAS DEL SISTEMA");
        toolsStatus.setText("Sin inventario solicitado");
        toolChoice=new Spinner(this);toolChoice.setTag("toolChoice");
        toolChoice.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,SystemTools.LABELS));body.addView(toolChoice);
        reviewTools=button("reviewTools","Identificar herramientas disponibles",v->reviewSoftware(false));
        launchTool=button("launchTool","Abrir herramienta seleccionada",v->reviewSoftware(true));
        body.addView(text("La apertura no autoriza a Tríade a leer datos, modificar ajustes ni enviar información. Documentos abre un selector; el resultado se descarta en este prototipo.",13,MUTED));
        body.addView(text("Detectar un periférico no autoriza leerlo. Cámara, micrófono, Bluetooth, archivos y sensores requieren una misión específica y el consentimiento correspondiente.",13,MUTED));
        button("batterySettings","Administrar batería en Android",v->openSettings(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS,false));
        button("appSettings","Permisos de la aplicación",v->openSettings(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,true));
        button("notificationSettings","Notificaciones",v->{
            if(!LocalIdentity.unlocked(this))return;
            try{startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,getPackageName()));}
            catch(RuntimeException e){openSettings(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,true);}
        });
        body.addView(text("La exención de batería no garantiza supervivencia del proceso. Vulkan declarado no demuestra ejecución de inferencia GPU.",13,MUTED));
        setContentView(root);
        showPage(state==null?0:Math.max(0,Math.min(pages.length-1,state.getInt("page",0))));render();
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request==107&&credentialPending){
            credentialPending=false;
            if(result==RESULT_OK)LocalIdentity.acceptDeviceCredential(this);
            render();
        }
        if(request==108){toolsStatus.setText("Selector cerrado · sin datos importados");return;}
        if(request==106&&result==RESULT_OK&&data!=null&&usable())ModelProvisioner.importUri(this,data.getData());
    }
    private EditText knowledgeField(String tag,String hint){
        EditText field=new EditText(this);field.setTag(tag);field.setSingleLine(true);field.setHint(hint);
        field.setTextColor(FG);field.setHintTextColor(MUTED);field.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(64)});
        body.addView(field);return field;
    }
    private void catalogAction(String action){
        if(usable()&&!PhysiologyService.onboardingPending())
            startService(new Intent(this,PhysiologyService.class).setAction(action).putExtra("catalog",curriculumChoice.getSelectedItemPosition()==0?"geometry-v1":"numbers-v1"));
    }
    private boolean motorReady(){
        PhysiologyService.Snapshot s=PhysiologyService.snapshot();
        return usable()&&s!=null&&"running".equals(PhysiologyService.state())&&s.blood==0&&s.values[17]==0
            &&!gpuAdmission&&!GpuProbeClient.busy()&&!DiagnosticReceiptClient.busy()&&!ModelProvisioner.busy()
            &&!PhysiologyService.queryPending()&&!PhysiologyService.diagnosticPending()&&!PhysiologyService.onboardingPending();
    }
    private boolean vulkanInstalled(){
        return android.os.Build.VERSION.SDK_INT>=29&&java.util.Arrays.asList(android.os.Build.SUPPORTED_ABIS).contains("arm64-v8a")
            &&new java.io.File(getApplicationInfo().nativeLibraryDir,"libtriade_isolated_vulkan.so").isFile();
    }
    private void newMotorBatch(boolean gpu){
        if(!motorReady()||motorBatch!=null||motorCommit||DiagnosticDraft.exists(this)||(gpu&&!vulkanInstalled()))return;
        try{
            motorBatch=new DiagnosticBatchRecorder(this,gpu);
            motorLabStatus.setText((gpu?"Vulkan safe-12":"CPU")+" · 0/12 · listo");
        }catch(Exception failure){motorLabStatus.setText("No se pudo abrir el lote");}
        render();
    }
    private void resumeMotorBatch(){
        if(!usable()||motorBatch!=null||motorCommit||!DiagnosticDraft.exists(this))return;
        try{
            motorBatch=DiagnosticBatchRecorder.restore(this);
            motorLabStatus.setText((motorBatch.vulkan()?"Vulkan":"CPU")+" · "+motorBatch.count()+"/12 · "+
                (motorBatch.frozen()?"Registro incierto: no repetir ni ampliar":motorBatch.interrupted()?"Ensayo interrumpido: guardar prefijo o descartar":"Borrador recuperado"));
        }catch(Exception failure){motorLabStatus.setText("Borrador no verificable · descartar explícitamente");}
        render();
    }
    private void nextMotorTrial(){
        if(!motorReady()||motorBatch==null||!motorBatch.canContinue()||motorCommit)return;
        final DiagnosticBatchRecorder batch=motorBatch;
        final long generation=motorGeneration;
        new android.app.AlertDialog.Builder(this).setTitle("Autorizar ensayo "+(batch.count()+1)+"/12")
            .setMessage("Inferencia aislada del modelo verificado. Puede usar CPU/GPU, batería y RAM. No cambia el motor de conversación. Conserva la tablet ventilada.")
            .setNegativeButton("Cancelar",null).setPositiveButton("Ejecutar",(dialog,which)->{
                if(generation!=motorGeneration||motorBatch!=batch||!motorReady())return;
                motorLabStatus.setText("Ejecutando ensayo "+(batch.count()+1)+"/12");
                boolean started=batch.next(true,(transport,receipt)->{
                    if(motorBatch!=batch||generation!=motorGeneration||isDestroyed())return;
                    String observed=receipt==null?transport:receipt.getString("status",transport);
                    long[] metrics=receipt==null?null:receipt.getLongArray("metrics");
                    motorLabStatus.setText((batch.vulkan()?"Vulkan":"CPU")+" · "+batch.count()+"/12 · "+observed
                        +(metrics!=null&&"COMPLETED".equals(observed)?" · "+metrics[3]+" ms · RSS "+metrics[4]+" KiB":"")
                        +" · observación no certificada"+describeMotorTelemetry(receipt));
                    render();
                });
                if(!started)motorLabStatus.setText("Ensayo no iniciado · recursos, motor o sesión insuficientes");
                render();
            }).show();
    }
    private String describeMotorTelemetry(Bundle receipt){
        long[] a=receipt==null?null:receipt.getLongArray("device_telemetry_v1");
        if(!MotorTelemetry.valid(a))return "\nTelemetría del dispositivo: no disponible";
        return "\nEstado térmico inicial/máx/final: "+a[4]+"/"+a[5]+"/"+a[6]+" · RAM libre mínima "+a[3]+" MiB"+
            "\nTemperatura batería máx: "+(a[8]<0?"no disponible":(a[8]/10.0)+" °C")+
            "\nEnergía restante consumida por dispositivo: "+(a[14]<0?"no disponible":a[14]+" nWh")+
            " · no atribuible al motor";
    }
    private void reconcileMotorBatch(){
        if(!usable()||motorBatch==null||!motorBatch.canReconcile()||motorCommit)return;
        final DiagnosticBatchRecorder batch=motorBatch;
        final long generation=motorGeneration;
        motorCommit=true;
        if(!batch.reconcile(code->{
            motorCommit=false;
            if(motorBatch!=batch||generation!=motorGeneration||isDestroyed())return;
            if(code==1){motorBatch=null;motorLabStatus.setText("Resumen ya guardado · borrador cerrado");}
            else if(code==0)motorLabStatus.setText("Registro ausente · puedes guardar el prefijo sin repetir ensayos");
            else if(code==2)motorLabStatus.setText("Conflicto de referencia · no sobrescribir");
            else motorLabStatus.setText("Reconciliación no confirmada · lote congelado");
            render();
        })){motorCommit=false;}
        render();
    }
    private void saveMotorBatch(){
        if(motorBatch==null||!motorBatch.canCommit()||!usable()||motorCommit)return;
        final DiagnosticBatchRecorder batch=motorBatch;
        final long generation=motorGeneration;
        motorCommit=true;
        if(!batch.commit(code->{
            motorCommit=false;
            if(motorBatch!=batch||generation!=motorGeneration||isDestroyed())return;
            if(code==0){motorBatch=null;motorLabStatus.setText("Observación guardada · "+batch.count()+"/12 · laboratorio");}
            else motorLabStatus.setText("Registro no confirmado · código "+code+" · no se certifica");
            render();
        })){motorCommit=false;motorLabStatus.setText("Registro no iniciado");}
        render();
    }
    private void pauseMotorBatch(){
        motorGeneration++;
        DiagnosticBatchRecorder batch=motorBatch;motorBatch=null;
        if(batch!=null)batch.pause();
        if(motorLabStatus!=null&&DiagnosticDraft.exists(this))motorLabStatus.setText("Borrador local · recupera tras autenticarte");
    }
    private void cancelMotorBatch(){
        if(!LocalIdentity.unlocked(this)||motorCommit||DiagnosticBatchRecorder.journalBusy())return;
        motorGeneration++;
        DiagnosticBatchRecorder batch=motorBatch;motorBatch=null;
        if(batch!=null)batch.discard();else DiagnosticDraft.delete(this);
        if(motorLabStatus!=null)motorLabStatus.setText(motorCommit?"Registro ya iniciado · resultado no confirmado en pantalla":"Sin lote · observaciones no guardadas descartadas");
    }
    private void beginGpuProbe(boolean opencl){
        if(!usable()||gpuAdmission||GpuProbeClient.busy()||DiagnosticReceiptClient.busy()||PhysiologyService.queryPending()
            ||PhysiologyService.onboardingPending()||PhysiologyService.diagnosticPending()||ModelProvisioner.busy())return;
        PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        if(snap==null||snap.blood!=0||snap.values[17]!=0){gpuStatus.setText("Bloqueado · Blood o formación activos");return;}
        final long session=LocalIdentity.session(this),generation=toolGeneration;
        gpuAdmission=true;gpuStatus.setText("Central · evaluando recursos");
        new Thread(()->{
            int decision=-1;
            try{
                BloodResources.Sample sample=new BloodResources.Sample(getApplicationContext());
                if(GpuProbeService.resourceGate(sample)&&LocalIdentity.session(this)==session){
                    CognitiveBridge b=new CognitiveBridge(getApplicationContext());
                    decision=b.call(24,true,"",sample.memory+":"+sample.thermal+":"+sample.battery+":"+sample.plugged+":"+(sample.low?1:0));
                }
            }catch(Exception ignored){}
            final int admitted=decision;
            main.post(()->{
                gpuAdmission=false;
                PhysiologyService.Snapshot current=PhysiologyService.snapshot();
                if(admitted!=1||generation!=toolGeneration||!usable()||!hasWindowFocus()||LocalIdentity.session(this)!=session
                    ||current==null||current.blood!=0||current.values[17]!=0||PhysiologyService.queryPending()
                    ||PhysiologyService.onboardingPending()||PhysiologyService.diagnosticPending()||ModelProvisioner.busy()){
                    gpuStatus.setText((opencl?"OPENCL_":"VULKAN_COMPUTE_")+"NOT_RUN · recursos o autorización no verificados");return;
                }
                gpuStatus.setText("Ejecutando "+(opencl?"OpenCL":"Vulkan")+" en proceso separado");
                gpuClient.start(opencl,receipt->{
                    if(LocalIdentity.session(this)==session&&generation==toolGeneration&&!isDestroyed())gpuStatus.setText(receipt);
                });
            });
        },"gpu-admission").start();
    }
    private void reviewSoftware(boolean launch){
        if(!usable()||toolBusy)return;
        final long session=LocalIdentity.session(this);
        final long generation=++toolGeneration;
        final int index=toolChoice.getSelectedItemPosition();
        toolBusy=true;toolsStatus.setText("Consultando Central y Qualia");
        new Thread(()->{
            int result=-1;
            try{
                int mask=SystemTools.observe(getApplicationContext());
                if(LocalIdentity.session(this)==session){
                    CognitiveBridge b=new CognitiveBridge(getApplicationContext());
                    result=b.call(launch?23:22,true,"",launch?mask+":"+index+":1":Integer.toString(mask));
                }
            }catch(Exception ignored){}
            final int outcome=result;
            main.post(()->{
                toolBusy=false;
                if(generation!=toolGeneration||!LocalIdentity.unlocked(this)||LocalIdentity.session(this)!=session||isFinishing()||isDestroyed()||!hasWindowFocus()||!usable()){
                    toolsStatus.setText("Revisión descartada · sesión o interfaz no disponible");return;
                }
                if(!launch){toolsStatus.setText(outcome>=0&&outcome<=255?SystemTools.describe(outcome):"Inventario no verificado");return;}
                if(outcome!=1){toolsStatus.setText("Apertura no autorizada o acción no verificada");return;}
                try{
                    if(index==1)startActivityForResult(SystemTools.intent(index),108);
                    else startActivity(SystemTools.intent(index));
                    toolsStatus.setText("Apertura solicitada · "+SystemTools.LABELS[index]);
                }catch(RuntimeException error){toolsStatus.setText("Android no pudo abrir la herramienta");}
            });
        },"triade-software-catalog").start();
    }
    private void openSettings(String action,boolean packageUri){
        if(!LocalIdentity.unlocked(this))return;
        try{
            Intent target=new Intent(action);
            if(packageUri)target.setData(android.net.Uri.parse("package:"+getPackageName()));
            startActivity(target);
        }catch(RuntimeException error){android.widget.Toast.makeText(this,"Ajuste no disponible",android.widget.Toast.LENGTH_SHORT).show();}
    }
    private void requestCredential(){
        if(credentialPending)return;
        android.app.KeyguardManager k=getSystemService(android.app.KeyguardManager.class);
        if(k==null||!k.isDeviceSecure()){
            try{startActivity(new Intent(android.provider.Settings.ACTION_SECURITY_SETTINGS));}catch(RuntimeException ignored){}
            return;
        }
        Intent challenge=k.createConfirmDeviceCredentialIntent("Tríade · acceso local","Confirma la credencial de este dispositivo");
        if(challenge==null)return;
        credentialPending=true;
        try{startActivityForResult(challenge,107);}catch(RuntimeException e){credentialPending=false;}
    }
    private void showPage(int page){
        selected=page;nextCapabilityRead=0;
        for(int k=0;k<pages.length;k++){
            pages[k].setVisibility(k==page?View.VISIBLE:View.GONE);
            tabs[k].setSelected(k==page);
            tabs[k].setTextColor(k==page?0xff126b50:0xff263442);
        }
        scroll.scrollTo(0,0);
    }
    @Override protected void onSaveInstanceState(Bundle out){super.onSaveInstanceState(out);out.putInt("page",selected);}
    @Override public void onBackPressed(){if(selected!=0)showPage(0);else super.onBackPressed();}
    private boolean usable(){
        String s=PhysiologyService.state();PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        return LocalIdentity.unlocked(this)&&snap!=null&&SystemClock.elapsedRealtime()-snap.at<=6000&&("running".equals(s)||"resource_limited".equals(s)||"education_blocked".equals(s));
    }
    private void action(String action){if(usable())startService(new Intent(this,PhysiologyService.class).setAction(action));}
    private String number(long n,String suffix){return n<0?"Desconocido":n+suffix;}
    private static void textIfChanged(TextView view,String value){
        if(!android.text.TextUtils.equals(view.getText(),value))view.setText(value);
    }
    private void render(){
        boolean authenticated=LocalIdentity.unlocked(this);
        if(authenticated&&selected==4&&SystemClock.elapsedRealtime()>=nextCapabilityRead){
            nextCapabilityRead=SystemClock.elapsedRealtime()+5000;
            try{DeviceCapabilities cap=new DeviceCapabilities(this);textIfChanged(hardwareStatus,cap.hardware());textIfChanged(permissionStatus,cap.permissions());}
            catch(RuntimeException e){textIfChanged(hardwareStatus,"Inventario no verificado");textIfChanged(permissionStatus,"Permisos no verificados");}
        }
        organism.setVisibility(authenticated?View.VISIBLE:View.GONE);
        unlockButton.setVisibility(authenticated?View.GONE:View.VISIBLE);
        lockButton.setVisibility(authenticated?View.VISIBLE:View.GONE);
        textIfChanged(identityStatus,authenticated?"Sesión local activa · "+LocalIdentity.installation(this):
            LocalIdentity.configured(this)?"Acceso bloqueado · el organismo puede seguir activo":"Configura el bloqueo de pantalla de Android para acceder");
        String state=PhysiologyService.state();
        PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        boolean ready=usable()&&snap!=null;
        if(motorBatch!=null&&!motorBatch.valid())pauseMotorBatch();
        motorCpu.setEnabled(motorReady()&&motorBatch==null&&!motorCommit&&!DiagnosticBatchRecorder.journalBusy()&&!DiagnosticDraft.exists(this));
        motorVulkan.setEnabled(motorCpu.isEnabled()&&vulkanInstalled());
        motorNext.setEnabled(motorReady()&&motorBatch!=null&&motorBatch.canContinue()&&!motorCommit);
        motorSave.setEnabled(ready&&motorBatch!=null&&motorBatch.canCommit()&&!motorCommit);
        motorResume.setEnabled(ready&&motorBatch==null&&!motorCommit&&!DiagnosticBatchRecorder.journalBusy()&&DiagnosticDraft.exists(this));
        motorReconcile.setEnabled(ready&&motorBatch!=null&&motorBatch.canReconcile()&&!motorCommit);
        motorCancel.setEnabled(ready&&!motorCommit&&!DiagnosticBatchRecorder.journalBusy()&&(motorBatch!=null||DiagnosticDraft.exists(this)));
        textIfChanged(status,state+" · "+(ready?"Pulso "+snap.cycle:"Sin lectura actual")+(PhysiologyService.failure().isEmpty()?"":"\n"+PhysiologyService.failure()));
        status.setTextColor(ready&&"running".equals(state)?GREEN:MUTED);
        textIfChanged(modelStatus,ModelProvisioner.status());
        downloadModel.setEnabled(ready&&!ModelProvisioner.busy());
        importModel.setEnabled(ready&&!ModelProvisioner.busy());
        cancelModel.setEnabled(ModelProvisioner.busy());
        boolean overlayAllowed=android.provider.Settings.canDrawOverlays(this);
        textIfChanged(presenceStatus,PhysiologyService.presenceVisible()?"Visible · Ω":overlayAllowed?"Permiso concedido · oculto":"Permiso no concedido");
        showPresence.setEnabled(ready&&!PhysiologyService.presenceVisible());
        hidePresence.setEnabled(PhysiologyService.presenceVisible());
        minimize.setEnabled(ready);
        start.setEnabled(authenticated&&("stopped".equals(state)||"failed".equals(state)));stop.setEnabled(authenticated&&!"stopped".equals(state));
        learn.setEnabled(ready&&"running".equals(state)&&!PhysiologyService.queryPending());cancel.setEnabled(ready&&!PhysiologyService.queryPending());send.setEnabled(ready&&!PhysiologyService.queryPending());allowBlood.setEnabled(ready&&!PhysiologyService.queryPending());diagnostic.setEnabled(ready&&"running".equals(state)&&!PhysiologyService.diagnosticPending()&&!PhysiologyService.queryPending());
        textIfChanged(motorLearningStatus,ready?PhysiologyService.motorReview():"Sin lectura actual");
        textIfChanged(hardwareAdvice,ready?PhysiologyService.hardwareAdvice():"Sin lectura actual");
        probeGpu.setEnabled(ready&&!gpuAdmission&&!GpuProbeClient.busy()&&!DiagnosticReceiptClient.busy()&&!PhysiologyService.queryPending()&&!PhysiologyService.onboardingPending()&&!PhysiologyService.diagnosticPending()&&!ModelProvisioner.busy()&&snap.blood==0&&snap.values[17]==0);
        probeOpencl.setEnabled(probeGpu.isEnabled());
        if(GpuProbeClient.busy()||DiagnosticReceiptClient.busy()||gpuAdmission){send.setEnabled(false);learn.setEnabled(false);diagnostic.setEnabled(false);downloadModel.setEnabled(false);importModel.setEnabled(false);}
        reviewTools.setEnabled(ready&&!toolBusy);launchTool.setEnabled(ready&&!toolBusy);
        reviewHardware.setEnabled(ready&&!PhysiologyService.onboardingPending()&&!PhysiologyService.queryPending()&&!PhysiologyService.diagnosticPending());
        onboard.setEnabled(ready&&!PhysiologyService.onboardingPending()&&!PhysiologyService.queryPending()&&!PhysiologyService.diagnosticPending());if(GpuProbeClient.busy()||DiagnosticReceiptClient.busy()||gpuAdmission)onboard.setEnabled(false);curriculum.setEnabled(onboard.isEnabled());withdrawCurriculum.setEnabled(onboard.isEnabled());
        textIfChanged(onboardingResult,ready?PhysiologyService.onboardingResult():"Sin lectura actual");
        if(!ready){
            textIfChanged(central,"Sin lectura actual");textIfChanged(hypo,"Sin lectura actual");textIfChanged(missions,"Sin lectura actual");textIfChanged(resources,"Sin lectura actual");textIfChanged(answer,authenticated&&PhysiologyService.queryPending()?"Interpretación en curso":"Sin consulta disponible");textIfChanged(route,authenticated&&PhysiologyService.queryPending()?"Blood · interpretación":"Sin lectura actual");textIfChanged(runnerResult,"Sin lectura actual");return;
        }
        long[] d=snap.values;BloodResources.Sample m=snap.resources;
        textIfChanged(central,"Neuronas registradas: "+d[1]+" · activas: "+d[2]+"\nSolicitudes procesadas: "+d[16]);
        textIfChanged(hypo,"Experiencias: "+d[3]+" · recuerdos: "+d[4]+"\nRelaciones experienciales: "+d[5]+"\nNecesidades: "+d[6]+" · recomendaciones: "+d[7]+"\nIncertidumbres: "+d[11]+" · objetivos sin sustento: "+d[14]+"\nPV14 humildad (peso funcional): "+d[15]+"/100");
        textIfChanged(missions,"Necesidades asignadas: "+d[8]+"\nHipótesis pendientes: "+d[9]+" · lecciones revisadas: "+d[10]+"\nRunner diagnósticos verificados: "+d[12]+"\nPresupuesto educativo: "+d[17]+"\n"+PhysiologyService.actionResult());
        textIfChanged(resources,"RAM disponible: "+number(m.memory," MiB")+"\nTemperatura Android: "+number(m.thermal," / 6")+"\nBatería: "+number(m.battery,"%")+" · "+(m.plugged==1?"Corriente":m.plugged==0?"Batería":"Desconocido")+"\nBlood: "+(snap.blood==1?"Residente":snap.blood==0?"Sin modelo":"No verificado")+" · registros: "+d[13]);
        textIfChanged(answer,PhysiologyService.queryResult());textIfChanged(route,PhysiologyService.queryRoute());textIfChanged(runnerResult,PhysiologyService.diagnosticResult());
    }
    private final Runnable refresh=new Runnable(){public void run(){render();main.postDelayed(this,500);}};
    @Override protected void onResume(){super.onResume();nextCapabilityRead=0;main.removeCallbacks(refresh);main.post(refresh);}
    @Override protected void onPause(){pauseMotorBatch();toolGeneration++;if(gpuClient!=null)gpuClient.cancel();main.removeCallbacks(refresh);super.onPause();}
    void startPulse(){
        if(!LocalIdentity.unlocked(this))return;
        if(android.os.Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},99);
        }
        startForegroundService(new Intent(this,PhysiologyService.class));
    }
    void stopPulse(){if(!LocalIdentity.unlocked(this))return;pauseMotorBatch();toolGeneration++;if(gpuClient!=null)gpuClient.cancel();stopService(new Intent(this,PhysiologyService.class));}
}

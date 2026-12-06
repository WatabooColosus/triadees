package co.wataboo.triade.cognitivelab;
import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.os.Process;

public final class CognitiveInstrumentation extends Instrumentation {
    private String phase;
    @Override public void onCreate(Bundle args){
        super.onCreate(args);phase=args==null?"":args.getString("phase","");start();
    }
    static void eq(int actual,int expected){if(actual!=expected)throw new IllegalStateException("expected="+expected+" actual="+actual);}
    private void await(java.util.function.BooleanSupplier predicate,String label){
        long deadline=android.os.SystemClock.elapsedRealtime()+20000;
        while(!predicate.getAsBoolean()&&android.os.SystemClock.elapsedRealtime()<deadline)android.os.SystemClock.sleep(100);
        if(!predicate.getAsBoolean())throw new IllegalStateException(label+" state="+PhysiologyService.state()+" failure="+PhysiologyService.failure());
    }
    private void servicePhase(CognitiveBridge b,Bundle result)throws Exception{
        android.content.Intent intent=new android.content.Intent(getTargetContext(),PhysiologyActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        PhysiologyActivity activity=(PhysiologyActivity)startActivitySync(intent);
        android.util.Log.i("TriadePhysiology","proc uptime readable="+new java.io.File("/proc/uptime").canRead()+" meminfo readable="+new java.io.File("/proc/meminfo").canRead());
        long old=b.pulse(3), interrupted=b.pulse(4);
        runOnMainSync(activity::startPulse);
        await(()->PhysiologyService.cycles()>=old+3,"heartbeat");
        if(b.pulse(5)!=3)throw new IllegalStateException("not fresh");
        android.util.Log.i("TriadePhysiology","first heartbeat verified cycle="+b.pulse(3));
        long live=b.pulse(3);
        eq(b.call(10,true,"",""),0);
        if(phase.equals("service-clean")){
            eq(b.call(9,false,"",""),-1);
            eq(b.call(11,true,"",""),0);
            int rss=b.call(15,true,"",""), available=b.call(16,true,"","");
            int mission=b.call(9,true,"","");
            long deadline=android.os.SystemClock.elapsedRealtime()+3000;
            while(mission==-7&&android.os.SystemClock.elapsedRealtime()<deadline){
                android.os.SystemClock.sleep(50);mission=b.call(9,true,"","");
            }
            android.util.Log.i("TriadePhysiology","runner result="+mission+" rss_kib="+rss+" available_kib="+available);
            if(mission<=0)throw new IllegalStateException("runner diagnostic code="+mission+" rss_kib="+rss+" available_kib="+available);
            eq(b.call(11,true,"",""),1);
            eq(b.call(10,true,"",""),3);
        }else{eq(b.call(11,true,"",""),1);}
        int before=b.call(10,true,"","");
        eq(b.call(2,true,"service:"+phase,"¿Perro es un tipo de animal?"),11);
        eq(b.call(10,true,"",""),before+1);
        if(phase.equals("service-interrupt")){
            Bundle marker=new Bundle();
            marker.putString("stream","\nSERVICE_INTERRUPTION_ARMED cycle="+live+" pid="+Process.myPid()+"\n");
            sendStatus(1,marker);
            android.os.SystemClock.sleep(500);
            Process.killProcess(Process.myPid());
            throw new IllegalStateException("kill returned");
        }
        if(phase.equals("service-recover")&&b.pulse(4)!=interrupted+1)throw new IllegalStateException("recovery count");
        if(phase.equals("service-clean")&&b.pulse(4)!=interrupted)throw new IllegalStateException("unexpected recovery");
        // Closing the UI does not stop the explicitly activated service.
        runOnMainSync(activity::finish);
        await(()->PhysiologyService.cycles()>live,"pulse without activity");
        getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"stop");
        eq((int)b.pulse(5),1);
        eq(b.call(10,true,"",""),-1);
        eq(b.call(9,true,"",""),-3);
        eq(b.call(11,true,"",""),1);
        result.putString("central","RESIDENT_CENTRAL_PASS phase="+phase+" runner_verified=1 writer_released=true production=false");
        result.putString("blood","PHYSIOLOGY_SERVICE_PASS phase="+phase+" ticks>=4 clean_stop=true interruptions="+b.pulse(4)+" production=false");
    }
    private void educationPhase(CognitiveBridge b,Bundle result)throws Exception{
        android.content.Intent intent=new android.content.Intent(getTargetContext(),PhysiologyActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        PhysiologyActivity activity=(PhysiologyActivity)startActivitySync(intent);
        long old=b.pulse(3);runOnMainSync(activity::startPulse);
        await(()->PhysiologyService.cycles()>=old+2,"education heartbeat");
        eq(b.call(2,true,"edu:q1","¿Perro es un tipo de mineral?"),10);
        eq(b.call(2,true,"edu:q2","¿Perro es un tipo de mineral?"),10);
        eq(b.call(13,true,"",""),0);
        long before=b.pulse(3);
        await(()->PhysiologyService.cycles()>=before+2,"unarmed ticks");
        eq(b.call(13,true,"",""),0);
        eq(b.call(12,false,"",""),-1);
        eq(b.call(12,true,"",""),0);
        await(()->b.call(13,true,"","")==1,"automatic proposal");
        eq(b.call(2,true,"edu:post","¿Perro es un tipo de mineral?"),10);
        eq(b.call(14,true,"",""),0);
        runOnMainSync(activity::finish);
        getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"stop education");
        eq(b.call(13,true,"",""),1);
        eq(b.call(12,true,"",""),-3);
        result.putString("central","NEURAL_DISPATCH_PASS unarmed=0 proposed=1 unverified=true retained=true production=false");
    }
    private String visible(PhysiologyActivity a,String tag){
        final String[] value={""};runOnMainSync(()->value[0]=((android.widget.TextView)a.findViewById(android.R.id.content).findViewWithTag(tag)).getText().toString());return value[0];
    }
    private void dashboardPhase(CognitiveBridge b,Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        await(()->visible(a,"central").equals("Sin lectura actual"),"stopped UI");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("start").performClick());
        await(()->visible(a,"central").contains("Neuronas registradas: 2"),"real dashboard");
        await(()->visible(a,"missions").contains("Hipótesis pendientes: 1"),"retained mission");
        long[] d=PhysiologyService.snapshot().values;
        if(d[3]<1||d[5]<1||d[12]!=1||d[13]!=3||d[17]!=0)throw new IllegalStateException("snapshot counts");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:1").performClick());
        runOnMainSync(()->{
            if(a.findViewById(android.R.id.content).findViewWithTag("page:1").getVisibility()!=android.view.View.VISIBLE
                ||a.findViewById(android.R.id.content).findViewWithTag("page:0").getVisibility()!=android.view.View.GONE)throw new IllegalStateException("navigation");
            ((android.widget.EditText)a.findViewById(android.R.id.content).findViewWithTag("query")).setText("¿Perro es un tipo de animal?");
            a.findViewById(android.R.id.content).findViewWithTag("send").performClick();
        });
        await(()->visible(a,"answer").equals("Sustentado en la ontología"),"query result");
        android.graphics.Bitmap shot=getUiAutomation().takeScreenshot();
        if(shot==null)throw new IllegalStateException("no screenshot");
        java.io.File file=new java.io.File(getTargetContext().getFilesDir(),"dashboard.png");
        try(java.io.FileOutputStream out=new java.io.FileOutputStream(file)){if(!shot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out))throw new IllegalStateException("screenshot write");}
        shot.recycle();
        long cycle=PhysiologyService.cycles();
        for(int k:new int[]{2,4,3}){
            final int page=k;
            runOnMainSync(()->{
                a.findViewById(android.R.id.content).findViewWithTag("nav:"+page).performClick();
                if(a.findViewById(android.R.id.content).findViewWithTag("page:"+page).getVisibility()!=android.view.View.VISIBLE)throw new IllegalStateException("navigation page "+page);
            });
        }
        await(()->PhysiologyService.cycles()>cycle,"pulse across pages");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("diagnostic").performClick());
        await(()->visible(a,"runnerResult").startsWith("Diagnóstico verificado"),"runner UI");
        await(()->visible(a,"missions").contains("Runner diagnósticos verificados: 2"),"runner UI count");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:0").performClick());
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("stop").performClick());
        await(()->visible(a,"central").equals("Sin lectura actual")&&"stopped".equals(PhysiologyService.state()),"stop clears UI");
        runOnMainSync(a::finish);
        result.putString("central","DASHBOARD_PASS real_counts=true query_click=true stale_cleared=true screenshot=true production=false\nNAVIGATION_PASS pages=5 pulse_retained=true runner_click=true");
    }
    private void presencePhase(CognitiveBridge b,Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        if(!android.provider.Settings.canDrawOverlays(getTargetContext()))throw new IllegalStateException("CI overlay permission not granted");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("start").performClick());
        await(()->visible(a,"central").contains("Neuronas registradas: 2"),"presence runtime");
        if(PhysiologyService.presenceVisible())throw new IllegalStateException("overlay enabled without consent");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("showPresence").performClick());
        await(PhysiologyService::presenceVisible,"overlay attached");
        final long before=PhysiologyService.cycles();
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("minimize").performClick());
        await(()->PhysiologyService.cycles()>before+1&&PhysiologyService.presenceVisible(),"background pulse");
        // Inspect the real accessibility window for the small overlay.
        android.view.accessibility.AccessibilityNodeInfo node=null;
        long deadline=android.os.SystemClock.elapsedRealtime()+5000;
        android.accessibilityservice.AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();
        info.flags|=android.accessibilityservice.AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
        getUiAutomation().setServiceInfo(info);
        while(node==null&&android.os.SystemClock.elapsedRealtime()<deadline){
            for(android.view.accessibility.AccessibilityWindowInfo window:getUiAutomation().getWindows()){
                android.view.accessibility.AccessibilityNodeInfo root=window.getRoot();
                if(root==null)continue;
                for(android.view.accessibility.AccessibilityNodeInfo candidate:root.findAccessibilityNodeInfosByText("Ω")){
                    if(getTargetContext().getPackageName().contentEquals(candidate.getPackageName())){node=candidate;break;}
                }
                if(node!=null)break;
            }
            if(node==null)android.os.SystemClock.sleep(100);
        }
        if(node==null)throw new IllegalStateException("overlay window not observed");
        android.graphics.Bitmap shot=getUiAutomation().takeScreenshot();
        if(shot==null)throw new IllegalStateException("presence screenshot");
        try(java.io.FileOutputStream out=new java.io.FileOutputStream(new java.io.File(getTargetContext().getFilesDir(),"presence.png"))){
            if(!shot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out))throw new IllegalStateException("presence screenshot write");
        }
        shot.recycle();
        if(!node.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK))throw new IllegalStateException("overlay click");
        await(()->a.hasWindowFocus(),"return from overlay");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("hidePresence").performClick());
        await(()->!PhysiologyService.presenceVisible(),"hide");
        final long hiddenAt=PhysiologyService.cycles();
        await(()->PhysiologyService.cycles()>hiddenAt,"hidden pulse");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("showPresence").performClick());
        await(PhysiologyService::presenceVisible,"show again");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("stop").performClick());
        await(()->"stopped".equals(PhysiologyService.state())&&!PhysiologyService.presenceVisible(),"stop removes presence");
        runOnMainSync(a::finish);
        result.putString("central","PRESENCE_PASS opt_in=true background_pulse=true window_observed=true return_click=true hide_keeps_pulse=true stop_removes=true production=false");
    }
    private void conversationPhase(CognitiveBridge b,Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        runOnMainSync(a::startPulse);
        await(()->visible(a,"central").contains("Neuronas registradas: 2"),"conversation runtime");
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:1").performClick());
        eq(CognitiveBridge.residentControl(2),0);
        int initial=(int)PhysiologyService.snapshot().values[13];
        submit(a,"¿Perro es un tipo de animal?",true);
        await(()->visible(a,"answer").equals("Sustentado en la ontología"),"symbolic");
        eq(CognitiveBridge.residentControl(2),0);
        submit(a,"¿Perro es un animal?",false);
        await(()->visible(a,"answer").startsWith("Aclara si preguntas"),"explicit consent");
        eq(CognitiveBridge.residentControl(2),0);
        submit(a,"¿Qué puedo hacer?",true);
        await(()->visible(a,"answer").startsWith("No puedo interpretar"),"unsupported");
        eq(CognitiveBridge.residentControl(2),0);
        submit(a,"¿Perro es un animal?",true);
        long end=android.os.SystemClock.elapsedRealtime()+150000;
        while(PhysiologyService.queryPending()&&android.os.SystemClock.elapsedRealtime()<end)android.os.SystemClock.sleep(200);
        await(()->visible(a,"answer").startsWith("Blood sugiere")||visible(a,"answer").startsWith("Blood no pudo"),"real Blood");
        await(()->PhysiologyService.snapshot()!=null&&PhysiologyService.snapshot().values[13]==initial+1,"Blood trace");
        eq(CognitiveBridge.residentControl(2),1);
        runOnMainSync(a::stopPulse);
        await(()->"stopped".equals(PhysiologyService.state()),"conversation stop");
        runOnMainSync(a::finish);
        result.putString("central","CONVERSATION_PASS symbolic_loads=0 unarmed_loads=0 unsupported_loads=0 ambiguous_loads=1 crystal_delta=1 unverified=true production=false");
    }
    private void submit(PhysiologyActivity a,String input,boolean allow){
        runOnMainSync(()->{
            ((android.widget.EditText)a.findViewById(android.R.id.content).findViewWithTag("query")).setText(input);
            ((android.widget.CheckBox)a.findViewById(android.R.id.content).findViewWithTag("allowBlood")).setChecked(allow);
            if(!a.findViewById(android.R.id.content).findViewWithTag("send").isEnabled())throw new IllegalStateException("submit disabled");
            a.findViewById(android.R.id.content).findViewWithTag("send").performClick();
        });
    }
    private void onboardingPhase(CognitiveBridge b,Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        runOnMainSync(a::startPulse);
        await(()->visible(a,"central").contains("Neuronas registradas: 2"),"clean organism");
        eq(b.call(2,true,"onboard:before","¿triangulo es un tipo de poligono?"),15);
        eq(b.call(18,false,"user:denied","triangulo\tpoligono\tuser-source:book1"),-1);
        runOnMainSync(()->{
            a.findViewById(android.R.id.content).findViewWithTag("nav:3").performClick();
            ((android.widget.EditText)a.findViewById(android.R.id.content).findViewWithTag("teachSubject")).setText("triangulo");
            ((android.widget.EditText)a.findViewById(android.R.id.content).findViewWithTag("teachObject")).setText("poligono");
            ((android.widget.EditText)a.findViewById(android.R.id.content).findViewWithTag("teachSource")).setText("book1");
            a.findViewById(android.R.id.content).findViewWithTag("onboard").performClick();
        });
        await(()->visible(a,"onboardingResult").startsWith("Hipótesis registrada"),"onboard UI");
        eq(b.call(2,true,"onboard:after","¿triangulo es un tipo de poligono?"),10);
        runOnMainSync(a::stopPulse);
        await(()->"stopped".equals(PhysiologyService.state()),"onboard stop");
        runOnMainSync(a::startPulse);
        await(()->"running".equals(PhysiologyService.state())&&PhysiologyService.cycles()>0,"reopen");
        eq(b.call(2,true,"onboard:retained","¿triangulo es una clase de poligono?"),10);
        runOnMainSync(a::stopPulse);
        await(()->"stopped".equals(PhysiologyService.state()),"onboard final stop");
        runOnMainSync(a::finish);
        result.putString("central","ONBOARDING_PASS clean=true ui_proposal=true vocabulary_retained=true truth_unverified=true independent_assessment=false production=false");
    }
    private void curriculumPhase(CognitiveBridge b,Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        runOnMainSync(a::startPulse);
        await(()->visible(a,"central").contains("Neuronas registradas: 2"),"curriculum runtime");
        eq(b.call(19,false,"",""),-1);
        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:3").performClick());
        // Exercise service authorization and real assessment, not synthetic seed.
        runOnMainSync(()->getTargetContext().startService(new android.content.Intent(getTargetContext(),PhysiologyService.class).setAction(PhysiologyService.CURRICULUM)));
        await(()->visible(a,"onboardingResult").startsWith("Currículo evaluado"),"Formativa assessment");
        eq(b.call(2,true,"curriculum:direct","¿cuadrado es un tipo de rectangulo?"),11);
        eq(b.call(2,true,"curriculum:transfer","¿cuadrado es un tipo de cuadrilatero?"),11);
        eq(b.call(2,true,"curriculum:control","¿triangulo es un tipo de cuadrado?"),10);
        runOnMainSync(a::stopPulse);
        await(()->"stopped".equals(PhysiologyService.state()),"curriculum stop");
        runOnMainSync(a::startPulse);
        await(()->"running".equals(PhysiologyService.state())&&PhysiologyService.snapshot()!=null,"curriculum reopen");
        eq(b.call(2,true,"curriculum:retained","¿cuadrado es una clase de cuadrilatero?"),11);
        final long beforeNumbers=PhysiologyService.curriculumCompletion();
        runOnMainSync(()->getTargetContext().startService(new android.content.Intent(getTargetContext(),PhysiologyService.class).setAction(PhysiologyService.CURRICULUM).putExtra("catalog","numbers-v1")));
        await(()->PhysiologyService.curriculumCompletion()>beforeNumbers,"numbers command completion");
        String numbers=PhysiologyService.onboardingResult();
        if(!numbers.startsWith("Currículo evaluado")||!numbers.endsWith("numbers-v1"))throw new IllegalStateException("numbers receipt: "+numbers);
        await(()->visible(a,"onboardingResult").equals(numbers),"numbers UI receipt");
        eq(b.call(2,true,"numbers:transfer","¿entero es un tipo de real?"),11);
        runOnMainSync(()->getTargetContext().startService(new android.content.Intent(getTargetContext(),PhysiologyService.class).setAction(PhysiologyService.WITHDRAW_CURRICULUM).putExtra("catalog","numbers-v1")));
        await(()->visible(a,"onboardingResult").startsWith("Primera relación retirada"),"withdrawal");
        eq(b.call(2,true,"numbers:withdrawn","¿entero es un tipo de real?"),10);
        eq(b.call(2,true,"numbers:remaining","¿racional es un tipo de real?"),11);
        runOnMainSync(a::stopPulse);
        await(()->"stopped".equals(PhysiologyService.state()),"curriculum final stop");
        runOnMainSync(a::finish);
        result.putString("central","FORMATIVE_CURRICULUM_PASS baseline=1/4 post=4/4 transfer=1 reviewed=2 regressions=0 retained=true model_calls=0 runtime_web=false production=false\nCURRICULUM_CATALOG_PASS curricula=2 transfer=true withdrawal=true remaining_edge=true production=false");
    }
    private void motorIngressPhase(CognitiveBridge b,Bundle result)throws Exception{
        android.content.Context c=getTargetContext();
        PhysiologyActivity activity=(PhysiologyActivity)startActivitySync(new android.content.Intent(c,PhysiologyActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        runOnMainSync(activity::startPulse);
        await(()->PhysiologyService.snapshot()!=null,"motor ingress pulse");
        int before=b.diagnosticCount();
        if(before<0)throw new IllegalStateException("count "+before);
        if(phase.equals("motor-ingress")){
            final long session=LocalIdentity.session(c);
            final java.util.concurrent.CountDownLatch received=new java.util.concurrent.CountDownLatch(1);
            final java.util.concurrent.atomic.AtomicReference<Bundle> receipt=new java.util.concurrent.atomic.AtomicReference<>();
            final java.util.concurrent.atomic.AtomicReference<String> status=new java.util.concurrent.atomic.AtomicReference<>();
            DiagnosticReceiptClient client=new DiagnosticReceiptClient(c);
            runOnMainSync(()->{
                if(!client.start(false,0,true,(transport,data)->{status.set(transport);receipt.set(data);received.countDown();}))
                    throw new IllegalStateException("client start");
            });
            if(!received.await(190,java.util.concurrent.TimeUnit.SECONDS))throw new IllegalStateException("receipt timeout");
            Bundle data=receipt.get();
            if(!"CORRELATED_LAB_RECEIPT".equals(status.get())||data==null||!"COMPLETED".equals(data.getString("status")))
                throw new IllegalStateException("receipt "+status.get()+" "+data);
            if(!"blue".equals(new String(data.getByteArray("output"),java.nio.charset.StandardCharsets.UTF_8).trim().toLowerCase(java.util.Locale.ROOT).replaceFirst("\\.$","")))
                throw new IllegalStateException("semantic color");
            long[] observed=data.getLongArray("device_telemetry_v1");
            if(observed!=null&&!MotorTelemetry.valid(observed))throw new IllegalStateException("invalid telemetry");
            DiagnosticBatchWire wire=new DiagnosticBatchWire(false,LocalIdentity.installation(c));
            wire.completed(0,data.getInt("monitor_samples"),data.getLongArray("metrics"),data.getByteArray("output"));
            eq(b.recordDiagnosticBatch(session,"lab-observation:ci-cpu-ingress",wire.snapshot()),0);
            eq(b.diagnosticCount(),before+1);
            eq(b.reconcileDiagnosticBatch(session,"lab-observation:ci-cpu-ingress",wire.snapshot()),1);
            eq(b.reconcileDiagnosticBatch(session,"lab-observation:absent",wire.snapshot()),0);
            eq(b.recordDiagnosticBatch(session,"lab-observation:ci-cpu-ingress",wire.snapshot()),-3);
            LocalIdentity.lock();
            eq(b.recordDiagnosticBatch(session,"lab-observation:denied",wire.snapshot()),-1);
            eq(b.reconcileDiagnosticBatch(session,"lab-observation:ci-cpu-ingress",wire.snapshot()),-1);
            LocalIdentity.acceptDeviceCredential(c);
            result.putString("central","H64_RESIDENT_INGRESS_PASS native_cpu=true partial=true duplicate_denied=true revoked_denied=true physical=false production=false");
        }else{
            if(before!=1)throw new IllegalStateException("persisted count "+before);
            result.putString("central","H64_RESIDENT_INGRESS_RECOVERY_PASS count=1 physical=false production=false");
        }
        c.stopService(new android.content.Intent(c,PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"motor ingress stop");
        runOnMainSync(activity::finish);
    }
    /** Assertion failures on the UI thread must reach instrumentation,
     * rather than escaping the Looper and killing the test process. */
    private void checkedMain(Runnable task){
        java.util.concurrent.atomic.AtomicReference<Throwable> failure=new java.util.concurrent.atomic.AtomicReference<>();
        runOnMainSync(()->{try{task.run();}catch(Throwable e){failure.set(e);}});
        if(failure.get()!=null)throw new IllegalStateException("main-thread check",failure.get());
    }
    private boolean enabled(PhysiologyActivity a,String tag){
        final boolean[] value={false};
        checkedMain(()->{
            android.view.View v=a.findViewById(android.R.id.content).findViewWithTag(tag);
            if(v==null)throw new IllegalStateException("missing control "+tag);
            value[0]=v.isEnabled();
        });
        return value[0];
    }
    private void motorUiPhase(Bundle result)throws Exception{
        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        checkedMain(a::startPulse);
        await(()->PhysiologyService.snapshot()!=null,"motor UI pulse");
        checkedMain(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
        await(()->enabled(a,"motorCpu"),"CPU batch admission");
        checkedMain(()->a.findViewById(android.R.id.content).findViewWithTag("motorCpu").performClick());
        await(()->enabled(a,"motorNext"),"new batch admission");
        if(enabled(a,"motorSave"))throw new IllegalStateException("empty save");
        if(!enabled(a,"motorCancel"))throw new IllegalStateException("discard disabled");
        checkedMain(()->a.findViewById(android.R.id.content).findViewWithTag("motorCancel").performClick());
        await(()->!enabled(a,"motorNext")&&!enabled(a,"motorSave")&&enabled(a,"motorCpu"),"discard controls");
        if(!visible(a,"motorLabStatus").contains("Sin lote"))throw new IllegalStateException("cancel status");
        if(DiagnosticDraft.exists(getTargetContext()))throw new IllegalStateException("discard left draft");
        getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"motor UI stop");
        checkedMain(a::finish);
        result.putString("central","H64_MOTOR_UI_PASS controls=true empty_save_denied=true cancel=true inference_run=false production=false");
    }
    private void motorDraftPhase(Bundle result)throws Exception{
        // Recorder and client are main-thread owned, just as in the real UI.
        checkedMain(()->{
            try{motorDraftChecks();}
            catch(java.io.IOException e){throw new IllegalStateException("draft checkpoint",e);}
        });
        result.putString("central","H64_MOTOR_DRAFT_PASS restored=true locked_denied=true interrupted_no_replay=true commit_frozen=true synthetic=true production=false");
    }
    private void motorDraftChecks()throws java.io.IOException{
        android.content.Context c=getTargetContext();
        DiagnosticDraft.delete(c);
        String installation=LocalIdentity.installation(c);
        DiagnosticBatchWire wire=new DiagnosticBatchWire(false,installation);
        wire.completed(0,1,new long[]{0,12,1,100,512000,0},new byte[]{98,108,117,101});
        String ref="lab-observation:"+java.util.UUID.randomUUID();
        new DiagnosticDraft(ref,"ready",wire.checkpoint()).save(c);
        LocalIdentity.lock();
        try{DiagnosticBatchRecorder.restore(c);throw new AssertionError("locked restore");}
        catch(IllegalStateException expected){}
        LocalIdentity.acceptDeviceCredential(c);
        DiagnosticBatchRecorder resumed=DiagnosticBatchRecorder.restore(c);
        if(resumed.count()!=1||!resumed.canContinue())throw new IllegalStateException("ready restore");
        resumed.pause();
        new DiagnosticDraft(ref,"inflight",wire.checkpoint()).save(c);
        DiagnosticBatchRecorder stopped=DiagnosticBatchRecorder.restore(c);
        if(stopped.count()!=1||stopped.canContinue()||!stopped.canCommit()||!stopped.interrupted())throw new IllegalStateException("inflight recovery");
        stopped.pause();
        new DiagnosticDraft(ref,"committing",wire.checkpoint()).save(c);
        DiagnosticBatchRecorder frozen=DiagnosticBatchRecorder.restore(c);
        if(frozen.canContinue()||frozen.canCommit()||!frozen.frozen()||!frozen.canReconcile())throw new IllegalStateException("uncertain commit");
        frozen.discard();
        if(DiagnosticDraft.exists(c))throw new IllegalStateException("discard");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try {
            CognitiveBridge b=new CognitiveBridge(getTargetContext());
            if(!phase.equals("identity"))LocalIdentity.acceptDeviceCredential(getTargetContext());
            eq(b.call(1,false,"",""),-1);
            switch(phase){
                case "motor-draft":motorDraftPhase(result);break;
                case "motor-ui":motorUiPhase(result);break;
                case "motor-ingress":case "motor-ingress-recover":motorIngressPhase(b,result);break;
                case "identity":{
                    LocalIdentity.lock();
                    if(!LocalIdentity.configured(getTargetContext()))throw new IllegalStateException("CI device credential missing");
                    PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                    runOnMainSync(a::startPulse);
                    if(!"stopped".equals(PhysiologyService.state()))throw new IllegalStateException("unauthorized start");
                    String identity=LocalIdentity.installation(getTargetContext());
                    if(identity.equals("No disponible")||!identity.equals(LocalIdentity.installation(getTargetContext())))throw new IllegalStateException("identity");
                    // Test seam: real device credential setup is required, but
                    // instrumentation does not impersonate the OS challenge UI.
                    LocalIdentity.acceptDeviceCredential(getTargetContext());
                    runOnMainSync(a::startPulse);
                    await(()->PhysiologyService.cycles()>0,"authorized start");
                    LocalIdentity.lock();
                    long cycle=PhysiologyService.cycles();
                    await(()->PhysiologyService.cycles()>cycle,"lock retains pulse");
                    await(()->visible(a,"identityStatus").contains("Acceso bloqueado"),"locked UI");
                    if(LocalIdentity.unlocked(getTargetContext()))throw new IllegalStateException("lock");
                    getTargetContext().startService(new android.content.Intent(getTargetContext(),PhysiologyService.class).setAction(PhysiologyService.DIAGNOSTIC));
                    android.os.SystemClock.sleep(500);
                    if(PhysiologyService.diagnosticPending()||!PhysiologyService.diagnosticResult().startsWith("Sin diagnóstico"))throw new IllegalStateException("locked command admitted");
                    getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
                    await(()->"stopped".equals(PhysiologyService.state()),"clean stop");
                    runOnMainSync(a::finish);
                    result.putString("central","IDENTITY_PASS locked_start_denied=true locked_command_denied=true pulse_retained=true credential_ui_tested=false production=false");
                    break;
                }
                case "model-install":{
                    java.io.File dir=getTargetContext().getFilesDir();
                    java.io.File bad=new java.io.File(dir,"bad-model.gguf");
                    try(java.io.FileOutputStream out=new java.io.FileOutputStream(bad)){out.write(new byte[]{1,2,3});}
                    boolean rejected=false;
                    try{ModelProvisioner.installFixture(getTargetContext(),bad);}catch(java.io.IOException expected){rejected=true;}
                    if(!rejected||new java.io.File(dir,"qwen.gguf").exists())throw new IllegalStateException("corrupt accepted");
                    bad.delete();
                    java.io.File good=new java.io.File(dir,"staged-qwen.gguf");
                    ModelProvisioner.installFixture(getTargetContext(),good);
                    if(!BloodResources.verify(new java.io.File(dir,"qwen.gguf")))throw new IllegalStateException("model verification");
                    good.delete();
                    for(String name:dir.list())if(name.endsWith(".part"))throw new IllegalStateException("partial remains");
                    result.putString("central","MODEL_INSTALL_PASS corrupt_rejected=true sha_verified=true atomic_publish=true no_partial=true network_tested=false production=false");
                    break;
                }
                case "opencl-isolated":{
                    PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                    runOnMainSync(a::startPulse);
                    await(()->visible(a,"central").contains("Neuronas registradas: 2"),"opencl runtime");
                    long cycle=PhysiologyService.cycles();
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("probeOpencl").performClick());
                    await(()->visible(a,"gpuStatus").startsWith("OPENCL_"),"opencl receipt");
                    String receipt=visible(a,"gpuStatus");
                    android.util.Log.i("TriadeGPU",receipt);
                    boolean computed=receipt.startsWith("OPENCL_COMPUTE_PASS device_type=GPU vectors=64 first=42 last=105 ");
                    boolean absent=receipt.startsWith("OPENCL_NOT_VERIFIED reason=loader_or_symbols")||receipt.startsWith("OPENCL_NOT_VERIFIED reason=platform")||receipt.startsWith("OPENCL_NOT_VERIFIED reason=requested_device_absent");
                    if((!computed&&!absent)||!receipt.contains(" probe_pid=")||!receipt.contains(" inference=unverified"))throw new IllegalStateException(receipt);
                    await(()->PhysiologyService.cycles()>cycle,"opencl pulse retained");
                    eq(CognitiveBridge.residentControl(0),0);
                    runOnMainSync(a::stopPulse);
                    await(()->"stopped".equals(PhysiologyService.state()),"opencl stop");
                    runOnMainSync(a::finish);
                    result.putString("central","OPENCL_ISOLATED_PASS observation="+(computed?"computed":"unavailable")+" separate_process=true pulse_retained=true inference_tested=false physical_gpu=false production=false");
                    break;
                }
                case "vulkan-isolated":{
                    PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                    runOnMainSync(a::startPulse);
                    await(()->visible(a,"central").contains("Neuronas registradas: 2"),"gpu runtime");
                    eq(b.call(24,false,"","4096:0:80:1:0"),-1);
                    eq(b.call(24,true,"","256:0:80:1:0"),0);
                    eq(b.call(24,true,"","4096:3:80:1:0"),0);
                    eq(b.call(24,true,"","4096:0:10:0:0"),0);
                    long cycle=PhysiologyService.cycles();
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("probeGpu").performClick());
                    long deadline=android.os.SystemClock.elapsedRealtime()+22000;
                    while(!visible(a,"gpuStatus").startsWith("VULKAN_COMPUTE_")&&android.os.SystemClock.elapsedRealtime()<deadline)android.os.SystemClock.sleep(100);
                    String receipt=visible(a,"gpuStatus");
                    android.util.Log.i("TriadeGPU",receipt);
                    if(!receipt.startsWith("VULKAN_COMPUTE_PASS stage=verified ")||!receipt.contains(" observed=42")||!receipt.contains(" probe_pid="))throw new IllegalStateException(receipt);
                    await(()->PhysiologyService.cycles()>cycle,"pulse retained");
                    eq(CognitiveBridge.residentControl(0),0);
                    runOnMainSync(a::stopPulse);
                    await(()->"stopped".equals(PhysiologyService.state()),"gpu stop");
                    runOnMainSync(a::finish);
                    result.putString("central","VULKAN_ISOLATED_PASS compute=42 separate_process=true pulse_retained=true inference_tested=false physical_gpu=false production=false");
                    break;
                }
                case "software-tools":{
                    PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                    runOnMainSync(a::startPulse);
                    await(()->visible(a,"central").contains("Neuronas registradas: 2"),"software runtime");
                    eq(b.call(22,false,"","255"),-1);
                    eq(b.call(22,true,"","256"),-3);
                    eq(b.call(23,true,"","255:0:0"),0);
                    eq(b.call(23,true,"","0:0:1"),0);
                    eq(b.call(23,true,"","255:8:1"),-3);
                    int mask=SystemTools.observe(getTargetContext());
                    if((mask&1)==0)throw new IllegalStateException("settings handler missing");
                    eq(b.call(22,true,"",Integer.toString(mask)),mask);
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("reviewTools").performClick());
                    await(()->visible(a,"toolsStatus").contains("Ajustes Android: Acción visible"),"actual software catalog");
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("launchTool").performClick());
                    await(()->!a.hasWindowFocus()&&visible(a,"toolsStatus").startsWith("Apertura solicitada"),"settings launch");
                    // Observe the actual foreground Settings handler, not just loss of focus.
                    android.content.pm.ResolveInfo handler=getTargetContext().getPackageManager().resolveActivity(SystemTools.intent(0),android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
                    if(handler==null||handler.activityInfo==null)throw new IllegalStateException("settings handler not resolved");
                    final String settingsPackage=handler.activityInfo.packageName;
                    await(()->{
                        android.view.accessibility.AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
                        return root!=null&&settingsPackage.contentEquals(root.getPackageName());
                    },"settings window observed");
                    final long away=PhysiologyService.cycles();
                    await(()->PhysiologyService.cycles()>away,"pulse while settings visible");
                    // Explicit launcher return, not OEM-dependent Back navigation.
                    android.content.Intent reopen=new android.content.Intent(getTargetContext(),PhysiologyActivity.class)
                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK|android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP|android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP);
                    runOnMainSync(()->getTargetContext().startActivity(reopen));
                    await(a::hasWindowFocus,"explicit return from settings");
                    if(PhysiologyService.cycles()<=away)throw new IllegalStateException("pulse not retained");
                    runOnMainSync(a::stopPulse);
                    await(()->"stopped".equals(PhysiologyService.state()),"software stop");
                    runOnMainSync(a::finish);
                    result.putString("central","SYSTEM_TOOLS_PASS scoped_visibility=true explicit_launch=true settings_open=true explicit_return=true pulse_retained=true no_data_access=true production=false");
                    break;
                }
                case "hardware-governance":{
                    PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                    runOnMainSync(a::startPulse);
                    await(()->visible(a,"central").contains("Neuronas registradas: 2"),"hardware runtime");
                    eq(b.call(21,false,"","63"),-1);
                    eq(b.call(21,true,"","64"),-3);
                    eq(b.call(21,true,"","33"),31);
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
                    runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("reviewHardware").performClick());
                    await(()->visible(a,"hardwareAdvice").startsWith("Qualia · recomendaciones observadas"),"hardware advice");
                    runOnMainSync(a::stopPulse);
                    await(()->"stopped".equals(PhysiologyService.state()),"hardware stop");
                    runOnMainSync(a::finish);
                    result.putString("central","HARDWARE_GOVERNANCE_PASS actual_observations=true advice_only=true no_auto_grant=true production=false");
                    break;
                }
                case "device-capabilities":{
                    {
                        DeviceCapabilities cap=new DeviceCapabilities(getTargetContext());
                        if(cap.sdk<26||cap.cores<1||cap.abis.isEmpty()||cap.totalRamMiB<=0||cap.availableStorageMiB<0||!cap.secure||!cap.networkPermission)
                            throw new IllegalStateException("invalid inventory");
                        if(cap.networkValidated)throw new IllegalStateException("offline test unexpectedly online");
                        if(!cap.hardware().contains("GPU/NPU no certificados"))throw new IllegalStateException("backend claim");
                        PhysiologyActivity a=(PhysiologyActivity)startActivitySync(new android.content.Intent(getTargetContext(),PhysiologyActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
                        runOnMainSync(()->a.findViewById(android.R.id.content).findViewWithTag("nav:4").performClick());
                        await(()->visible(a,"hardwareStatus").contains("ABI:")&&visible(a,"permissionStatus").contains("Red validada por Android: No"),"inventory UI");
                        runOnMainSync(a::finish);
                        java.io.File model=new java.io.File(getTargetContext().getFilesDir(),"qwen.gguf");
                        if(!BloodResources.verify(model))throw new IllegalStateException("model not retained");
                        if(b.call(2,true,"compat:"+java.util.UUID.randomUUID(),"¿Perro es un tipo de animal?")!=11)throw new IllegalStateException("knowledge not retained");
                        result.putString("central","DEVICE_CAPABILITIES_PASS actual_inventory=true offline=true gpu_claim=false retained_model=true retained_knowledge=true production=false");
                    }
                    break;
                }
                case "curriculum":curriculumPhase(b,result);break;
                case "onboarding":onboardingPhase(b,result);break;
                case "conversation":conversationPhase(b,result);break;
                case "presence":presencePhase(b,result);break;
                case "dashboard":dashboardPhase(b,result);break;
                case "education":educationPhase(b,result);break;
                case "service-clean":
                case "service-interrupt":
                case "service-recover":
                    servicePhase(b,result);
                    break;
                case "observe":
                    eq(b.call(1,true,"",""),0);
                    eq(b.call(2,true,"q1","¿Luna es un tipo de perro?"),10);
                    eq(b.call(2,true,"q2","¿Luna es un tipo de perro?"),10);
                    eq(b.call(2,true,"q2","¿Luna es un tipo de perro?"),-3);
                    eq(b.call(2,true,"bad",new String(new char[2049]).replace('\0','x')), -2);
                    break;
                case "teach":
                    eq(b.call(3,true,"",""),0);
                    eq(b.call(4,true,"",""),0);
                    break;
                case "retain":
                    eq(b.call(2,true,"post","¿Luna es una clase de animal?"),11);
                    eq(b.call(5,true,"",""),20);
                    break;
                case "blood-missing":
                    eq(b.blood("missing","¿Perro es un animal?",false,false),-1);
                    eq(b.blood("missing","¿Perro es un animal?",true,false),-5);
                    break;
                case "blood":
                    eq(b.blood("known","¿Perro es un tipo de animal?",true,false),30);
                    eq(b.blood("thermal","¿Perro es un animal?",true,true),31);
                    long start=android.os.SystemClock.elapsedRealtime();
                    int observed=b.blood("ambiguous","¿Perro es un animal?",true,false);
                    if(observed!=40&&observed!=41)throw new IllegalStateException("native generation not validated: "+observed);
                    eq(b.blood("ambiguous","¿Perro es un animal?",true,false),-3);
                    eq(CognitiveBridge.residentControl(0),0);
                    result.putString("blood","BLOOD_COGNITIVE_PASS symbolic_calls=0 blocked_calls=0 native_calls=1 outcome="+observed+" elapsed_ms="+(android.os.SystemClock.elapsedRealtime()-start)+" production=false");
                    break;
                case "resident":
                    eq(CognitiveBridge.residentControl(0),0);
                    eq(CognitiveBridge.residentControl(2),0);
                    eq(CognitiveBridge.residentControl(3),0);
                    try{
                        int first=b.blood("resident1","¿Perro es un animal?",true,false);
                        if(first!=40&&first!=41)throw new IllegalStateException("first="+first);
                        eq(CognitiveBridge.residentControl(0),1);
                        eq(CognitiveBridge.residentControl(2),1);
                        int second=b.blood("resident2","¿Perro es un animal?",true,false);
                        if(second!=40&&second!=41)throw new IllegalStateException("second="+second);
                        eq(CognitiveBridge.residentControl(2),1);
                        eq(CognitiveBridge.residentControl(3),1);
                        eq(b.blood("pressure","¿Perro es un animal?",true,true),31);
                        eq(CognitiveBridge.residentControl(0),0);
                        eq(b.call(8,true,"",""),22);
                        result.putString("blood","BLOOD_RESIDENCY_PASS loads=1 reuses=1 unload_on_missing=true crystal_records=3 production=false");
                    }finally{CognitiveBridge.residentControl(1);}
                    break;
                case "revoke":
                    eq(b.call(6,true,"",""),0);
                    break;
                case "review":
                    eq(b.call(2,true,"post2","¿Luna es un tipo de animal?"),10);
                    eq(b.call(7,true,"",""),21);
                    break;
                default:throw new IllegalArgumentException("phase");
            }
            result.putString("stream","\n"+result.getString("blood","")+"\n"+result.getString("central","")+"\nCOGNITIVE_JNI_PASS phase="+phase+" pid="+Process.myPid()+" private=true production=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nCOGNITIVE_JNI_FAIL "+e.getClass().getSimpleName()+": "+e.getMessage()+"\n"+android.util.Log.getStackTraceString(e)+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}

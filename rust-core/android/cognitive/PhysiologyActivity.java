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
    private TextView status,central,hypo,resources,missions,answer;
    private EditText query;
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
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setBackgroundColor(BG);
        body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);body.setPadding(dp(18),dp(16),dp(18),dp(22));scroll.addView(body);
        TextView header=text("TRÍADE  /  OS",25,FG);header.setTypeface(null,Typeface.BOLD);body.addView(header);
        body.addView(text("Agencia Digital Wataboo · laboratorio local",12,MUTED));
        status=section("status","●  SUPERVISOR");
        central=section("central","CENTRAL · RED NEURONAL");
        hypo=section("hypo","HIPOTÁLAMO · CRISTAL / ONTOLOGÍA / QUALIA");
        missions=section("missions","CREADORA · FORMATIVA · RUNNER");
        resources=section("resources","METABOLISMO · BLOOD");
        start=button("start","Activar organismo",v->startPulse());
        stop=button("stop","Detener organismo",v->stopPulse());
        learn=button("learn","Autorizar 2 pasos educativos",v->action(PhysiologyService.EDUCATE));
        cancel=button("cancel","Cancelar autorización educativa",v->action(PhysiologyService.CANCEL_EDUCATION));
        body.addView(text("Consulta ontológica local · sin Blood",16,GREEN));
        query=new EditText(this);query.setTag("query");query.setTextColor(FG);query.setHintTextColor(MUTED);
        query.setHint("¿Perro es un tipo de animal?");query.setMaxLines(3);query.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(2048)});body.addView(query);
        send=button("send","Consultar Central",v->{
            String input=query.getText().toString();
            if(input.trim().isEmpty()){query.setError("Escribe una consulta");return;}
            if(!usable())return;
            startService(new Intent(this,PhysiologyService.class).setAction(PhysiologyService.QUERY).putExtra("input",input));
        });
        answer=section("answer","RESULTADO");
        setContentView(scroll);render();
    }
    private boolean usable(){
        String s=PhysiologyService.state();PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        return snap!=null&&SystemClock.elapsedRealtime()-snap.at<=6000&&("running".equals(s)||"resource_limited".equals(s)||"education_blocked".equals(s));
    }
    private void action(String action){if(usable())startService(new Intent(this,PhysiologyService.class).setAction(action));}
    private String number(long n,String suffix){return n<0?"Desconocido":n+suffix;}
    private void render(){
        String state=PhysiologyService.state();
        PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        boolean ready=usable()&&snap!=null;
        status.setText(state+" · "+(ready?"Pulso "+snap.cycle:"Sin lectura actual")+(PhysiologyService.failure().isEmpty()?"":"\n"+PhysiologyService.failure()));
        status.setTextColor(ready&&"running".equals(state)?GREEN:MUTED);
        start.setEnabled("stopped".equals(state)||"failed".equals(state));stop.setEnabled(!"stopped".equals(state));
        learn.setEnabled(ready&&"running".equals(state));cancel.setEnabled(ready);send.setEnabled(ready);
        if(!ready){
            central.setText("Sin lectura actual");hypo.setText("Sin lectura actual");missions.setText("Sin lectura actual");resources.setText("Sin lectura actual");answer.setText("Sin consulta disponible");return;
        }
        long[] d=snap.values;BloodResources.Sample m=snap.resources;
        central.setText("Neuronas registradas: "+d[1]+" · activas: "+d[2]+"\nSolicitudes procesadas: "+d[16]);
        hypo.setText("Experiencias: "+d[3]+" · recuerdos: "+d[4]+"\nRelaciones experienciales: "+d[5]+"\nNecesidades: "+d[6]+" · recomendaciones: "+d[7]+"\nIncertidumbres: "+d[11]+" · objetivos sin sustento: "+d[14]+"\nPV14 humildad (peso funcional): "+d[15]+"/100");
        missions.setText("Necesidades asignadas: "+d[8]+"\nHipótesis pendientes: "+d[9]+" · lecciones revisadas: "+d[10]+"\nRunner diagnósticos verificados: "+d[12]+"\nPresupuesto educativo: "+d[17]+"\n"+PhysiologyService.actionResult());
        resources.setText("RAM disponible: "+number(m.memory," MiB")+"\nTemperatura Android: "+number(m.thermal," / 6")+"\nBatería: "+number(m.battery,"%")+" · "+(m.plugged==1?"Corriente":m.plugged==0?"Batería":"Desconocido")+"\nBlood: "+(snap.blood==1?"Residente":snap.blood==0?"Sin modelo":"No verificado")+" · registros: "+d[13]);
        answer.setText(PhysiologyService.queryResult());
    }
    private final Runnable refresh=new Runnable(){public void run(){render();main.postDelayed(this,500);}};
    @Override protected void onResume(){super.onResume();main.removeCallbacks(refresh);main.post(refresh);}
    @Override protected void onPause(){main.removeCallbacks(refresh);super.onPause();}
    void startPulse(){
        if(android.os.Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},99);
        }
        startForegroundService(new Intent(this,PhysiologyService.class));
    }
    void stopPulse(){stopService(new Intent(this,PhysiologyService.class));}
}

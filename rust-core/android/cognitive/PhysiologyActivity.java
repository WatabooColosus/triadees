package co.wataboo.triade.cognitivelab;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.widget.LinearLayout;
import android.widget.Button;
import android.widget.TextView;

public final class PhysiologyActivity extends Activity{
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(32,32,32,32);
        TextView label=new TextView(this);label.setText("Tríade · Laboratorio fisiológico\nServicio visible, sin inferencia automática.");
        layout.addView(label);
        Button start=new Button(this);start.setText("Activar pulso");start.setOnClickListener(v->startPulse());layout.addView(start);
        Button stop=new Button(this);stop.setText("Detener pulso");stop.setOnClickListener(v->stopPulse());layout.addView(stop);
        Button learn=new Button(this);learn.setText("Autorizar 2 pasos educativos experimentales");
        learn.setOnClickListener(v->startService(new Intent(this,PhysiologyService.class).setAction(PhysiologyService.EDUCATE)));layout.addView(learn);
        Button cancel=new Button(this);cancel.setText("Cancelar autorización educativa");
        cancel.setOnClickListener(v->startService(new Intent(this,PhysiologyService.class).setAction(PhysiologyService.CANCEL_EDUCATION)));layout.addView(cancel);
        setContentView(layout);
    }
    void startPulse(){startForegroundService(new Intent(this,PhysiologyService.class));}
    void stopPulse(){stopService(new Intent(this,PhysiologyService.class));}
}

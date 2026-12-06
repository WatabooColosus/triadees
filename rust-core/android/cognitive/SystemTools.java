package co.wataboo.triade.cognitivelab;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.provider.Settings;
import android.provider.AlarmClock;
import android.provider.MediaStore;

/** Narrow tool catalog. No arbitrary package, URI, extras or data access. */
final class SystemTools {
    static final String[] LABELS={"Ajustes Android","Documentos","Calculadora","Reloj","Calendario","Contactos","Cámara","Navegador"};
    static Intent intent(int index){
        switch(index){
            case 0:return new Intent(Settings.ACTION_SETTINGS);
            case 1:return new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            case 2:return new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_CALCULATOR);
            case 3:return new Intent(AlarmClock.ACTION_SHOW_ALARMS);
            case 4:return new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_CALENDAR);
            case 5:return new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_CONTACTS);
            case 6:return new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA);
            case 7:return new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_BROWSER);
            default:throw new IllegalArgumentException("tool");
        }
    }
    static int observe(Context context){
        int mask=0;
        for(int index=0;index<LABELS.length;index++){
            try{if(!context.getPackageManager().queryIntentActivities(intent(index),0).isEmpty())mask|=1<<index;}
            catch(RuntimeException ignored){}
        }
        return mask;
    }
    static String describe(int mask){
        StringBuilder text=new StringBuilder("Qualia · oportunidades de software");
        for(int index=0;index<LABELS.length;index++)text.append("\n").append(LABELS[index]).append(": ").append((mask&(1<<index))!=0?"Acción visible":"No verificada");
        return text.toString();
    }
}

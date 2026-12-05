package co.wataboo.triade.cognitivelab;

import android.content.Context;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.TextView;

/** Small user-enabled presence, never an input-capturing full-screen overlay. */
final class PresenceWindow {
    private final Context context;
    private final WindowManager manager;
    private final Handler main=new Handler(Looper.getMainLooper());
    private TextView dot;
    private int lastColor;
    private String lastDescription;
    private final Runnable update=new Runnable(){public void run(){
        if(dot==null)return;
        if(!Settings.canDrawOverlays(context)){hide();return;}
        PhysiologyService.Snapshot snap=PhysiologyService.snapshot();
        String state=PhysiologyService.state();
        boolean fresh=snap!=null&&SystemClock.elapsedRealtime()-snap.at<=6000;
        int color=!fresh?0xff637384:"running".equals(state)?0xff16865c:0xffac6a16;
        if(color!=lastColor){
            GradientDrawable bg=new GradientDrawable();
            bg.setColor(color);bg.setCornerRadius(dp(24));
            bg.setStroke(dp(2),0xffd8e8ef);
            dot.setBackground(bg);lastColor=color;
        }
        String description="Tríade · "+(fresh?state:"sin lectura actual")+". Tocar para abrir; mantener para ocultar.";
        if(!description.equals(lastDescription)){dot.setContentDescription(description);lastDescription=description;}
        main.postDelayed(this,1000);
    }};
    PresenceWindow(Context context){
        this.context=context;manager=context.getSystemService(WindowManager.class);
    }
    private int dp(int value){return Math.round(value*context.getResources().getDisplayMetrics().density);}
    boolean show(){
        if(dot!=null)return true;
        if(manager==null||!Settings.canDrawOverlays(context))return false;
        TextView view=new TextView(context);view.setText("Ω");view.setTextSize(22);view.setTextColor(0xffffffff);
        view.setGravity(Gravity.CENTER);view.setClickable(true);
        view.setOnClickListener(v->{
            // Only a deliberate tap may bring the Activity to the foreground.
            try{context.startActivity(new Intent(context,PhysiologyActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP));}
            catch(RuntimeException e){android.util.Log.w("TriadePresence","open refused",e);}
        });
        view.setOnLongClickListener(v->{hide();return true;});
        WindowManager.LayoutParams lp=new WindowManager.LayoutParams(dp(48),dp(48),
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT);
        lp.gravity=Gravity.END|Gravity.CENTER_VERTICAL;lp.x=dp(8);
        try{manager.addView(view,lp);dot=view;lastColor=0;lastDescription=null;PhysiologyService.presenceChanged(true);main.post(update);return true;}
        catch(RuntimeException e){android.util.Log.w("TriadePresence","overlay refused",e);return false;}
    }
    void hide(){
        main.removeCallbacks(update);
        TextView v=dot;dot=null;
        if(v!=null)try{manager.removeViewImmediate(v);}catch(RuntimeException ignored){}
        PhysiologyService.presenceChanged(false);
    }
}

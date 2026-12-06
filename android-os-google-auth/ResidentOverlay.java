package co.wataboo.triade;

import android.app.KeyguardManager;
import android.content.*;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.TextView;
import org.json.JSONObject;

/** Small opt-in, non-focusable entry point. Does not read or control other apps. */
final class ResidentOverlay {
 private final Context c;
 private final WindowManager wm;
 private final Handler main=new Handler(Looper.getMainLooper());
 private TextView bubble;
 private WindowManager.LayoutParams params;
 private boolean stopped;
 private int startX,startY;
 private float downX,downY;
 private boolean dragged;
 static volatile boolean attached=false;
 static volatile boolean appVisible=false;

 static boolean requested(Context c){
  return c.getSharedPreferences("local_supervisor",0).getBoolean("overlay",false);
 }
 static void setRequested(Context c,boolean value){
  c.getSharedPreferences("local_supervisor",0).edit().putBoolean("overlay",value).commit();
 }
 ResidentOverlay(Context context){
  c=context;wm=c.getSystemService(WindowManager.class);
 }
 private int dp(float n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
 private final Runnable tick=new Runnable(){
  @Override public void run(){
   if(stopped)return;
   try{refresh();}catch(RuntimeException e){remove();}
   main.postDelayed(this,2000);
  }
 };
 void start(){main.post(tick);}
 void close(){stopped=true;main.removeCallbacks(tick);remove();}
 private boolean eligible(){
  KeyguardManager k=c.getSystemService(KeyguardManager.class);
  PowerManager p=c.getSystemService(PowerManager.class);
  return Monitor.requested(c)&&requested(c)&&Settings.canDrawOverlays(c)
      &&!appVisible&&k!=null&&!k.isKeyguardLocked()&&p!=null&&p.isInteractive();
 }
 private void refresh(){
  if(!eligible()||wm==null){remove();return;}
  if(bubble==null)attach();
  int color=Color.rgb(145,161,182);String label="Sin latido reciente";
  try{
   JSONObject s=new JSONObject(Monitor.snapshot);
   long age=SystemClock.elapsedRealtime()-s.optLong("elapsed",-1);
   if(age>=0&&age<90000){
    String health=s.optString("nativeHealth","unknown");
    label=NativeHealth.label(health);
    if("blocked".equals(s.optString("admission"))||"blocked".equals(health))color=Color.rgb(255,113,132);
    else if("acquiring".equals(health))color=Color.rgb(95,175,255);
    else if("unknown".equals(health))color=Color.rgb(145,161,182);
    else color=Color.rgb(234,187,98);
   }
  }catch(Exception ignored){}
  GradientDrawable bg=new GradientDrawable();
  bg.setShape(GradientDrawable.OVAL);bg.setColor(Color.rgb(16,37,53));bg.setStroke(dp(3),color);
  bubble.setBackground(bg);
  bubble.setContentDescription("Abrir Tríade. "+label);
 }
 private void attach(){
  int size=dp(56);
  params=new WindowManager.LayoutParams(size,size,WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
      WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
      PixelFormat.TRANSLUCENT);
  params.gravity=Gravity.TOP|Gravity.LEFT;
  params.x=Math.max(0,width()-size-dp(12));params.y=dp(140);
  bubble=new TextView(c);bubble.setText("Ω");bubble.setTextSize(28);
  bubble.setTextColor(Color.rgb(86,226,215));bubble.setGravity(Gravity.CENTER);
  bubble.setClickable(true);
  bubble.setOnClickListener(v->{
   if(!eligible())return;
   try{
    Intent i=new Intent(c,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
    c.startActivity(i);
   }catch(RuntimeException ignored){}
  });
  bubble.setOnTouchListener((v,e)->{
   switch(e.getActionMasked()){
    case MotionEvent.ACTION_DOWN:
     startX=params.x;startY=params.y;downX=e.getRawX();downY=e.getRawY();dragged=false;return true;
    case MotionEvent.ACTION_MOVE:
     float dx=e.getRawX()-downX,dy=e.getRawY()-downY;
     if(Math.abs(dx)>dp(8)||Math.abs(dy)>dp(8))dragged=true;
     if(dragged){
      params.x=Math.max(0,Math.min(width()-params.width,startX+(int)dx));
      params.y=Math.max(0,Math.min(height()-params.height,startY+(int)dy));
      try{wm.updateViewLayout(bubble,params);}catch(RuntimeException ex){remove();}
     }
     return true;
    case MotionEvent.ACTION_UP:if(!dragged)v.performClick();return true;
    case MotionEvent.ACTION_CANCEL:return true;
    default:return false;
   }
  });
  try{wm.addView(bubble,params);attached=true;}
  catch(RuntimeException e){bubble=null;attached=false;}
 }
 private int width(){return Build.VERSION.SDK_INT>=30?wm.getCurrentWindowMetrics().getBounds().width():c.getResources().getDisplayMetrics().widthPixels;}
 private int height(){return Build.VERSION.SDK_INT>=30?wm.getCurrentWindowMetrics().getBounds().height():c.getResources().getDisplayMetrics().heightPixels;}
 private void remove(){
  if(bubble!=null){try{wm.removeView(bubble);}catch(RuntimeException ignored){}bubble=null;}
  attached=false;
 }
}

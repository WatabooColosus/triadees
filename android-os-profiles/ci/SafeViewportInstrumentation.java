package co.wataboo.triade.standalone;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Insets;
import android.os.Build;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.WebView;
import java.util.concurrent.atomic.AtomicBoolean;

/** CI-only geometry check of the actual native activity, no login bypass. */
final class SafeViewportInstrumentation {
 static void check(Instrumentation test)throws Exception{
  if(Build.VERSION.SDK_INT<35)throw new IllegalStateException("Expected API 35+");
  Intent intent=new Intent(test.getTargetContext(),co.wataboo.triade.MainActivity.class);
  intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
  Activity activity=test.startActivitySync(intent);
  try{
   AtomicBoolean valid=new AtomicBoolean(false);
   long end=SystemClock.elapsedRealtime()+30000;
   while(!valid.get()&&SystemClock.elapsedRealtime()<end){
    test.runOnMainSync(()->{
     View decor=activity.getWindow().getDecorView();
     View found=decor.findViewWithTag("triade-safe-viewport");
     WindowInsets insets=decor.getRootWindowInsets();
     if(!(found instanceof ViewGroup)||insets==null)return;
     ViewGroup root=(ViewGroup)found;
     if(root.getChildCount()!=1||!(root.getChildAt(0) instanceof WebView))return;
     View web=root.getChildAt(0);
     Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
     if(bars.top<=0||web.getWidth()<=0||web.getHeight()<=0)return;
     valid.set(root.getPaddingTop()>=bars.top&&root.getPaddingBottom()>=bars.bottom&&
       root.getPaddingLeft()>=bars.left&&root.getPaddingRight()>=bars.right&&
       web.getTop()>=root.getPaddingTop()&&web.getLeft()>=root.getPaddingLeft()&&
       web.getBottom()<=root.getHeight()-root.getPaddingBottom()&&
       web.getRight()<=root.getWidth()-root.getPaddingRight());
    });
    if(!valid.get())SystemClock.sleep(250);
   }
   if(!valid.get())throw new IllegalStateException("WebView overlaps system insets or layout was not observed");
   co.wataboo.triade.ResidentMetabolismInstrumentation.check(test,activity);
  }finally{test.runOnMainSync(activity::finish);}
 }
}

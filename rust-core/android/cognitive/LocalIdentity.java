package co.wataboo.triade.cognitivelab;

import android.app.KeyguardManager;
import android.content.Context;
import android.os.SystemClock;
import android.provider.Settings;
import java.util.UUID;

/** Device-owner session, separate from service lifetime. No stored password. */
final class LocalIdentity {
    private static volatile long until;
    // Session stamp distinguishes reauthentication from the prior grant.
    static long session(Context context){return unlocked(context)?until:0;}
    private static final long TTL=5*60*1000L;
    static boolean configured(Context context){
        KeyguardManager k=context.getSystemService(KeyguardManager.class);
        return k!=null&&k.isDeviceSecure();
    }
    static boolean unlocked(Context context){
        if(!configured(context))return false;
        KeyguardManager k=context.getSystemService(KeyguardManager.class);
        return !k.isDeviceLocked()&&until>SystemClock.elapsedRealtime();
    }
    static void acceptDeviceCredential(Context context){
        if(configured(context))until=SystemClock.elapsedRealtime()+TTL;
    }
    static void lock(){until=0;}
    static synchronized String installation(Context context){
        android.content.SharedPreferences p=context.getSharedPreferences("local-identity",Context.MODE_PRIVATE);
        String id=p.getString("installation",null);
        if(id!=null)return id;
        id=UUID.randomUUID().toString();
        if(!p.edit().putString("installation",id).commit())return "No disponible";
        return id;
    }
}

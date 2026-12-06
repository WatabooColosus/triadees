package co.wataboo.triade.cognitivelab;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;

/** Optional battery sensors. No additional manifest permission. */
final class MotorTelemetryReader {
    static void observe(Context c,MotorTelemetry t,BloodResources.Sample s){
        int temp=-1;long energy=-1,charge=-1;
        try{
            Intent b=c.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if(b!=null)temp=b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,-1);
            BatteryManager m=c.getSystemService(BatteryManager.class);
            if(m!=null){
                energy=m.getLongProperty(BatteryManager.BATTERY_PROPERTY_ENERGY_COUNTER);
                charge=m.getIntProperty(BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER);
            }
        }catch(RuntimeException ignored){}
        t.observe(s.time,s.memory,s.thermal,s.battery,s.plugged,temp,energy,charge);
    }
}

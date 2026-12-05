package co.wataboo.triade.cognitivelab;

import android.app.ActivityManager;
import android.content.Context;
import android.content.pm.PackageManager;
import android.content.pm.FeatureInfo;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.PowerManager;
import android.os.StatFs;
import android.provider.Settings;

/** Hardware and permission observations, not proof of inference backends. */
final class DeviceCapabilities {
    final int sdk,cores;
    final String abis,device;
    final long totalRamMiB,availableStorageMiB;
    final boolean overlay,notifications,secure,networkPermission,networkValidated;
    final Boolean batteryExempt;
    final boolean vulkanDeclared;
    final String gles,peripherals;
    DeviceCapabilities(Context c){
        sdk=Build.VERSION.SDK_INT;cores=Runtime.getRuntime().availableProcessors();
        abis=android.text.TextUtils.join(", ",Build.SUPPORTED_ABIS);
        device=Build.MANUFACTURER+" "+Build.MODEL;
        ActivityManager am=c.getSystemService(ActivityManager.class);
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
        if(am!=null)am.getMemoryInfo(m);
        totalRamMiB=am==null?-1:m.totalMem/1048576L;
        long free=-1;
        try{free=new StatFs(c.getFilesDir().getAbsolutePath()).getAvailableBytes()/1048576L;}catch(RuntimeException ignored){}
        availableStorageMiB=free;
        overlay=Settings.canDrawOverlays(c);
        android.app.NotificationManager nm=c.getSystemService(android.app.NotificationManager.class);
        notifications=nm!=null&&nm.areNotificationsEnabled()&&(sdk<33||c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED);
        secure=LocalIdentity.configured(c);
        PowerManager pm=c.getSystemService(PowerManager.class);
        batteryExempt=pm==null?null:pm.isIgnoringBatteryOptimizations(c.getPackageName());
        networkPermission=c.checkSelfPermission(android.Manifest.permission.INTERNET)==PackageManager.PERMISSION_GRANTED;
        boolean validated=false;
        try{
            ConnectivityManager cm=c.getSystemService(ConnectivityManager.class);
            Network net=cm==null?null:cm.getActiveNetwork();
            NetworkCapabilities caps=net==null?null:cm.getNetworkCapabilities(net);
            validated=caps!=null&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        }catch(RuntimeException ignored){}
        networkValidated=validated;
        PackageManager pkg=c.getPackageManager();
        vulkanDeclared=pkg.hasSystemFeature(PackageManager.FEATURE_VULKAN_HARDWARE_VERSION);
        StringBuilder devices=new StringBuilder();
        String[][] features={{"Cámara",PackageManager.FEATURE_CAMERA_ANY},{"Micrófono",PackageManager.FEATURE_MICROPHONE},
            {"Bluetooth LE",PackageManager.FEATURE_BLUETOOTH_LE},{"USB host",PackageManager.FEATURE_USB_HOST},
            {"NFC",PackageManager.FEATURE_NFC},{"GPS",PackageManager.FEATURE_LOCATION_GPS},
            {"Acelerómetro",PackageManager.FEATURE_SENSOR_ACCELEROMETER},{"Giroscopio",PackageManager.FEATURE_SENSOR_GYROSCOPE},
            {"Audio de baja latencia",PackageManager.FEATURE_AUDIO_LOW_LATENCY}};
        for(String[] entry:features)devices.append("\n").append(entry[0]).append(": ").append(yes(pkg.hasSystemFeature(entry[1])));
        peripherals=devices.toString();
        gles=am==null?"No verificado":am.getDeviceConfigurationInfo().getGlEsVersion();
    }
    int observationFlags(){
        return (vulkanDeclared?1:0)|(overlay?2:0)|(notifications?4:0)|(Boolean.TRUE.equals(batteryExempt)?8:0)|(networkValidated?16:0)|(secure?32:0);
    }
    private static String yes(boolean value){return value?"Sí":"No";}
    private static String size(long mib){return mib<0?"No verificado":mib+" MiB";}
    String hardware(){
        return device+"\nAndroid "+Build.VERSION.RELEASE+" · API "+sdk+"\nABI: "+abis+
            "\nCPU: "+cores+" procesadores disponibles al proceso"+
            "\nRAM física reportada: "+size(totalRamMiB)+"\nAlmacenamiento privado libre: "+size(availableStorageMiB)+
            "\nOpenGL ES declarado: "+gles+"\nVulkan declarado: "+yes(vulkanDeclared)+
            "\nBlood: ruta CPU implementada; GPU/NPU no certificados en esta APK";
    }
    String permissions(){
        return "Superposición: "+yes(overlay)+"\nNotificaciones: "+yes(notifications)+
            "\nCredencial Android configurada: "+yes(secure)+
            "\nExención de optimización de batería: "+(batteryExempt==null?"No verificada":batteryExempt?"Sí":"No")+
            "\nPermiso de Internet: "+yes(networkPermission)+"\nRed validada por Android: "+yes(networkValidated)+
            "\nArchivos externos: selección individual mediante Android (SAF)"+
            "\nNo se ha solicitado acceso global a archivos, accesibilidad ni root.";
    }
}

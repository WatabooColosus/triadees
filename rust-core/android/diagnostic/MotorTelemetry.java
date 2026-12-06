package co.wataboo.triade.cognitivelab;

/** Bounded device-wide observations, not energy attributed to inference.
 * Main-loop samples cover watchdog arming through final receipt preparation.
 * -1 means unavailable, never zero imputed for missing sensors.
 */
final class MotorTelemetry {
    static final long MAX_ENERGY_NWH=1000000000000L,MAX_CHARGE_UAH=100000000L;
    private int n;
    private long first,last,minRam=Long.MAX_VALUE,maxGap;
    private int firstThermal,lastThermal,maxThermal,firstTemp,lastTemp,maxTemp;
    private int firstBattery,lastBattery,firstPlug,lastPlug;
    private long firstEnergy,lastEnergy,firstCharge,lastCharge;
    private boolean temps=true,energy=true,charge=true,unplugged=true,invalid;
    private static boolean between(long x,long lo,long hi){return x>=lo&&x<=hi;}
    void observe(long time,long ram,int thermal,int battery,int plugged,int temp,long remainingEnergy,long remainingCharge){
        if(n>=192||time<0||!between(ram,0,1048576)||!between(thermal,0,6)||
            !between(battery,0,100)||!between(plugged,0,1)||(n>0&&time<last)){
            invalid=true;return;
        }
        if(!between(temp,0,1000))temps=false;
        if(!between(remainingEnergy,0,MAX_ENERGY_NWH))energy=false;
        if(!between(remainingCharge,0,MAX_CHARGE_UAH))charge=false;
        unplugged&=plugged==0;
        if(n==0){
            first=time;firstThermal=thermal;firstTemp=temp;maxTemp=temp;
            firstBattery=battery;firstPlug=plugged;firstEnergy=remainingEnergy;firstCharge=remainingCharge;
        }else{
            maxGap=Math.max(maxGap,time-last);
            if(remainingEnergy>lastEnergy)energy=false;
            if(remainingCharge>lastCharge)charge=false;
        }
        n++;last=time;minRam=Math.min(minRam,ram);
        lastThermal=thermal;maxThermal=Math.max(maxThermal,thermal);
        lastTemp=temp;maxTemp=Math.max(maxTemp,temp);
        lastBattery=battery;lastPlug=plugged;lastEnergy=remainingEnergy;lastCharge=remainingCharge;
    }
    long[] summary(){
        if(invalid||n<2||last<=first||last-first>190000||maxGap>5000)return null;
        long[] a={n,last-first,maxGap,minRam,firstThermal,maxThermal,lastThermal,
            temps?firstTemp:-1,temps?maxTemp:-1,temps?lastTemp:-1,firstBattery,lastBattery,
            firstPlug,lastPlug,unplugged&&energy?firstEnergy-lastEnergy:-1,
            unplugged&&charge?firstCharge-lastCharge:-1,unplugged?1:0};
        return valid(a)?a:null;
    }
    static boolean valid(long[] a){
        if(a==null||a.length!=17||!between(a[0],2,192)||!between(a[1],1,190000)||
            !between(a[2],1,Math.min(5000,a[1]))||!between(a[3],0,1048576))return false;
        if(!between(a[4],0,6)||!between(a[5],Math.max(a[4],a[6]),6)||!between(a[6],0,6))return false;
        boolean absent=a[7]==-1&&a[8]==-1&&a[9]==-1;
        if(!absent&&(!between(a[7],0,1000)||!between(a[9],0,1000)||!between(a[8],Math.max(a[7],a[9]),1000)))return false;
        if(!between(a[10],0,100)||!between(a[11],0,100)||!between(a[12],0,1)||!between(a[13],0,1)||!between(a[16],0,1))return false;
        if(a[16]==1&&(a[12]!=0||a[13]!=0))return false;
        if(a[16]==0&&(a[14]!=-1||a[15]!=-1))return false;
        return between(a[14],-1,MAX_ENERGY_NWH)&&between(a[15],-1,MAX_CHARGE_UAH);
    }
}

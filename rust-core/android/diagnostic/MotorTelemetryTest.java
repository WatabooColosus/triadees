package co.wataboo.triade.cognitivelab;
public final class MotorTelemetryTest{
    static void require(boolean b){if(!b)throw new AssertionError();}
    static void sample(MotorTelemetry t,long time,int plugged,long energy,long charge,int temp){
        t.observe(time,2048,1,80,plugged,temp,energy,charge);
    }
    public static void main(String[] args){
        MotorTelemetry t=new MotorTelemetry();
        sample(t,100,0,100000,5000,300);sample(t,1100,0,90000,4990,320);
        long[] a=t.summary();
        require(MotorTelemetry.valid(a)&&a[14]==10000&&a[15]==10&&a[8]==320);
        t=new MotorTelemetry();sample(t,100,0,100000,5000,300);sample(t,1100,1,90000,4990,320);
        a=t.summary();require(a[14]==-1&&a[15]==-1&&a[16]==0);
        t=new MotorTelemetry();sample(t,100,0,Long.MIN_VALUE,Integer.MIN_VALUE,-1);sample(t,1100,0,90000,4990,320);
        a=t.summary();require(a[14]==-1&&a[15]==-1&&a[7]==-1);
        t=new MotorTelemetry();sample(t,100,0,100000,5000,300);sample(t,1100,0,100001,5001,320);
        a=t.summary();require(a[14]==-1&&a[15]==-1);
        t=new MotorTelemetry();sample(t,100,0,100000,5000,300);sample(t,6100,0,90000,4990,320);
        require(t.summary()==null);
        t=new MotorTelemetry();sample(t,100,0,100000,5000,300);sample(t,99,0,90000,4990,320);
        require(t.summary()==null);
        require(!MotorTelemetry.valid(new long[17]));
        System.out.println("H64_METABOLIC_TELEMETRY_PASS synthetic=true device_energy_only=true missing_not_zero=true");
    }
}

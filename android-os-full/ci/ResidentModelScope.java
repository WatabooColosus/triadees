package co.wataboo.triade.standalone;

/** Experimental instrumentation scope, not an Android service or a permanent cache. */
public final class ResidentModelScope implements AutoCloseable {
 private final Thread owner=Thread.currentThread();
 private boolean closed;
 private ResidentModelScope(){
  if(!NativeInference.beginResidentScope())throw new IllegalStateException("resident scope busy");
 }
 public static ResidentModelScope open(){return new ResidentModelScope();}
 public static int[] snapshot(){
  int[] s=NativeInference.residentSnapshot();
  if(s==null||s.length!=4)throw new IllegalStateException("resident snapshot unavailable");
  return s;
 }
 @Override public void close(){
  if(closed)return;
  if(Thread.currentThread()!=owner||!NativeInference.endResidentScope())
   throw new IllegalStateException("resident scope release denied");
  closed=true;
 }
 /** No model required: exercise actual JNI reservation and cross-thread denial. */
 public static void verifyEmptyLifecycle() throws Exception {
  try(ResidentModelScope scope=open()){
   int[] s=snapshot();
   if(s[0]!=1||s[1]!=0||s[2]!=0||s[3]!=0||NativeInference.engineStateNative()!=1)
    throw new AssertionError("empty scope state");
   if(NativeInference.beginResidentScope())throw new AssertionError("duplicate scope");
   java.util.concurrent.ExecutorService worker=java.util.concurrent.Executors.newSingleThreadExecutor();
   try{
    boolean acquired=worker.submit(()->NativeInference.beginResidentScope()).get(5,java.util.concurrent.TimeUnit.SECONDS);
    boolean released=worker.submit(()->NativeInference.endResidentScope()).get(5,java.util.concurrent.TimeUnit.SECONDS);
    if(acquired||released)throw new AssertionError("cross-thread ownership");
   }finally{worker.shutdownNow();}
   boolean blocked=false;
   try{NativeInference.embedNomic("unused",new byte[]{1});}
   catch(IllegalStateException e){blocked="Qwen scope reserved".equals(e.getMessage());}
   if(!blocked)throw new AssertionError("embedding not excluded");
  }
  int[] s=snapshot();
  if(s[0]!=0||s[1]!=0||NativeInference.engineStateNative()!=0)
   throw new AssertionError("scope leaked");
  try(ResidentModelScope scope=open()){
   if(snapshot()[0]!=1)throw new AssertionError("scope did not reopen");
  }
 }
}

package co.wataboo.triade;

import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/** Bounded thread-owned session fence. Not a resource or model reservation. */
final class ResidentEducationAuthority implements AutoCloseable {
 static final long MAX_TURN_MS=120000L;
 private final Thread owner=Thread.currentThread();
 private final BooleanSupplier session;
 private final LongSupplier clock;
 private final long start;
 private long last;
 private boolean revoked,claimed;
 ResidentEducationAuthority(BooleanSupplier session,LongSupplier clock){
  this.session=session;this.clock=clock;
  start=clock.getAsLong();last=start;
  if(start<0)revoked=true;
 }
 boolean allowed(){
  if(Thread.currentThread()!=owner||revoked)return false;
  long now=clock.getAsLong();
  if(owner.isInterrupted()||now<last||now-start>=MAX_TURN_MS||!session.getAsBoolean()){
   revoked=true;return false;
  }
  last=now;return true;
 }
 boolean claimGeneration(){
  if(!allowed()||claimed)return false;
  claimed=true;return true;
 }
 @Override public void close(){
  if(Thread.currentThread()!=owner)throw new IllegalStateException("education authority owner");
  revoked=true;
 }
}

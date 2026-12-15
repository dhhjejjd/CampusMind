package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Student-only booking transport. A displayed row belongs to one screen and account. */
final class PeerApi {
 private static final String PATH="/peer-study.jsp";
 private final Api api;
 private final String uid;
 PeerApi(Api api,String uid){
  if(api==null||uid==null||uid.isEmpty())throw new IllegalArgumentException();
  this.api=api;this.uid=uid;
 }
 final class Booking {
  private final PeerApi source=PeerApi.this;
  final String id,slot,topic,state;
  final boolean mentor;
  final long starts,expires,now;
  private Booking(JSONObject row,long now)throws Exception{
   this.now=now;
   id=uuid(row.getString("id"));slot=uuid(row.getString("slot"));
   topic=row.getString("topic");state=row.getString("state");
   mentor=row.getBoolean("mentor");starts=row.getLong("starts");expires=row.getLong("expires");
   if(!(row.get("mentor") instanceof Boolean)||starts<=0||starts>253402299899L||expires<=0||expires>starts||
      !Arrays.asList("boundary","containment","travel","literature","other").contains(topic)||
      !Arrays.asList("held","accepted","declined","cancelled","expired","ended").contains(state))
    throw new IOException();
  }
  long deadline(){return "held".equals(state)?expires:"accepted".equals(state)?starts+900:0;}
  boolean canStudy(){return "accepted".equals(state)||"ended".equals(state);}
  boolean permits(String action){
   if(now>=deadline())return false;
   return "held".equals(state)?!mentor&&("accept".equals(action)||"decline".equals(action)):"cancel".equals(action);
  }
  boolean sameBooking(Booking other){
   return other!=null&&source==other.source&&id.equals(other.id)&&slot.equals(other.slot)&&
     topic.equals(other.topic)&&mentor==other.mentor&&starts==other.starts&&expires==other.expires;
  }
 }
 private static String uuid(String id)throws IOException{
  try{if(UUID.fromString(id).toString().equals(id))return id;}
  catch(IllegalArgumentException ignored){}
  throw new IOException();
 }
 final class Snapshot {
  final long now;
  final Map<String,Booking> bookings;
  private Snapshot(JSONObject data)throws Exception{
   now=data.getLong("now");
   if(now<=0)throw new IOException();
   JSONArray rows=data.getJSONArray("bookings");
   Map<String,Booking> all=new LinkedHashMap<>();
   for(int i=0;i<rows.length();i++){
    Booking b=new Booking(rows.getJSONObject(i),now);
    if(all.put(b.id,b)!=null)throw new IOException();
   }
   bookings=Collections.unmodifiableMap(all);
  }
 }
 private void verifyOwner()throws Exception{
  JSONObject me=api.get("/api/auth/me");
  if(!"student".equals(me.getString("role"))||!uid.equals(me.getString("user"))||
     !uid.equals(me.getString("effective")))throw new SecurityException();
 }
 Snapshot read()throws Exception{
  synchronized(api){
   verifyOwner();
   return new Snapshot(api.get(PATH));
  }
 }
 JSONObject study(Booking booking,BooleanSupplier current,String... command)throws Exception{
  if(booking==null||booking.source!=this||!booking.canStudy())throw new SecurityException();
  String[] fields=Arrays.copyOf(command,command.length+2);
  fields[command.length]="booking";fields[command.length+1]=booking.id;
  synchronized(api){
   if(!current.getAsBoolean())throw new InterruptedIOException();
   verifyOwner();
   JSONObject result=api.postForm("/study-lab.jsp",current,fields);
   if(!current.getAsBoolean())throw new InterruptedIOException();
   return result;
  }
 }
 Snapshot respond(Booking shown,String action,BooleanSupplier current)throws Exception{
  if(shown==null||shown.source!=this)throw new SecurityException();
  if(!shown.permits(action))throw new Api.Rejected(409,"当前无法办理");
  synchronized(api){
   if(!current.getAsBoolean())throw new InterruptedIOException();
   Booking fresh=read().bookings.get(shown.id);
   if(!shown.sameBooking(fresh)||!shown.state.equals(fresh.state)||!fresh.permits(action))
    throw new Api.Rejected(409,"预约已变化");
   JSONObject ack=api.postForm(PATH,current,"action",action,"id",shown.id);
   if(!shown.id.equals(ack.getString("id")))throw new IOException();
   Snapshot result=read();
   Booking updated=result.bookings.get(shown.id);
   String expected="accept".equals(action)?"accepted":"decline".equals(action)?"declined":"cancelled";
   if(!shown.sameBooking(updated)||!expected.equals(updated.state))throw new IOException();
   return result;
  }
 }
}

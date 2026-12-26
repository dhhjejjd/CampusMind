package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Student-only booking transport. A displayed row belongs to one screen and account. */
final class PeerApi {
 private static final String PATH="/compat/peer-study";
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
 // Keep one command ID for the lifetime of a displayed choice, including uncertain replies.
 final class Offer {
  private final PeerApi source=PeerApi.this;
  final String id,topic,demand,holdId=UUID.randomUUID().toString();
  final int available,capacity;
  final long starts;
  final String blocked;
  private Offer(JSONObject row,JSONObject request,Snapshot view,List<Long> teaching)throws Exception{
   id=uuid(row.getString("id"));topic=row.getString("topic");
   demand=uuid(request.getString("id"));
   starts=row.getLong("starts");capacity=row.getInt("capacity");available=row.getInt("available");
   if(starts<=view.now||starts>253402299899L||capacity<1||capacity>3||available<0||available>capacity||
      !Arrays.asList("boundary","containment","travel","literature","other").contains(topic))throw new IOException();
   String reason=available==0?"名额已满":"";
   for(long own:teaching)if(Math.abs(own-starts)<900)reason="与我的讲解时间冲突";
   for(Booking b:view.bookings.values()){
    if(b.deadline()<=view.now)continue;
    if(Math.abs(b.starts-starts)<900)reason="与已有预约冲突";
    if(!b.mentor&&b.topic.equals(topic)){reason="此疑点已有预约或预留";break;}
   }
   blocked=reason;
  }
  boolean sameChoice(Offer fresh){
   return fresh!=null&&source==fresh.source&&id.equals(fresh.id)&&topic.equals(fresh.topic)
      &&demand.equals(fresh.demand)&&starts==fresh.starts&&capacity==fresh.capacity
      &&available==fresh.available&&blocked.isEmpty()&&fresh.blocked.isEmpty();
  }
  boolean matches(Booking b){
   return b!=null&&source==b.source&&!b.mentor&&holdId.equals(b.id)&&id.equals(b.slot)&&topic.equals(b.topic)
     &&starts==b.starts&&b.deadline()>b.now;
  }
 }
 final class Snapshot {
  final long now;
  final Map<String,Booking> bookings;
  final Map<String,Offer> offers;
  Snapshot(JSONObject data,JSONArray requests)throws Exception{
   now=data.getLong("now");
   if(now<=0)throw new IOException();
   JSONArray rows=data.getJSONArray("bookings");
   Map<String,Booking> all=new LinkedHashMap<>();
   for(int i=0;i<rows.length();i++){
    Booking b=new Booking(rows.getJSONObject(i),now);
    if(all.put(b.id,b)!=null)throw new IOException();
   }
   bookings=Collections.unmodifiableMap(all);
   Map<String,JSONObject> active=new HashMap<>();
   for(int i=0;i<requests.length();i++){
    JSONObject request=requests.getJSONObject(i);
    if("peer".equals(request.getString("channel"))&&active.put(request.getString("topic"),request)!=null)
     throw new IOException();
   }
   JSONArray slots=data.getJSONArray("slots");
   List<Long> teaching=new ArrayList<>();
   Set<String> ids=new HashSet<>();
   for(int i=0;i<slots.length();i++){
    JSONObject row=slots.getJSONObject(i);
    if(!(row.get("mine") instanceof Boolean)||!ids.add(uuid(row.getString("id"))))throw new IOException();
    if(row.getBoolean("mine"))teaching.add(row.getLong("starts"));
   }
   Map<String,Offer> choices=new LinkedHashMap<>();
   for(int i=0;i<slots.length();i++){
    JSONObject row=slots.getJSONObject(i);
    if(row.getBoolean("mine"))continue;
    JSONObject request=active.get(row.getString("topic"));
    if(request==null||request.getLong("expires")<=row.getLong("starts"))continue;
    Offer offer=new Offer(row,request,this,teaching);
    choices.put(offer.id,offer);
   }
   offers=Collections.unmodifiableMap(choices);
  }
 }
 private void verifyOwner()throws Exception{
  JSONObject me=api.get("/api/auth/me");
  if(!"student".equals(me.getString("role"))||!uid.equals(me.getString("user"))||
     !uid.equals(me.getString("effective")))throw new SecurityException();
 }
 Snapshot appointments()throws Exception{
  synchronized(api){
   verifyOwner();
   return new Snapshot(api.get(PATH),new JSONArray());
  }
 }
 Snapshot read()throws Exception{
  synchronized(api){
   verifyOwner();
   JSONObject data=api.get(PATH);
   JSONArray slots=data.getJSONArray("slots"),requests=new JSONArray();
   for(int i=0;i<slots.length();i++){
    if(!slots.getJSONObject(i).getBoolean("mine")){
     requests=api.get("/compat/study-help").getJSONArray("items");
     break;
    }
   }
   return new Snapshot(data,requests);
  }
 }
 Snapshot hold(Offer shown,BooleanSupplier current)throws Exception{
  if(shown==null||shown.source!=this)throw new SecurityException();
  synchronized(api){
   if(!current.getAsBoolean())throw new InterruptedIOException();
   Snapshot fresh=read();
   Booking prior=fresh.bookings.get(shown.holdId);
   if(prior!=null){
    if(!shown.matches(prior))throw new Api.Rejected(409,"原预留已变化");
    return fresh;
   }
   if(!shown.sameChoice(fresh.offers.get(shown.id)))throw new Api.Rejected(409,"求助或时段已变化");
   JSONObject ack;
   try{
    ack=api.postForm(PATH,current,"action","hold","id",shown.holdId,"slot",shown.id,"rid",shown.demand);
   }catch(SecurityException denied){
    // A withdrawn demand also produces HTTP 403. Only expire the login if identity verification fails.
    verifyOwner();
    throw new Api.Rejected(409,"求助或时段已变化");
   }
   if(!current.getAsBoolean())throw new InterruptedIOException();
   if(!shown.holdId.equals(ack.getString("id")))throw new IOException();
   Snapshot result=read();
   if(!shown.matches(result.bookings.get(shown.holdId)))throw new Api.Rejected(409,"预留状态已变化");
   return result;
  }
 }
 JSONObject study(Booking booking,BooleanSupplier current,String... command)throws Exception{
  if(booking==null||booking.source!=this||!booking.canStudy())throw new SecurityException();
  String[] fields=Arrays.copyOf(command,command.length+2);
  fields[command.length]="booking";fields[command.length+1]=booking.id;
  synchronized(api){
   if(!current.getAsBoolean())throw new InterruptedIOException();
   verifyOwner();
   JSONObject result=api.postForm("/compat/study-lab",current,fields);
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

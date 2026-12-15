package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.Arrays;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;

/** Student-only transport. Identity, event, proposal and the displayed decision travel together. */
final class RoundApi {
 private static final String PATH="/api/rounds";
 private final Api api;
 private final String uid;
 RoundApi(Api api,String uid){
  if(api==null||uid==null||uid.isEmpty())throw new IllegalArgumentException();
  this.api=api;this.uid=uid;
 }
 private void verify()throws Exception{
  JSONObject me=api.get("/api/auth/me");
  if(!"student".equals(me.getString("role"))||!uid.equals(me.getString("user"))||
     !uid.equals(me.getString("effective")))throw new SecurityException();
 }
 Snapshot read(int eventId)throws Exception{
  if(eventId<=0)throw new IllegalArgumentException();
  synchronized(api){
   verify();
   return new Snapshot(this,eventId,api.get(PATH+"?id="+eventId));
  }
 }

 Snapshot respond(Snapshot displayed,String action)throws Exception{
  return respond(displayed,action,()->true);
 }
 Snapshot respond(Snapshot displayed,String action,BooleanSupplier current)throws Exception{
  if(displayed==null||displayed.source!=this)throw new SecurityException();
  if(!displayed.permits(action))throw new Api.Rejected(409,"请先核对本轮意愿");
  synchronized(api){
   if(!current.getAsBoolean())throw new InterruptedIOException();
   // A confirmation cannot follow a new invitation or undo a choice just made on another device.
   Snapshot fresh=read(displayed.eventId);
   if(!fresh.sameDecision(displayed)||!fresh.permits(action))throw new Api.Rejected(409,"工位征询已变化");
   JSONObject body=new JSONObject().put("eventId",fresh.eventId).put("action",action).put("planId",fresh.planId);
   Snapshot result=new Snapshot(this,fresh.eventId,api.postJson(PATH,body,current));
   if(!fresh.planId.equals(result.planId)||!action.equals(result.choice))throw new IOException();
   return result;
  }
 }

 static final class Snapshot {
  private final RoundApi source;
  final String stage,planId,choice,deviceKey,receiptId;
  final int eventId,round;
  final long now,starts,split,ends,replyUntil,checkinStart,checkinStop,confirmedAt;

  private static String uuid(String value)throws IOException{
   try{if(UUID.fromString(value).toString().equals(value))return value;}
   catch(IllegalArgumentException ignored){}
   throw new IOException();
  }
  private Snapshot(RoundApi source,int id,JSONObject data)throws Exception{
   this.source=source;
   eventId=data.getInt("eventId");now=data.getLong("now");stage=data.getString("stage");
   if(id!=eventId||now<=0||data.has("devices")||data.has("deviceKeys")||data.has("invitedCount")||
      data.has("receiptCount")||data.has("agreeCount"))throw new IOException();
   if("none".equals(stage)){
    planId=choice=deviceKey=receiptId="";
    starts=ends=split=replyUntil=checkinStart=checkinStop=confirmedAt=0;
    round=0;
    return;
   }
   if(!Arrays.asList("pending","ready","declined","withdrawn","expired","stale","confirmed").contains(stage))
    throw new IOException();
   planId=uuid(data.getString("planId"));choice=data.getString("choice");round=data.getInt("round");
   starts=data.getLong("starts");ends=data.getLong("ends");split=data.getLong("split");
   replyUntil=data.getLong("replyUntil");checkinStart=data.getLong("checkinStart");checkinStop=data.getLong("checkinStop");
   if(starts<=0||split-starts<300||ends-split<300||replyUntil<=0||replyUntil>starts||
      (Arrays.asList("pending","ready","confirmed").contains(stage)&&(checkinStart<0||checkinStop<=checkinStart))||
      round<1||round>2||
      !Arrays.asList("pending","agree","decline","kept").contains(choice)||
      (round==1)!=("kept".equals(choice))||("ready".equals(stage)&&!"agree".equals(choice)))throw new IOException();
   if("confirmed".equals(stage)){
    receiptId=uuid(data.getString("receiptId"));deviceKey=data.getString("deviceKey");
    confirmedAt=data.getLong("confirmedAt");
    if(!deviceKey.matches("PC-[A-Z0-9_-]{1,48}")||confirmedAt<=0||confirmedAt>=replyUntil||
       (round==2&&!"agree".equals(choice)))throw new IOException();
   }else{
    // A terminal or invalidated plan can never display a cached allocation.
    receiptId=deviceKey="";confirmedAt=0;
   }
  }
  boolean open(){return round==2&&now<replyUntil&&("pending".equals(stage)||"ready".equals(stage));}
  boolean canAgree(){return open()&&"pending".equals(choice);}
  boolean canDecline(){return open()&&("pending".equals(choice)||"agree".equals(choice));}
  private boolean permits(String action){
   return "agree".equals(action)?canAgree():"decline".equals(action)&&canDecline();
  }
  boolean sameDecision(Snapshot old){
   return old!=null&&source==old.source&&eventId==old.eventId&&planId.equals(old.planId)&&
          stage.equals(old.stage)&&choice.equals(old.choice)&&round==old.round&&starts==old.starts&&
          split==old.split&&ends==old.ends&&replyUntil==old.replyUntil&&
          checkinStart==old.checkinStart&&checkinStop==old.checkinStop;
  }
 }
}

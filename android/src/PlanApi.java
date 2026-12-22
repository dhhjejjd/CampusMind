package app.campusmind.mobile;

import org.json.*;
import java.io.IOException;
import java.util.*;

/** Memory only. A displayed plan is bound to one authenticated client and revision. */
final class PlanApi {
 static final String PATH="/compat/personal-plan";
 private final Api api;
 private final String uid;
 PlanApi(Api api,String uid){this.api=api;this.uid=uid;}
 private void verify()throws Exception{
  JSONObject who=api.get("/api/auth/me");
  if(uid.isEmpty()||!"student".equals(who.getString("role"))||
    !uid.equals(who.getString("user"))||!uid.equals(who.getString("effective")))throw new SecurityException();
 }
 Snapshot read()throws Exception{
  synchronized(api){
   verify();
   JSONObject plan;
   try{plan=api.get(PATH+"?review=1");}
   catch(Api.Rejected e){
    if(e.status!=400&&e.status!=404)throw e;
    plan=api.get(PATH);
   }catch(IOException e){plan=api.get(PATH);}
   return new Snapshot(this,plan,api.get("/api/state"));
  }
 }
 static final class Item {
  final JSONObject original,live;
  final int id;
  final String ticket,status;
  final boolean changed,retainable;
  final List<String> conflicts=new ArrayList<>(),risks=new ArrayList<>();
  boolean reviewed,locked;
  Item(JSONObject saved,JSONObject current,String ticket,boolean eligible,long now)throws JSONException{
   original=saved;live=current;id=saved.getInt("id");this.ticket=ticket;
   changed=current==null||current.getInt("revision")!=saved.getInt("revision")||
    !current.getString("place").equals(saved.getString("place"))||
    !current.getString("title").equals(saved.getString("title"))||
    current.getLong("starts")!=saved.getLong("starts")||current.getLong("ends")!=saved.getLong("ends")||
    !current.getString("phase").equals(saved.getString("phase"));
   boolean active=current!=null&&"live".equals(current.optString("phase"))&&current.optInt("public_catalog",0)==1;
   retainable=active&&current.getLong("starts")>now&&current.getInt("revision")>0;
   if(!active)status="已下架或当前不可见";
   else if(current.getLong("ends")<=now)status="已结束";
   else if(!retainable)status="已开始";
   else if(!ticket.isEmpty())status=ticket;
   else if(!eligible)status="暂无报名资格";
   else if("scheduled".equals(current.optString("registration_state")))status="报名未开始";
   else if(!"open".equals(current.optString("registration_state"))||now>=current.optLong("deadline"))status="报名已截止";
   else if(seats()<=0||current.optInt("waiting")>0)status="需排队候补";
   else status="报名开放";
  }
  int seats(){return Math.max(0,live.optInt("capacity")-live.optInt("booked")-live.optInt("offered"));}
  JSONObject display(){return live==null?original:live;}
 }
 static boolean overlaps(JSONObject a,JSONObject b){
  return a.optLong("starts")<b.optLong("ends")&&b.optLong("starts")<a.optLong("ends");
 }
 static final class Snapshot {
  final PlanApi source;
  final long revision,now;
  final String journeyHint;
  final boolean eligible,preserve,avoidSteps;
  final int gap;
  final long reviewedAt;
  boolean reviewComplete=true;
  final JSONObject state;
  final Map<Integer,Item> items=new LinkedHashMap<>();
  Snapshot(PlanApi source,JSONObject plan,JSONObject state)throws Exception{
   this.source=source;this.state=state;revision=plan.getLong("revision");now=state.getLong("updated")/1000;
   if((plan.has("owner")||plan.has("journey"))&&!source.uid.equals(plan.optString("owner")))throw new SecurityException();
   eligible=plan.getBoolean("eligible");preserve=Boolean.TRUE.equals(plan.opt("preserve"));
   gap=plan.optInt("gap",-1);avoidSteps=plan.optBoolean("avoidSteps");
   reviewedAt=plan.optLong("reviewedAt");
   JSONObject risks=plan.optJSONObject("risks"),versions=plan.optJSONObject("liveVersions");
   JSONArray saved=plan.getJSONArray("saved"),events=state.getJSONArray("events"),mine=state.getJSONArray("mine");
   if(revision<0||now<=0||saved.length()>20||(revision==0&&saved.length()>0))throw new IOException();
   Map<Integer,JSONObject> byId=new LinkedHashMap<>();
   Map<Integer,String> tickets=new HashMap<>();
   Set<Integer> reserved=new HashSet<>();
   for(int i=0;i<events.length();i++){
    JSONObject e=events.getJSONObject(i);
    if(byId.put(e.getInt("id"),e)!=null)throw new IOException();
   }
   for(int i=0;i<mine.length();i++){
    JSONObject t=mine.getJSONObject(i);int id=t.getInt("event_id");
    switch(t.getString("state")){
     case "in":tickets.put(id,"已签到");reserved.add(id);break;
     case "booked":tickets.put(id,"已持票");reserved.add(id);break;
     case "offered":if(t.optLong("expires")>now){tickets.put(id,"候补待确认");reserved.add(id);}break;
     case "waiting":tickets.put(id,"候补中");break;
    }
   }
   for(int i=0;i<saved.length();i++){
    JSONObject row=saved.getJSONObject(i);int id=row.getInt("id");
    if(id<=0||items.containsKey(id)||row.getInt("revision")<=0)throw new IOException();
    items.put(id,new Item(row,byId.get(id),tickets.getOrDefault(id,""),eligible,now));
   }
   JSONArray locks=plan.optJSONArray("lockedIds");
   for(int i=0;locks!=null&&i<locks.length();i++){
    Item item=items.get(locks.getInt(i));
    if(item!=null)item.locked=true;
   }
   // A plan review and the ticket snapshot are separate reads. Discard stale or incomplete results.
   for(Item a:items.values()){
    String key=Integer.toString(a.id);
    JSONArray messages=risks==null?null:risks.optJSONArray(key);
    int expected=a.live==null||!"live".equals(a.live.optString("phase"))?0:a.live.getInt("revision");
    a.reviewed=messages!=null&&messages.length()<=100&&gap>=0&&gap<=120&&plan.opt("avoidSteps") instanceof Boolean&&
      reviewedAt>0&&Math.abs(now-reviewedAt)<=60&&versions!=null&&versions.optInt(key,-1)==expected;
    if(a.reviewed)for(int i=0;i<messages.length();i++){
     Object m=messages.opt(i);
     if(!(m instanceof String)||((String)m).trim().isEmpty()||((String)m).length()>1024){a.reviewed=false;break;}
     a.risks.add((String)m);
    }
    if(!a.reviewed)reviewComplete=false;
   }
   if(!reviewComplete)for(Item a:items.values()){a.reviewed=false;a.risks.clear();}
   for(Item a:items.values()){
    if(a.live==null||!"live".equals(a.live.optString("phase"))||a.live.optLong("ends")<=now)continue;
    for(JSONObject b:byId.values()){
     int other=b.getInt("id");
     if(other==a.id||!"live".equals(b.optString("phase"))||b.optLong("ends")<=now||!overlaps(a.live,b))continue;
     if(reserved.contains(other))a.conflicts.add(tickets.get(other)+" · "+b.getString("title"));
     else if(items.containsKey(other))a.conflicts.add("计划内 · "+b.getString("title"));
    }
   }
   JSONObject journey=plan.optJSONObject("journey");
   boolean stale=plan.optBoolean("journeyExpired");
   for(Item item:items.values())if(item.changed||!item.retainable)stale=true;
   if(journey==null)journeyHint=plan.optBoolean("journeyExpired")?"上次条件已过期，原安排仍保留。":"";
   else if(stale||!eligible||journey.optLong("expires")<=now)journeyHint="上次安排已变化或过期，请重新核对。";
   else journeyHint="网页行程 · "+journey.optString("label")+" · 转场 "+gap+" 分钟。点开下方场次核对安排。";
  }
  String blocked(int id){
   if(!items.containsKey(id))return "请刷新后重新选择场次";
   if(!preserve)return "当前服务无法保证其他场次的原始安排不变，请升级服务后再移除。";
   return "";
  }
 }
 Snapshot remove(Snapshot seen,int id)throws Exception{
  if(seen.source!=this)throw new SecurityException();
  if(!seen.blocked(id).isEmpty())throw new IllegalArgumentException();
  synchronized(api){
   verify();
   StringJoiner ids=new StringJoiner(","),versions=new StringJoiner(",");
   for(Item item:seen.items.values())if(item.id!=id){
    ids.add(Integer.toString(item.id));versions.add(Integer.toString(item.original.getInt("revision")));
   }
   // A single compare-and-swap. Never retry a POST, even if its response was lost.
   JSONObject receipt=api.post(PATH,"expectedOwner",uid,"preserve","1","revision",Long.toString(seen.revision),"ids",ids.toString(),"versions",versions.toString());
   Snapshot fresh=read();
   StringJoiner actual=new StringJoiner(",");
   for(int remaining:fresh.items.keySet()){
    actual.add(Integer.toString(remaining));
    if(!seen.items.containsKey(remaining)||seen.items.get(remaining).locked!=fresh.items.get(remaining).locked)throw new Api.Rejected(409,"保留场次已变化");
    JSONObject before=seen.items.get(remaining).original,after=fresh.items.get(remaining).original;
    for(String key:new String[]{"title","place","starts","ends","revision","phase"})
     if(!String.valueOf(before.get(key)).equals(String.valueOf(after.get(key))))throw new Api.Rejected(409,"保留场次已变化");
   }
   if(receipt.getLong("revision")!=seen.revision+1||fresh.revision!=seen.revision+1||!ids.toString().equals(actual.toString()))
    throw new Api.Rejected(409,"计划已有新版");
   return fresh;
  }
 }
}

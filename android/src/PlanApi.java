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
   return new Snapshot(this,api.get(PATH),api.get("/api/state"));
  }
 }
 static final class Item {
  final JSONObject original,live;
  final int id;
  final String ticket,status;
  final boolean changed,retainable;
  final List<String> conflicts=new ArrayList<>();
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
  final boolean eligible;
  final JSONObject state;
  final Map<Integer,Item> items=new LinkedHashMap<>();
  Snapshot(PlanApi source,JSONObject plan,JSONObject state)throws Exception{
   this.source=source;this.state=state;revision=plan.getLong("revision");now=state.getLong("updated")/1000;
   eligible=plan.getBoolean("eligible");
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
    if(id<=0||items.containsKey(id))throw new IOException();
    items.put(id,new Item(row,byId.get(id),tickets.getOrDefault(id,""),eligible,now));
   }
   for(Item a:items.values()){
    if(a.live==null||!"live".equals(a.live.optString("phase"))||a.live.optLong("ends")<=now)continue;
    for(JSONObject b:byId.values()){
     int other=b.getInt("id");
     if(other==a.id||!"live".equals(b.optString("phase"))||b.optLong("ends")<=now||!overlaps(a.live,b))continue;
     if(reserved.contains(other))a.conflicts.add(tickets.get(other)+" · "+b.getString("title"));
     else if(items.containsKey(other))a.conflicts.add("计划内 · "+b.getString("title"));
    }
   }
  }
  String blocked(int id){
   if(!items.containsKey(id))return "请刷新后重新选择场次";
   for(Item item:items.values())if(item.id!=id){
    if(!eligible)return "暂无资格保留其他场次，请先在网页端核对计划。";
    if(!item.retainable)return "其他场次已开始或不可用，请先处理该场次或在网页端重排。";
   }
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
    ids.add(Integer.toString(item.id));versions.add(Integer.toString(item.live.getInt("revision")));
   }
   // A single compare-and-swap. Never retry a POST, even if its response was lost.
   JSONObject receipt=api.post(PATH,"revision",Long.toString(seen.revision),"ids",ids.toString(),"versions",versions.toString());
   Snapshot fresh=read();
   StringJoiner actual=new StringJoiner(",");
   for(int remaining:fresh.items.keySet())actual.add(Integer.toString(remaining));
   if(receipt.getLong("revision")!=seen.revision+1||fresh.revision!=seen.revision+1||!ids.toString().equals(actual.toString()))
    throw new Api.Rejected(409,"计划已有新版");
   return fresh;
  }
 }
}

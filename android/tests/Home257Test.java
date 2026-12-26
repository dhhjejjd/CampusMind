package app.campusmind.mobile;

import org.json.JSONArray;
import org.json.JSONObject;

public final class Home257Test {
 private static int checks;
 private static void expect(boolean condition){
  if(!condition)throw new AssertionError("home check "+(checks+1));
  checks++;
 }
 private static Today plan(boolean risk,boolean complete,boolean event)throws Exception{
  JSONObject e=new JSONObject().put("id",1).put("title","影像课").put("place","体育馆")
    .put("revision",1).put("starts",5000).put("ends",6000).put("public_catalog",1).put("phase","live");
  JSONArray rows=event?new JSONArray().put(e):new JSONArray();
  JSONObject plan=new JSONObject().put("revision",2).put("eligible",true).put("gap",15)
    .put("saved",rows).put("avoidSteps",true).put("reviewedAt",complete?1000:1)
    .put("liveVersions",new JSONObject().put("1",1))
    .put("risks",new JSONObject().put("1",risk?new JSONArray().put("跨馆路线待核实"):new JSONArray()));
  JSONObject state=new JSONObject().put("events",rows).put("mine",new JSONArray()).put("updated",1000000);
  return new Today(new PlanApi.Snapshot(null,plan,state));
 }
 private static HomeCard choose(Today view,int held,boolean error){
  return HomeCard.choose("one",view.snapshot.state,view,held,error,Long::toString);
 }
 private static PeerApi.Snapshot peer(long now,long... deadlines)throws Exception{
  JSONArray rows=new JSONArray();
  for(int i=0;i<deadlines.length;i++){
   String id=new java.util.UUID(0,i+1).toString();
   rows.put(new JSONObject().put("id",id).put("slot",id).put("topic","boundary")
     .put("state","held").put("starts",3000).put("expires",deadlines[i]).put("mentor",false));
  }
  PeerApi service=new PeerApi(new Api("http://127.0.0.1:1"),"one");
  return service.new Snapshot(new JSONObject().put("now",now).put("bookings",rows)
    .put("slots",new JSONArray()),new JSONArray());
 }
 private static void rounds()throws Exception{
  Today first=plan(false,true,true),previous=plan(false,true,true);
  JSONObject ticket=new JSONObject().put("updated",999500);
  PeerApi.Snapshot empty=peer(1000),active=peer(999,1001,1002);
  // No prior ticket baseline at first launch. Both responses must still have valid times.
  expect(HomeCard.combine(empty,first,null,null,0,0,0).held==0);
  expect(HomeCard.combine(peer(940),first,null,null,0,0,0)==null);
  expect(HomeCard.combine(peer(941),first,null,null,0,59999,999)!=null);
  expect(HomeCard.combine(peer(941),first,null,null,0,59999,1000)==null);
  expect(HomeCard.combine(peer(1002),first,null,null,0,0,0)!=null);
  expect(HomeCard.combine(peer(1003),first,null,null,0,0,0)==null);
  expect(HomeCard.combine(active,first,previous,ticket,998,59999,0).held==2);
  expect(HomeCard.combine(active,first,previous,ticket,998,60000,0)==null);
  expect(HomeCard.combine(active,first,previous,ticket,998,500,501)==null);
  expect(HomeCard.combine(active,first,previous,ticket,1000,100,1)==null);
  expect(HomeCard.combine(null,first,previous,ticket,998,2000,1)==null);
  expect(HomeCard.combine(active,null,previous,ticket,998,2000,1)==null);
  expect(HomeCard.combine(active,first,previous,new JSONObject().put("updated",1000001),998,2000,1)==null);
  Today older=plan(false,true,true);
  older.snapshot.state.put("updated",999999);
  expect(HomeCard.combine(active,older,previous,null,998,2000,1)==null);
  expect(HomeCard.combine(active,first,previous,ticket,998,2000,999).refreshAfterMs==1);
  expect(HomeCard.combine(active,first,previous,ticket,998,2000,1000).held==1);
  expect(HomeCard.combine(active,first,previous,ticket,998,2000,2000).held==0);
  // A held booking can expire after the peer read, before the next endpoint returns.
  expect(HomeCard.combine(peer(999,1000),first,previous,ticket,998,2000,0).held==0);
  expect(HomeCard.combine(peer(1000,999),first,previous,ticket,998,2000,0).held==0);
  expect(HomeCard.combine(empty,first,previous,ticket,998,2000,0).refreshAfterMs==60000);
 }
 private static void priorities()throws Exception{
  Today next=plan(false,true,true),risk=plan(true,true,true),empty=plan(false,true,false);
  expect(HomeCard.brief("周二🌃晚上有课",4).equals("周二🌃…"));
  expect(HomeCard.brief("周二🌃",3).equals("周二🌃"));
  HomeCard first=choose(next,0,false);
  expect(first.action==HomeCard.Action.NEXT);
  expect(first.sameAction(choose(next,0,false)));
  expect(!first.sameAction(choose(risk,0,false)));
  expect(!first.sameAction(choose(next,1,false)));
  expect(first.impact.contains("仅计划 · 未报名")&&first.change.equals("影像课"));
  expect(choose(risk,0,false).action==HomeCard.Action.REVIEW);
  expect(choose(risk,0,false).impact.equals("跨馆路线待核实"));
  expect(choose(risk,1,false).action==HomeCard.Action.PEER);
  expect(choose(empty,-1,false).action==HomeCard.Action.PEER);
  expect(choose(empty,0,false).action==HomeCard.Action.DISCOVER);
  expect(choose(plan(false,false,true),0,false).action==HomeCard.Action.REFRESH);
  expect(choose(next,0,true).action==HomeCard.Action.REFRESH);
  expect(HomeCard.choose("one",new JSONObject(),null,0,false,Long::toString).action==HomeCard.Action.REFRESH);
  JSONObject data=Resume245Test.snapshot();
  expect(HomeCard.choose("one",data,null,2,true,Long::toString).action==HomeCard.Action.REFRESH);
  HomeCard pending=HomeCard.choose("one",data,null,2,false,Long::toString);
  expect(pending.action==HomeCard.Action.TASK&&pending.task.notice==0&&pending.impact.contains("1500"));
  data.getJSONArray("mine").getJSONObject(0).put("state","booked");
  expect(!ResumeTasks.current("one",pending.task,data));
  pending=HomeCard.choose("one",data,null,2,false,Long::toString);
  expect(pending.action==HomeCard.Action.TASK&&pending.task.notice==12&&pending.impact.contains("讲堂群"));
  data.put("moveTasks",new JSONArray());
  expect(!ResumeTasks.current("one",pending.task,data));
  expect(HomeCard.choose("one",data,null,2,false,Long::toString).action==HomeCard.Action.PEER);
  data=Resume245Test.snapshot().put("updated",1500000);
  expect(HomeCard.choose("one",data,null,0,true,Long::toString).action==HomeCard.Action.REFRESH);
 }
 private static JSONObject identity(){
  return new JSONObject().put("role","student").put("user","one").put("effective","one");
 }
 private static void shares()throws Exception{
  Object login=new Object();
  for(String invalid:new String[]{null,""," \n\t　","\u00a0","\u200b","\u200d","一\u0000二","a\u202e","\ud83c","\udf03","问".repeat(501),"问".repeat(499)+"🌃"}){
   expect(!ShareDraft.valid(invalid));
  }
  for(String raw:new String[]{"第一步\r\n第二步","问".repeat(499),"问".repeat(500),"问".repeat(498)+"🌃","🔬\uD83E\uDDD1\u200D\uD83D\uDD2C"}){
   ShareDraft share=new ShareDraft(login,"one",100,raw);
   expect(share.current(login,"one",100));
   share.verify(Home257Test::identity);
   expect(raw.equals(share.take(login,"one",60099)));
   expect(share.take(login,"one",60099)==null);
  }
  for(String failure:new String[]{"user","role","effective","offline","not confirmed","paused in flight"}){
   ShareDraft share=new ShareDraft(login,"one",100,"待核对内容");
   if(!failure.equals("not confirmed")){
    try{
     share.verify(()->{
      if(failure.equals("offline"))throw new java.io.IOException();
      if(failure.equals("paused in flight")){share.clear();return identity();}
      return identity().put(failure,"other");
     });
     expect(failure.equals("paused in flight"));
    }catch(SecurityException denied){expect(!failure.equals("paused in flight"));}
     catch(java.io.IOException failed){expect(failure.equals("offline"));}
   }
   expect(share.take(login,"one",120)==null);
  }
  for(int scenario=0;scenario<5;scenario++){
   ShareDraft share=new ShareDraft(login,"one",100,"待核对内容");
   share.verify(Home257Test::identity);
   if(scenario==0)share.clear();
   expect(share.take(scenario==1?new Object():login,scenario==2?"two":"one",scenario==3?60100:scenario==4?99:100)==null);
   expect(share.take(login,"one",100)==null);
  }
 }
 public static void main(String[] args)throws Exception{
  priorities();shares();rounds();
  System.out.println("PASS "+checks+" Android JVM checks: task choice, expiry, decisions, text and one-time hand-off");
 }
}

package app.campusmind.mobile;

import org.json.*;

/** Synthetic view-state and notice transitions. No Android APIs or devices involved. */
public final class TodayProbe {
 static int assertions;
 static void check(boolean test){assertions++;if(!test)throw new AssertionError(assertions);}
 static JSONObject row(int id,int start)throws Exception{
  return new JSONObject().put("id",id).put("title","场次"+id).put("place","体育馆").put("phase","live")
   .put("revision",1).put("public_catalog",1).put("starts",start).put("ends",start+10);
 }
 static JSONObject ticket(int id,String state,int expiry)throws Exception{
  return new JSONObject().put("event_id",id).put("state",state).put("expires",expiry);
 }
 static Today snapshot(long rev,int server,int report,JSONArray mine,boolean changed,boolean gap,boolean tasks)throws Exception{
  JSONObject plan=new JSONObject().put("eligible",true).put("revision",rev).put("preserve",true)
   .put("gap",15).put("avoidSteps",true).put("reviewedAt",report).put("saved",new JSONArray().put(row(2,120)))
   .put("liveVersions",new JSONObject().put("2",changed?2:1))
   .put("risks",new JSONObject().put("2",gap?new JSONArray().put("跨馆路线待核实"):new JSONArray()));
  JSONObject e=row(2,120);
  if(changed)e.put("revision",2).put("place","讲堂群");
  JSONObject state=new JSONObject().put("events",new JSONArray().put(row(4,80)).put(row(3,120)).put(row(1,110)).put(e))
   .put("mine",mine).put("updated",server*1000L).put("moveTasks",tasks?new JSONArray().put(ticket(2,"",0)):new JSONArray());
  return new Today(new PlanApi.Snapshot(null,plan,state));
 }
 public static void main(String[] args)throws Exception{
  JSONArray empty=new JSONArray(),expired=new JSONArray().put(ticket(1,"offered",100));
  Today plan=snapshot(1,100,100,empty,false,false,false);
  check(plan.next.getInt("id")==2);check(plan.status.equals("仅计划 · 未报名"));check(!plan.needsReview);
  JSONArray clash=new JSONArray().put(ticket(3,"booked",0)).put(ticket(4,"booked",0)).put(ticket(1,"waiting",0));
  Today booked=snapshot(1,100,100,clash,false,false,false);
  check(booked.next.getInt("id")==3);check(booked.status.equals("已持票"));
  check(snapshot(1,100,100,expired,false,false,false).next.getInt("id")==2);
  check(snapshot(1,99,99,expired,false,false,false).status.equals("预留待确认"));
  check(snapshot(1,120,120,empty,false,false,false).next==null);
  check(snapshot(1,100,100,new JSONArray().put(ticket(2,"in",0)),false,false,false).next==null);
  Today stale=snapshot(1,101,40,empty,false,true,false);
  check(stale.needsReview);check(stale.warning().contains("不完整"));check(!stale.warning().contains("路线"));
  Today move=snapshot(2,101,101,empty,true,false,true);
  check(move.needsReview);check(move.warning().contains("改址"));check(move.next.getString("place").equals("讲堂群"));
  Today gap=snapshot(2,102,102,empty,true,true,false);
  check(gap.warning().contains("路线"));check(gap.supersedes(move));check(!move.supersedes(gap));check(!plan.supersedes(gap));
  Today.Rounds rounds=new Today.Rounds();
  check(!rounds.changed(plan));rounds.accept(plan);
  check(rounds.changed(move));rounds.accept(move);check(!rounds.changed(move));
  check(rounds.changed(gap));rounds.accept(gap);check(!rounds.changed(gap));
  rounds.reset();check(!rounds.changed(plan));rounds.accept(plan);
  check(rounds.changed(snapshot(2,102,102,empty,false,false,false)));
  System.out.println("PASS mobile180 "+assertions+" synthetic checks: chronology, ticket priority, changed venue, weak review, snapshot ordering and reminder dedup");
 }
}

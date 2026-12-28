package app.campusmind.mobile;

import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import static java.nio.charset.StandardCharsets.UTF_8;
import org.json.*;

/** Synthetic loopback fixture. No deployed service or credentials are needed. */
public final class Mobile177Probe {
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 static JSONObject event(int id,String place,int version,int start){
  return new JSONObject().put("id",id).put("place",place).put("revision",version).put("starts",start).put("ends",start+3600)
   .put("title","场次"+id).put("public_catalog",1).put("registration_state","open").put("phase","live").put("deadline",start-10).put("capacity",8);
 }
 static JSONObject ticket(String state,long expiry){
  return new JSONObject().put("event_id",1).put("ticket_id",10).put("actionVersion",1).put("revision",4)
   .put("expires",expiry).put("state",state).put("canCancel",true).put("canConfirm","offered".equals(state));
 }
 static JSONObject state(JSONObject ticket){
  return new JSONObject().put("updated",1000000).put("mine",new JSONArray().put(ticket))
   .put("events",new JSONArray().put(event(1,"南教楼",4,900)).put(event(2,"讲堂群",5,4800)).put(event(3,"体育馆",2,9800)))
   .put("moveTasks",new JSONArray().put(new JSONObject().put("event_id",2)));
 }
 static JSONObject plan(boolean removed){
  JSONArray saved=new JSONArray().put(event(1,"南教楼",4,900)).put(event(2,"南教楼",3,4800));
  if(!removed)saved.put(event(3,"体育馆",2,9800));
  return new JSONObject().put("revision",removed?8:7).put("eligible",false).put("saved",saved).put("preserve",true)
    .put("lockedIds",new JSONArray().put(2)).put("gap",15).put("avoidSteps",true).put("reviewedAt",1000)
    .put("liveVersions",new JSONObject().put("1",4).put("2",5).put("3",2))
    .put("risks",new JSONObject().put("1",new JSONArray()).put("2",new JSONArray().put("地点已调整")
     .put("与已接受岗位冲突").put("步行与缓冲不足（约需 24 分钟，间隔 5 分钟） · 场次1")).put("3",new JSONArray()));
 }
 static Map<String,String> parse(String body){
  Map<String,String> f=new LinkedHashMap<>();
  for(String entry:body.split("&")){
   String[] fields=entry.split("=",2);
   check(f.put(fields[0],URLDecoder.decode(fields[1],UTF_8))==null);
  }
  return f;
 }
 public static void main(String[] args)throws Exception{
  JSONObject event=event(1,"南教楼",4,900),booked=ticket("booked",0),offered=ticket("offered",4400);
  for(long sec:new long[]{899,900,1000,4499})check(TicketAction.blocked(event,booked,sec,false).isEmpty());
  for(long sec:new long[]{4500,4501})check(!TicketAction.blocked(event,booked,sec,false).isEmpty());
  for(boolean accept:new boolean[]{true,false}){
   check(TicketAction.blocked(event,offered,4399,accept).isEmpty());
   check(!TicketAction.blocked(event,offered,4400,accept).isEmpty());
  }
  check(!TicketAction.blocked(event,ticket("in",0),1000,false).isEmpty());
  check(!TicketAction.blocked(event,ticket("booked",0).put("actionVersion",0),1000,false).isEmpty());
  check(TicketAction.blocked(event,ticket("booked",0).put("canCancel",false).put("cancelReason","先解散队伍"),1000,false).equals("先解散队伍"));
  check(TicketAction.preflight(event,booked,state(booked),false).isEmpty());
  for(JSONObject stale:new JSONObject[]{ticket("waiting",0),ticket("booked",0).put("ticket_id",11),ticket("booked",0).put("revision",6)})
   check(!TicketAction.preflight(event,booked,state(stale),false).isEmpty());
  JSONObject moved=state(booked);moved.getJSONArray("events").getJSONObject(0).put("place","田径场").put("revision",5);
  check(!TicketAction.preflight(event,booked,moved,false).isEmpty());
  check(!TicketAction.moveNotice(state(booked),event(2,"讲堂群",5,4800)).isEmpty());
  System.out.println("PASS mobile177 ticket start/end and expiry boundaries, checked in, leader, changed ticket, venue and legacy block");
  AtomicInteger writes=new AtomicInteger();
  HttpServer stub=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  stub.createContext("/",x->{
   String path=x.getRequestURI().toString();
   JSONObject reply=new JSONObject();
   int status=200;
   try{
    if("GET".equals(x.getRequestMethod())){
     if(path.equals("/api/auth/me"))reply.put("user","fixture").put("effective","fixture").put("role","student");
     else if(path.equals("/api/state"))reply=state(booked);
     else if(path.equals(PlanApi.PATH+"?review=1"))reply=plan(writes.get()>0);
     else throw new AssertionError();
    }else{
     Map<String,String> body=parse(new String(x.getRequestBody().readAllBytes(),UTF_8));
     if(writes.get()==0){
      check(path.equals(PlanApi.PATH)&&body.equals(Map.of("expectedOwner","fixture","revision","7","ids","1,2","versions","4,3","preserve","1")));
      reply=plan(true);
     }else{
      boolean confirm=writes.get()==2;
      check(path.equals(confirm?"/api/confirm":"/api/cancel"));
      check(body.equals(Map.of("id","1","revision","4","ticketId","10","actionVersion","1","ticketState",confirm?"offered":"booked","expires",confirm?"4400":"0")));
     }
     writes.incrementAndGet();
    }
   }catch(Throwable t){status=500;}
   byte[] raw=reply.toString().getBytes(UTF_8);
   x.sendResponseHeaders(status,raw.length);x.getResponseBody().write(raw);x.close();
  });
  stub.start();
  try{
   Api api=new Api("http://127.0.0.1:"+stub.getAddress().getPort());
   PlanApi service=new PlanApi(api,"fixture");
   PlanApi.Snapshot seen=service.read();
   check(seen.reviewComplete&&seen.gap==15&&seen.avoidSteps&&seen.items.get(2).locked&&seen.items.get(2).risks.size()==3);
   check(seen.blocked(3).isEmpty()&&seen.items.get(2).changed);
   var old=plan(false);old.remove("preserve");old.remove("risks");
   var legacy=new PlanApi.Snapshot(service,old,state(booked));check(!legacy.reviewComplete&&!legacy.blocked(3).isEmpty());
   for(JSONObject stale:new JSONObject[]{plan(false).put("reviewedAt",900),plan(false).put("liveVersions",new JSONObject().put("1",4).put("2",4).put("3",2)),plan(false).put("risks",new JSONObject())}){
    var incomplete=new PlanApi.Snapshot(service,stale,state(booked));
    check(!incomplete.reviewComplete&&!incomplete.items.get(2).reviewed&&incomplete.items.get(2).risks.isEmpty());
   }
   System.out.println("PASS mobile177 review / move / duty / walking notices, stale and incomplete review fallback");
   var fresh=service.remove(seen,3);
   check(fresh.items.get(2).changed&&fresh.items.get(2).locked&&fresh.items.get(2).risks.size()==3&&fresh.items.get(2).original.getInt("revision")==3);
   TicketAction.submit(api,event,booked,false);TicketAction.submit(api,event,offered,true);
   check(writes.get()==3);
   System.out.println("PASS mobile177 preserve original version after move, locked item, expired eligibility, cancel and confirm request fields");
  }finally{stub.stop(0);}
 }
}

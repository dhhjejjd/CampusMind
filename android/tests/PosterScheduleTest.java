package app.campusmind.mobile;

import org.json.*;
import java.util.*;

public class PosterScheduleTest {
 static int checks;
 static void check(boolean ok){if(!ok)throw new AssertionError("Case "+(checks+1));checks++;}
 static JSONObject event(int id,long start,long end)throws Exception{
  return new JSONObject().put("id",id).put("phase","live").put("public_catalog",1)
    .put("title","AI 读书会").put("place","图书馆东馆").put("revision",4).put("starts",start).put("ends",end);
 }
 static List<String> warnings(JSONObject event,String ticket,long expiry,boolean saved,int gap)throws Exception{
  JSONObject plan=new JSONObject().put("revision",1).put("eligible",true).put("gap",gap)
    .put("saved",saved?new JSONArray().put(event):new JSONArray());
  JSONObject target=event(1,2000,4000);
  JSONObject state=new JSONObject().put("updated",1000000L)
    .put("events",new JSONArray().put(event).put(target))
    .put("mine",new JSONArray().put(new JSONObject().put("event_id",event.getInt("id"))
        .put("state",ticket).put("expires",expiry)));
  return ScheduleCheck.warnings(new PlanApi.Snapshot(null,plan,state),target);
 }
 public static void main(String[] args)throws Exception{
  JSONObject early=event(1,2000,3000),late=event(2,3500,4200);
  JSONArray events=new JSONArray().put(late).put(early).put(event(3,1200,1800).put("phase","cancelled"))
    .put(event(4,1200,2000).put("public_catalog",0)).put(event(5,800,1000)).put(event(6,1200,1400).put("revision",0));
  List<JSONObject> options=PosterMatch.matches(events,1000,"欢迎参加Ａｉ · 读 书 会！");
  check(options.size()==2&&options.get(0)==early&&options.get(1)==late);
  check(PosterMatch.matches(events,1000,"读书").size()==2);
  check(PosterMatch.matches(events,1000,"图书馆东馆").isEmpty());
  check(PosterMatch.matches(events,1000,"书").isEmpty());
  check(PosterMatch.matches(events,1000,"读书".repeat(251)).isEmpty());
  check(ScheduleCheck.unchanged(early,event(1,2000,3000),1000));
  check(!ScheduleCheck.unchanged(early,event(1,2000,3000).put("place","南教楼"),1000));
  check(!ScheduleCheck.unchanged(early,event(1,2000,3000).put("revision",5),1000));
  check(!ScheduleCheck.unchanged(early,early,3000));
  check(!ScheduleCheck.unchanged(early,null,1000));
  check(warnings(late,"booked",0,false,0).size()==1);
  check(warnings(late,"waiting",0,false,0).isEmpty());
  check(warnings(late,"offered",1000,false,0).isEmpty());
  check(warnings(late,"offered",1001,false,0).size()==1);
  check(warnings(late,"waiting",0,true,0).size()==1);
  check(warnings(event(2,2100,2200),"in",0,true,0).size()==1);
  check(warnings(event(2,4000,5000),"booked",0,false,0).isEmpty());
  check(warnings(event(2,4000,5000),"booked",0,false,5).get(0).startsWith("间隔不足"));
  check(warnings(event(2,4300,5000),"booked",0,false,5).isEmpty());
  check(warnings(event(2,1400,1701),"booked",0,false,5).size()==1);
  check(warnings(event(2,1800,2600).put("phase","cancelled"),"booked",0,false,5).isEmpty());
  System.out.println("PASS poster and schedule checks: "+checks);
 }
}

package app.campusmind.mobile;

import java.util.*;
import org.json.*;

/** Read-only checks against a server-timed plan and ticket snapshot. */
final class ScheduleCheck {
 static boolean visible(JSONObject e,long now){
  return e!=null && now>0 && e.optInt("id")>0 && e.optLong("revision")>0 &&
    "live".equals(e.optString("phase")) && e.optInt("public_catalog")==1 &&
    e.optLong("starts")>0 && e.optLong("ends")>Math.max(now,e.optLong("starts"));
 }
 static boolean unchanged(JSONObject before,JSONObject after,long now){
  return visible(before,now)&&visible(after,now)&&before.optInt("id")==after.optInt("id")&&
   before.optLong("revision")==after.optLong("revision")&&before.optLong("starts")==after.optLong("starts")&&
   before.optLong("ends")==after.optLong("ends")&&before.optString("place").equals(after.optString("place"))&&
   before.optString("title").equals(after.optString("title"));
 }
 static List<String> warnings(PlanApi.Snapshot s,JSONObject candidate){
  List<String> warnings=new ArrayList<>();
  JSONArray events=s.state.optJSONArray("events");
  int id=candidate.optInt("id");
  if(s.items.containsKey(id))warnings.add("已在我的计划中");
  for(int i=0;i<events.length();i++){
   JSONObject e=events.optJSONObject(i);
   int other=e.optInt("id");
   if(id==other||!"live".equals(e.optString("phase"))||e.optLong("ends")<=s.now)continue;
   JSONObject ticket=TicketAction.find(s.state,"mine","event_id",other);
   String state=ticket==null?"":ticket.optString("state");
   boolean reserved="booked".equals(state)||"in".equals(state)||("offered".equals(state)&&ticket.optLong("expires")>s.now);
   if(!reserved&&!s.items.containsKey(other))continue;
   String source=(reserved?"票夹":"计划")+" · "+e.optString("title");
   if(PlanApi.overlaps(candidate,e))warnings.add("时间冲突 · "+source);
   else if(s.gap>0&&s.gap<=120){
    long seconds=Math.max(candidate.optLong("starts")-e.optLong("ends"),e.optLong("starts")-candidate.optLong("ends"));
    if(seconds<s.gap*60L)warnings.add("间隔不足 "+s.gap+" 分钟 · "+source);
   }
  }
  return warnings;
 }
}

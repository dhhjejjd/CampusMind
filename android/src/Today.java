package app.campusmind.mobile;

import java.util.*;
import org.json.*;

/** Pure projection of one verified student's latest read. No local calendar or device clock. */
final class Today {
 final PlanApi.Snapshot snapshot;
 final JSONObject next;
 final String status;
 final Set<String> alerts;
 final Map<Integer,String> warnings;
 final boolean needsReview;
 private static int priority(String status){
  return "已持票".equals(status)?0:"预留待确认".equals(status)?1:2;
 }
 Today(PlanApi.Snapshot s) throws Exception {
  snapshot=s;
  Map<Integer,String> risks=new LinkedHashMap<>();
  Set<String> keys=new HashSet<>();
  JSONArray events=s.state.getJSONArray("events");
  for(PlanApi.Item item:s.items.values()){
   String hint="";
   if(item.changed)hint=item.live==null?"原计划场次已不可见":"已保存的场次有更新";
   if(!item.risks.isEmpty())hint=String.join(" · ",item.risks);
   else if(!item.conflicts.isEmpty())hint="时间冲突 · "+String.join("、",item.conflicts);
   if(!hint.isEmpty()){
    risks.put(item.id,hint);
    if(item.live==null||item.live.optLong("ends")>s.now)
     keys.add(item.id+"@"+item.display().optLong("revision")+"@"+hint);
   }
  }
  JSONObject best=null;
  String label="";
  for(int i=0;i<events.length();i++){
   JSONObject e=events.getJSONObject(i);
   int id=e.getInt("id");
   if(!"live".equals(e.optString("phase"))||e.getLong("ends")<=s.now)continue;
   JSONObject t=TicketAction.find(s.state,"mine","event_id",id);
   boolean moving=!TicketAction.moveNotice(s.state,e).isEmpty();
   if(moving){
    risks.put(id,"改址待回执 · 请打开场次核对新场地");
    keys.add(id+"@"+e.optLong("revision")+"@move");
   }
   String kind;
   if(t!=null){
    if("booked".equals(t.optString("state")))kind="已持票";
    else if("offered".equals(t.optString("state"))&&t.optLong("expires")>s.now)kind="预留待确认";
    else continue; // Waiting, checked in and expired offers are not departures.
   }else if(s.items.containsKey(id)&&e.optInt("public_catalog",0)==1&&e.optLong("starts")>s.now)kind="仅计划 · 未报名";
   else continue;
   if(best==null||e.getLong("starts")<best.getLong("starts")||
     (e.getLong("starts")==best.getLong("starts")&&priority(kind)<priority(label))){
    best=e;label=kind;
   }
  }
  next=best;status=label;
  alerts=Collections.unmodifiableSet(keys);
  warnings=Collections.unmodifiableMap(risks);
  needsReview=!s.reviewComplete||!risks.isEmpty();
 }
 String warning(){
  if(next!=null&&warnings.containsKey(next.optInt("id")))return warnings.get(next.optInt("id"));
  if(!warnings.isEmpty())return "另有安排待核对 · "+warnings.values().iterator().next();
  if(!snapshot.reviewComplete)return "通勤与改址数据不完整，请重新同步。";
  return "";
 }
 /** The timestamp guards responses from different screens. Server revision dominates. */
 boolean supersedes(Today previous){
  return previous==null||snapshot.revision>previous.snapshot.revision||
   (snapshot.revision==previous.snapshot.revision&&
     snapshot.state.optLong("updated")>=previous.snapshot.state.optLong("updated"));
 }
 static final class Rounds {
  private long revision=-1;
  private Set<String> sent=new HashSet<>();
  boolean changed(Today view){
   return revision>=0&&view.snapshot.revision>revision||
      (!view.alerts.isEmpty()&&!sent.containsAll(view.alerts));
  }
  void accept(Today view){
   revision=view.snapshot.revision;
   sent=view.alerts;
  }
  void reset(){revision=-1;sent=new HashSet<>();}
 }
}

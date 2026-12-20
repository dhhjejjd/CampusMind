package app.campusmind.mobile;

import java.util.List;
import java.util.function.LongFunction;
import org.json.JSONObject;

/** A single read-only entry point. Confirmations remain on the relevant detail page. */
final class HomeCard {
 enum Action { TASK, PEER, REVIEW, NEXT, REFRESH, DISCOVER }
 final Action action;
 final String change,impact,label;
 final ResumeTasks.Task task;

 private HomeCard(Action action,String change,String impact,String label,ResumeTasks.Task task){
  this.action=action;this.change=change;this.impact=impact;this.label=label;this.task=task;
 }

 boolean sameAction(HomeCard next){
  return next!=null&&action==next.action&&change.equals(next.change)&&impact.equals(next.impact)&&
   (task==null?next.task==null:task.same(next.task));
 }
 // The peer service reports database seconds. Ticket state reports server milliseconds.
 // Accept one client refresh only when both reads are current, never a mixture of rounds.
 static final long REFRESH_MS=60_000;
 static final class Round {
  final int held;
  final long refreshAfterMs;
  Round(int held,long delay){this.held=held;refreshAfterMs=delay;}
 }
 static Round combine(PeerApi.Snapshot peer,Today incoming,Today previous,JSONObject tickets,
                      long previousPeerTime,long elapsedMs,long dispatchMs){
  if(peer==null||peer.now<=0||peer.now>253402299899L||peer.now<previousPeerTime||
     incoming==null||!incoming.supersedes(previous)||elapsedMs<0||elapsedMs>=REFRESH_MS||
     dispatchMs<0||dispatchMs>elapsedMs)return null;
  long updated=incoming.snapshot.state.optLong("updated");
  if(updated<=0||updated>253402299899999L||
     previous!=null&&updated<previous.snapshot.state.optLong("updated")||
     tickets!=null&&updated<tickets.optLong("updated"))return null;
  long peerMs=peer.now*1000L;
  // At most two seconds of clock skew in the reverse direction.
  if(peerMs-updated>2000||updated-peerMs+dispatchMs>=REFRESH_MS)return null;
  long checkedAt=Math.max(peerMs,updated)+dispatchMs;
  int holds=0;
  long delay=REFRESH_MS;
  for(PeerApi.Booking b:peer.bookings.values()){
   long remaining=b.expires*1000L-checkedAt;
   if(!b.mentor&&"held".equals(b.state)&&remaining>0){
    holds++;
    delay=Math.min(delay,remaining);
   }
  }
  // Expired bookings are history. A valid empty result must clear the previous count.
  return new Round(holds,delay);
 }
 static String brief(String text,int limit){
  if(text.codePointCount(0,text.length())<=limit)return text;
  return text.substring(0,text.offsetByCodePoints(0,limit-1))+"…";
 }

 static HomeCard choose(String owner,JSONObject data,Today today,int held,boolean failed,LongFunction<String> time){
  if(failed)return new HomeCard(Action.REFRESH,"行程未更新","暂时无法核实待办和下一场安排。","重新同步",null);
  List<ResumeTasks.Task> pending=ResumeTasks.pending(owner,data);
  if(!pending.isEmpty()){
   ResumeTasks.Task row=pending.get(0);
   boolean moved=row.notice>0;
   String headline=moved?"地点已调整":"候补已轮到你";
   String effect=moved?"改至"+row.place+" · "+row.title:"保留至"+time.apply(row.due())+" · "+row.title;
   return new HomeCard(Action.TASK,headline,effect,moved?"核对新地点":"核对候补席位",row);
  }
  if(held>0)return new HomeCard(Action.PEER,"互助预约待确认","有 "+held+" 个短讲时段，请在保留期内核对。","核对预约",null);
  if(today==null)return new HomeCard(Action.REFRESH,"正在核对行程","同步后可查看下一场安排。","重新同步",null);
  if(!today.snapshot.reviewComplete)return new HomeCard(Action.REFRESH,"还有变化待核实",
   "通勤或地点信息不完整。","重新同步",null);
  String warning=today.warning();
  if(!warning.isEmpty())return new HomeCard(Action.REVIEW,"计划需要核对",warning,"检查我的计划",null);
  if(today.next!=null){
   JSONObject e=today.next;
   String when=e.optLong("starts")<=today.snapshot.now?"进行中":time.apply(e.optLong("starts"));
   return new HomeCard(Action.NEXT,e.optString("title"),when+" · "+e.optString("place")+" · "+today.status,"核对场次与地点",null);
  }
  if(held<0)return new HomeCard(Action.PEER,"预约暂未同步","无法确认是否有互助预约需要处理。","核对预约",null);
  return new HomeCard(Action.DISCOVER,"暂时没有下一场","可以挑选一场感兴趣的活动。","发现活动",null);
 }
}

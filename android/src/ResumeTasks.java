package app.campusmind.mobile;

import java.io.IOException;
import java.util.*;
import org.json.*;

/**
 * Project only authoritative tickets, notices and events. Resuming after app death requires a
 * new sign-in. No local copy of a schedule, conversation or pending mutation is necessary.
 */
final class ResumeTasks {
 static final class Task {
  final String owner,title,place,directions,status,batch;
  final int id;
  final long notice,ticket,revision,expires,starts,ends;
  Task(String owner,JSONObject e,JSONObject t,JSONObject move){
   this.owner=owner;
   title=e.optString("title");place=e.optString("place");
   status=t.optString("state");id=e.optInt("id");
   ticket=t.optLong("ticket_id");revision=e.optLong("revision");
   expires=t.optLong("expires");starts=e.optLong("starts");ends=e.optLong("ends");
   notice=move==null?0:move.optLong("notice");
   batch=move==null?"":move.optString("batch","");
   directions=move==null?"":move.optString("directions","");
  }
  long due(){return notice==0?Math.min(expires,ends):ends;}
  boolean same(Task other){
   return other!=null&&owner.equals(other.owner)&&id==other.id&&ticket==other.ticket&&
     revision==other.revision&&notice==other.notice&&expires==other.expires&&status.equals(other.status)&&
     starts==other.starts&&ends==other.ends&&title.equals(other.title)&&place.equals(other.place)&&
     directions.equals(other.directions)&&batch.equals(other.batch);
  }
  String label(){return notice>0?"确认新地点":"核对候补席位";}
 }
 static JSONObject read(Api api,String uid)throws Exception {
  synchronized(api){
   validate(api.get("/api/auth/me"),uid);
   JSONObject data=api.get("/api/state");
   if(data.optLong("updated")<=0||data.optJSONArray("events")==null||data.optJSONArray("mine")==null||
      data.optJSONArray("moveTasks")==null)throw new IOException();
   return data;
  }
 }
 static void validate(JSONObject user,String uid){
  if(uid==null||uid.isEmpty()||!"student".equals(user.optString("role"))||
    !uid.equals(user.optString("user"))||!uid.equals(user.optString("effective")))throw new SecurityException();
 }
 static List<Task> pending(String uid,JSONObject data){
  List<Task> tasks=new ArrayList<>();
  long now=data.optLong("updated")/1000;
  JSONArray mine=data.optJSONArray("mine");
  if(now<=0||mine==null||uid==null||uid.isEmpty())return tasks;
  for(int i=0;i<mine.length();i++){
   JSONObject t=mine.optJSONObject(i);
   if(t==null||t.optLong("ticket_id")<=0||t.optLong("revision")<=0)continue;
   int id=t.optInt("event_id");
   JSONObject e=TicketAction.find(data,"events","id",id);
   if(id<=0||e==null||!"live".equals(e.optString("phase"))||e.optLong("ends")<=now||
      e.optLong("starts")<=0||e.optLong("starts")>=e.optLong("ends")||
      e.optLong("revision")!=t.optLong("revision")||e.optString("title","").isEmpty()||
      e.optString("place","").isEmpty())continue;
   String status=t.optString("state");
   if(!Arrays.asList("booked","waiting","offered").contains(status))continue;
   if("offered".equals(status)){
    if(t.optLong("expires")<=now)continue;
    if(TicketAction.blocked(e,t,now,true).isEmpty())tasks.add(new Task(uid,e,t,null));
   }
   JSONObject move=TicketAction.find(data,"moveTasks","event_id",id);
   if(move!=null&&TicketAction.sameMove(data,data,e)){
    if(data.has("moveReceipts")&&(move.optString("batch","").isEmpty()||
       move.optLong("ticket_id")!=t.optLong("ticket_id")||move.optLong("revision")!=e.optLong("revision")))continue;
    tasks.add(new Task(uid,e,t,move));
   }
  }
  tasks.sort(Comparator.comparingLong(Task::due).thenComparingInt(t->t.id));
  return tasks;
 }
 static boolean current(String uid,Task expected,JSONObject data){
  if(expected==null)return false;
  for(Task task:pending(uid,data))if(expected.same(task))return true;
  return false;
 }
 static String label(String choice){
  switch(choice){
   case "ack": return "确认新地点";
   case "decline": return "无法到场，拒绝替代";
   case "help": return "仍需协助";
   default: return "";
  }
 }
 static String receiptLabel(JSONObject state,JSONObject event){
  int id=event.optInt("id");
  if(id<=0||TicketAction.find(state,"moveTasks","event_id",id)!=null)return "";
  JSONObject saved=TicketAction.find(state,"moveReceipts","event_id",id);
  JSONObject ticket=TicketAction.find(state,"mine","event_id",id);
  if(saved==null||ticket==null||saved.optLong("notice")<=0||saved.optString("batch").isEmpty()||
     ticket.optLong("ticket_id")<=0||saved.optLong("ticket_id")!=ticket.optLong("ticket_id")||
     event.optLong("revision")<=0||saved.optLong("revision")!=event.optLong("revision")||
     ticket.optLong("revision")!=event.optLong("revision")||
     !saved.optString("place").equals(event.optString("place")))return "";
  String answer=label(saved.optString("choice"));
  return answer.isEmpty()?"":"换场已答复 · "+answer;
 }
 static String reply(JSONObject state,Task task){
  JSONObject saved=TicketAction.find(state,"moveReceipts","event_id",task.id);
  if(saved==null||!saved.optString("batch").equals(task.batch)||saved.optLong("ticket_id")!=task.ticket||
     saved.optLong("revision")!=task.revision||saved.optLong("notice")!=task.notice)return "";
  return saved.optString("choice","");
 }
 static JSONObject answer(Api api,Task task,String choice,java.util.function.BooleanSupplier current)throws Exception{
  if(task==null||task.batch.isEmpty()||label(choice).isEmpty())throw new IOException();
  synchronized(api){
   JSONObject fresh=read(api,task.owner);
   if(!current(task.owner,task,fresh))return fresh;
   try{
    api.postForm("/api/ack",current,"id",String.valueOf(task.id),"notice",String.valueOf(task.notice),
      "batch",task.batch,"revision",String.valueOf(task.revision),"ticket_id",String.valueOf(task.ticket),
      "choice",choice);
   }catch(SecurityException denied){throw denied;}
   catch(IOException unknown){/* Resolve an uncertain write by reading once, never resubmitting. */}
   if(!current.getAsBoolean())throw new java.io.InterruptedIOException();
   return read(api,task.owner);
  }
 }
 static Task move(String uid,JSONObject data,int event){
  for(Task task:pending(uid,data))if(task.id==event&&task.notice>0)return task;
  return null;
 }
}

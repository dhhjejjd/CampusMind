package app.campusmind.mobile;

import org.json.JSONArray;
import org.json.JSONObject;

public final class Move234Test {
 static JSONObject state() {
  var event=new JSONObject().put("id",2).put("phase","live").put("revision",9)
    .put("starts",1000).put("place","体育馆").put("title","训练");
  var move=new JSONObject(event.toString()).put("event_id",2).put("notice",1234).put("directions","南门");
  return new JSONObject().append("events",event).append("moveTasks",move);
 }
 static void verify(boolean check){if(!check)throw new AssertionError();}
 public static void main(String[] args){
  var initial=state();
  var event=initial.getJSONArray("events").getJSONObject(0);
  verify(TicketAction.sameMove(initial,state(),event));
  for(String key:new String[]{"event_id","directions","notice","starts","place","title"}){
   var stale=state();
   stale.getJSONArray("moveTasks").getJSONObject(0).put(key,"different");
   verify(!TicketAction.sameMove(initial,stale,event));
  }
  var changed=state();
  changed.getJSONArray("events").getJSONObject(0).put("revision",10);
  verify(!TicketAction.sameMove(initial,changed,event));
  var read=state().put("moveTasks",new JSONArray());
  verify(!TicketAction.sameMove(initial,read,event));
  verify(!TicketAction.acknowledged(read,2,1234));
  var row=new JSONObject().put("event_id",2).put("id",1234).put("ack",0);
  read.append("notices",row);
  verify(!TicketAction.acknowledged(read,2,1234));
  row.put("ack",1);
  verify(TicketAction.acknowledged(read,2,1234));
  verify(!TicketAction.acknowledged(read,2,1235));
  verify(!TicketAction.acknowledged(read,3,1234));
  row.put("ack",true);
  verify(TicketAction.acknowledged(read,2,1234));
  read.put("moveTasks",state().getJSONArray("moveTasks"));
  verify(!TicketAction.acknowledged(read,2,1234));
  System.out.println("PASS 234 stale venue, concurrent web reply, missing or unrelated receipts, changed revision");
 }
}

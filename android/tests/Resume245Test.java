package app.campusmind.mobile;
import org.json.*;
import java.nio.file.*;

public final class Resume245Test {
 static void expect(boolean value){if(!value)throw new AssertionError();}
 static JSONObject snapshot(){
  JSONObject event=new JSONObject().put("id",3).put("revision",2).put("title","课").put("phase","live")
   .put("starts",2000).put("ends",3000).put("place","讲堂群");
  JSONObject ticket=new JSONObject().put("ticket_id",9).put("event_id",3).put("state","offered")
   .put("revision",2).put("expires",1500).put("actionVersion",1).put("canConfirm",true);
  return new JSONObject().put("updated",1000000).append("events",event).append("mine",ticket)
   .append("moveTasks",new JSONObject(event.toString()).put("event_id",3).put("notice",12));
 }
 public static void main(String[] args)throws Exception{
  String user="s001";
  var queue=ResumeTasks.pending(user,snapshot());
  expect(queue.size()==2&&queue.get(0).notice==0&&queue.get(1).notice==12);
  for(ResumeTasks.Task old:queue){
   expect(ResumeTasks.current(user,old,snapshot()));
   expect(!ResumeTasks.current("s002",old,snapshot()));
   expect(!ResumeTasks.current(user,old,snapshot().put("updated",1500000)));
   expect(!ResumeTasks.current(user,old,snapshot().put("mine",new JSONArray())));
   JSONObject newer=snapshot();
   newer.getJSONArray("mine").getJSONObject(0).put("ticket_id",13);
   expect(!ResumeTasks.current(user,old,newer));
   newer=snapshot();
   newer.getJSONArray("events").getJSONObject(0).put("revision",3);
   expect(!ResumeTasks.current(user,old,newer));
  }
  expect(!ResumeTasks.current(user,queue.get(1),snapshot().put("moveTasks",new JSONArray())));
  for(String key:new String[]{"user","effective","role"}){
   try{
    ResumeTasks.validate(new JSONObject().put("role","student").put("user",user).put("effective",user).put(key,"other"),user);
    throw new AssertionError();
   }catch(SecurityException expected){}
  }
  System.out.println("PASS owner, role, changed ticket, expired offer, stale revision and removed notice");
  if(args.length==0)return;
  int port=Integer.parseInt(args[0]);
  Path file=Path.of(args[1]);
  expect(port>1024&&port<65536&&file.getParent().getFileName().toString().startsWith("cm175-")&&
   file.getFileName().toString().equals("private-accounts.json"));
  String base="http://127.0.0.1:"+port;
  var fixture=new JSONObject(Files.readString(file).replace("\ufeff",""));
  Api phone=new Api(base);
  phone.login(user,fixture.getString(user));
  JSONObject data=ResumeTasks.read(phone,user);
  expect("本机集成".equals(data.optString("mode")));
  var opened=ResumeTasks.move(user,data,3);
  expect(opened!=null);
  try{ResumeTasks.read(phone,"s003");throw new AssertionError();}catch(SecurityException expected){}
  phone.post("/api/auth/logout");
  Api resumed=new Api(base);
  resumed.login(user,fixture.getString(user));
  expect(ResumeTasks.current(user,opened,ResumeTasks.read(resumed,user)));
  Api other=new Api(base);
  other.login("s003",fixture.getString("s003"));
  expect(!ResumeTasks.current("s003",opened,ResumeTasks.read(other,"s003")));
  Api web=new Api(base);
  web.login(user,fixture.getString(user));
  web.post("/api/ack","id","3","notice",Long.toString(opened.notice));
  JSONObject fresh=ResumeTasks.read(resumed,user);
  expect(!ResumeTasks.current(user,opened,fresh));
  expect(TicketAction.acknowledged(fresh,3,opened.notice));
  ReviewLogin second=new ReviewLogin(new Api(base),"s002");
  second.load(fixture.getString("s002"));
  var pending=ResumeTasks.move("s002",second.state,3);
  expect(pending!=null&&pending.batch.equals(opened.batch)&&pending.notice!=opened.notice);
  JSONObject confirmed=ResumeTasks.answer(second.api,pending,"ack",()->true);
  expect("ack".equals(ResumeTasks.reply(confirmed,pending)));
  expect(ResumeTasks.move("s002",confirmed,3)==null);
  expect("booked".equals(TicketAction.find(confirmed,"mine","event_id",3).optString("state")));
  expect(!ResumeTasks.current("s002",pending,ResumeTasks.read(second.api,"s002")));
  expect(TicketAction.acknowledged(ResumeTasks.read(resumed,user),3,opened.notice));
  System.out.println("PASS Android review session sent a scoped move receipt, retained booking and preserved the first student's receipt");
  for(Api a:new Api[]{web,other,resumed,second.api})a.post("/api/auth/logout");
  System.out.println("PASS real API sessions: reopen, account switch, peer acknowledgement invalidates old task, readback");
 }
}

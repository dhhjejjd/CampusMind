package app.campusmind.mobile;
import org.json.*;
import java.nio.file.*;
import java.net.HttpURLConnection;
import java.net.URI;
import java.io.IOException;
import java.security.KeyStore;
import java.util.concurrent.atomic.AtomicInteger;
import com.sun.net.httpserver.HttpExchange;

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
  JSONObject answered=snapshot();
  JSONObject event=answered.getJSONArray("events").getJSONObject(0);
  JSONObject saved=answered.getJSONArray("moveTasks").getJSONObject(0).put("batch","fixture").put("ticket_id",9);
  answered.append("moveReceipts",saved);
  expect(ResumeTasks.receiptLabel(answered,event).isEmpty());
  answered.put("moveTasks",new JSONArray());
  for(String choice:new String[]{"ack","decline","help"}){
   saved.put("choice",choice);
   expect(ResumeTasks.receiptLabel(answered,event).equals("换场已答复 · "+ResumeTasks.label(choice)));
  }
  saved.put("ticket_id",13);
  expect(ResumeTasks.receiptLabel(answered,event).isEmpty());
  saved.put("ticket_id",9).put("revision",3);
  expect(ResumeTasks.receiptLabel(answered,event).isEmpty());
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
  if(args.length==3&&"--https".equals(args[2]))reviewOverHttps(base,fixture,opened);
  else confirmSecond(base,fixture,opened).post("/api/auth/logout");
  expect(TicketAction.acknowledged(ResumeTasks.read(resumed,user),3,opened.notice));
  for(Api a:new Api[]{web,other,resumed})a.post("/api/auth/logout");
  System.out.println("PASS real API sessions: reopen, account switch, peer acknowledgement invalidates old task, readback");
 }
 static Api confirmSecond(String base,JSONObject fixture,ResumeTasks.Task opened)throws Exception{
  ReviewLogin second=new ReviewLogin(new Api(base),"s002");
  second.load(fixture.getString("s002"));
  var pending=ResumeTasks.move("s002",second.state,3);
  expect(pending!=null&&pending.batch.equals(opened.batch)&&pending.notice!=opened.notice);
  JSONObject confirmed=ResumeTasks.answer(second.api,pending,"ack",()->true);
  expect("ack".equals(ResumeTasks.reply(confirmed,pending)));
  JSONObject event=TicketAction.find(confirmed,"events","id",3);
  expect("换场已答复 · 确认新地点".equals(ResumeTasks.receiptLabel(confirmed,event)));
  expect(ResumeTasks.move("s002",confirmed,3)==null);
  expect("booked".equals(TicketAction.find(confirmed,"mine","event_id",3).optString("state")));
  expect(!ResumeTasks.current("s002",pending,ResumeTasks.read(second.api,"s002")));
  System.out.println("PASS Android review session sent a scoped move receipt, retained booking and preserved the first student's receipt");
  return second.api;
 }
 static void reviewOverHttps(String base,JSONObject fixture,ResumeTasks.Task opened)throws Exception{
  KeyStore trust=KeyStore.getInstance("PKCS12");
  trust.load(null,null);
  AtomicInteger writes=new AtomicInteger();
  try(var node=new PortableOriginTest.Node("review.campus.test",trust,System.getenv("FIXTURE_PASS").toCharArray(),
      exchange->forward(exchange,base,writes))){
   PortableOriginTest.trustFixture(trust);
   String origin=ReviewLogin.origin(new java.io.ByteArrayInputStream(node.origin.getBytes(java.nio.charset.StandardCharsets.US_ASCII)));
   Probe.review(origin,"s002",fixture.getString("s002"));
   Api api=confirmSecond(origin,fixture,opened);
   api.post("/api/auth/logout");
   expect(writes.get()==1);
   System.out.println("PASS HTTPS review login and receipt recovery after a lost response, exactly one write");
  }
 }
 // Forward only the review API to this run's loopback fixture, then simulate a lost reply.
 static void forward(HttpExchange exchange,String base,AtomicInteger writes)throws IOException{
  String path=exchange.getRequestURI().getPath();
  boolean post="POST".equals(exchange.getRequestMethod());
  if(!(post?java.util.Set.of("/api/auth/login","/api/ack","/api/auth/logout"):
      java.util.Set.of("/api/auth/me","/api/state","/api/board")).contains(path)){
   exchange.sendResponseHeaders(404,-1);
   exchange.close();
   return;
  }
  HttpURLConnection upstream=(HttpURLConnection)URI.create(base+path).toURL().openConnection();
  try{
   upstream.setInstanceFollowRedirects(false);
   upstream.setConnectTimeout(5000);
   upstream.setReadTimeout(10000);
   String token=exchange.getRequestHeaders().getFirst("Authorization");
   if(token!=null)upstream.setRequestProperty("Authorization",token);
   if(post){
    upstream.setRequestMethod("POST");
    upstream.setDoOutput(true);
    upstream.setRequestProperty("Content-Type","application/x-www-form-urlencoded;charset=UTF-8");
    try(var out=upstream.getOutputStream()){exchange.getRequestBody().transferTo(out);}
   }
   int status=upstream.getResponseCode();
   if(status!=200){exchange.sendResponseHeaders(status,-1);return;}
   byte[] body;
   try(var in=upstream.getInputStream()){body=in.readAllBytes();}
   if("/api/ack".equals(path)&&writes.incrementAndGet()==1){
    exchange.sendResponseHeaders(503,-1);
    return;
   }
   exchange.getResponseHeaders().set("Content-Type","application/json; charset=utf-8");
   exchange.sendResponseHeaders(200,body.length);
   exchange.getResponseBody().write(body);
  }finally{upstream.disconnect();exchange.close();}
 }
}

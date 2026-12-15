package app.campusmind.mobile;

import java.nio.file.*;
import java.nio.ByteBuffer;
import java.util.concurrent.*;
import org.json.*;

public class AttendanceProbe {
 static void check(boolean b){if(!b)throw new AssertionError();}
 interface Test {void run()throws Exception;}
 static void denied(Test t)throws Exception{
  try{t.run();throw new AssertionError("unexpected acceptance");}
  catch(Api.Rejected x){check(x.status==400||x.status==409);}
  catch(SecurityException ok){}
 }
 static void cfg(GateProtocol host,String mode,long start)throws Exception{
  JSONObject r=host.status();
  host.api.post("/api/attendance/configure","id",host.event,"mode",mode,"register","0","entrance","North",
    "revision",Long.toString(r.getLong("revision")),"show",Long.toString(start),"start",Long.toString(start),"stop",Long.toString(start+240));
 }
 static String roundTrip(JSONObject q){
  String value=q.optString("code");
  var m=QrCodec.encode(value);
  int w=m.getWidth(),h=m.getHeight();
  byte[] frame=new byte[w*h];
  for(int y=0;y<h;y++)for(int x=0;x<w;x++)frame[y*w+x]=(byte)(m.get(x,y)?0:255);
  String result=QrCodec.decode(ByteBuffer.wrap(frame),w,h,w);
  check(value.equals(result)&&GateProtocol.validCode(result));return result;
 }
 static JSONObject ticket(Api api,int id)throws Exception{
  for(Object item:api.get("/api/state").getJSONArray("mine")){
   JSONObject t=(JSONObject)item;if(t.optInt("event_id")==id)return t;
  }
  throw new AssertionError("missing state");
 }
 static void booking(String a,String b,Api club,Api one,Api two)throws Exception{
  long start=System.currentTimeMillis()/1000+5*86400;
  JSONObject made=club.post("/api/create","title","原生端候补验证","place","南教楼","capacity","1","starts",""+start,"ends",""+(start+3600),"deadline",""+(start-120),"offer_seconds","600");
  int id=made.getInt("id");String e=""+id;
  club.post("/api/submit","id",e,"revision","1");
  Api admin=as("admin",b,id).api;
  int rev=0;
  for(Object item:admin.get("/api/state").getJSONArray("events")){
   JSONObject row=(JSONObject)item;if(row.getInt("id")==id)rev=row.getInt("revision");
  }
  check(rev>0);
  admin.post("/api/approve","id",e,"revision",""+rev);
  one.post("/api/join","id",e);
  two.post("/api/join","id",e);
  JSONObject first=ticket(one,id);
  check("booked".equals(first.getString("state"))&&"waiting".equals(ticket(two,id).getString("state")));
  one.post("/api/cancel","id",e,"ticketId",first.optString("ticket_id"));
  JSONObject second=ticket(two,id);check("offered".equals(second.getString("state")));
  denied(()->two.post("/api/confirm","id",e,"ticketId",first.optString("ticket_id")));
  two.post("/api/confirm","id",e,"ticketId",second.optString("ticket_id"));
  check("booked".equals(ticket(two,id).getString("state")));
  denied(()->two.post("/api/confirm","id",e,"ticketId",second.optString("ticket_id")));
  System.out.println("PASS create, review, last seat, waiting, cancellation, invitation, old ticket denied, confirmed once");
 }
 static JSONObject credentials;
 static String base(String port){
  int p=Integer.parseInt(port);check(p>1024&&p!=18088&&p!=18880);return "http://127.0.0.1:"+p;
 }
 static GateProtocol as(String who,String port,int id)throws Exception{
  Api a=new Api(base(port));a.login(who,credentials.getString(who));
  return new GateProtocol(a,id,who.startsWith("gate"));
 }
 static void awayFromBoundary()throws Exception{
  if(System.currentTimeMillis()%30000>=25500)Thread.sleep(4700);
 }
 public static void main(String[] args)throws Exception{
  credentials=new JSONObject(Files.readString(Path.of(args[0])));
  String a=args[1],b=args[2];
  var host=as("club2",a,3);var gate=as("gate2",b,3);
  var one=as("s001",a,3);var two=as("s002",b,3);
  var other=as("s001",b,3);var boss=as("club",b,4);var worker=as("gate",a,4);var holder=as("s002",b,4);
  // The same confirmed ticket crosses two independent logins before both scans.
  long version=0;
  for(Object item:one.api.get("/api/state").getJSONArray("events")){
   JSONObject row=(JSONObject)item;
   if(row.getInt("id")==3)version=row.getLong("revision");
  }
  check(version>0);
  long ticketId=ticket(one.api,3).getLong("ticket_id");
  PlanApi plan=new PlanApi(other.api,"s001");
  check(plan.read().items.isEmpty());
  one.api.post(PlanApi.PATH,"revision","0","ids","3","versions",""+version);
  var savedPlan=plan.read();
  check(savedPlan.revision==1&&savedPlan.items.containsKey(3));
  denied(()->other.api.post(PlanApi.PATH,"revision","0","ids","","versions",""));
  check(ticket(other.api,3).getLong("ticket_id")==ticketId);
  System.out.println("PASS Web save, peer Android plan and ticket readback, stale clear refused");
  long start=host.status().getLong("serverTime")+3;
  cfg(host,"personal",start);
  JSONObject waiting=one.issue(one.status());
  check(waiting.length()==3&&!waiting.has("code")&&waiting.getString("status").equals("waiting"));
  check(!GateProtocol.validCode("https://example.invalid")&&!GateProtocol.validCode("short"));
  System.out.println("PASS pre-open three fields, no credential, reject link");
  while(System.currentTimeMillis()<start*1000+60)Thread.sleep(50);
  awayFromBoundary();
  var qr=one.issue(one.status());String old=roundTrip(qr);
  long budget=(qr.getLong("validUntil")-qr.getLong("serverTime")-1)*1000;
  check(GateProtocol.remainingMs(qr,0,budget-1)==1&&GateProtocol.remainingMs(qr,0,budget)==0&&GateProtocol.remainingMs(qr,0,90000)==0);
  cfg(boss,"personal",start);
  String firstShot=old;denied(()->worker.verify(worker.status(),firstShot));
  check(worker.verify(worker.status(),roundTrip(holder.issue(holder.status()))).getString("status").equals("accepted"));
  check(holder.status().getJSONArray("receipt").length()==1);
  System.out.println("PASS QR encode/decode, personal check-in and receipt, wrong event, monotonic expiry");
  if("true".equals(System.getenv("CM_REAL_ROTATION"))){
   for(int i=0;i<3;i++){
    while(System.currentTimeMillis()<qr.getLong("validUntil")*1000+80)Thread.sleep(50);
    final String prior=old;
    denied(()->gate.verify(gate.status(),prior));
    qr=one.issue(one.status());old=roundTrip(qr);check(!prior.equals(old));
    System.out.println("PASS real rotation "+(i+1)+" previous rejected on second node");
   }
  }
  final String oldShot=old;
  cfg(host,"public",start);
  denied(()->one.verify(one.status(),oldShot));
  denied(()->one.api.post("/api/attendance/issue","id","3","entrance","North"));
  awayFromBoundary();
  String code=roundTrip(gate.issue(gate.status()));
  var pool=Executors.newFixedThreadPool(2);
  try{
   var x=pool.submit(()->one.verify(one.status(),code));var y=pool.submit(()->other.verify(other.status(),code));
   var r=x.get();var s=y.get();
   check(r.getLong("receiptId")==s.getLong("receiptId")&&!r.getString("status").equals(s.getString("status")));
   check(other.status().getJSONArray("receipt").getJSONObject(0).getLong("id")==r.getLong("receiptId"));
  }finally{pool.shutdownNow();}
  check("accepted".equals(two.verify(two.status(),code).getString("status")));
  check(gate.status().getJSONArray("entries").getJSONObject(0).getInt("total")==2);
  var board=new Api(base(b)).get("/api/board");int total=-1;
  for(Object obj:board.getJSONArray("events")){JSONObject row=(JSONObject)obj;if(row.optInt("id")==3)total=row.getInt("arrived");}
  check(total==2&&!board.toString().contains(code));
  check(plan.read().revision==1&&ticket(other.api,3).getLong("ticket_id")==ticketId);
  System.out.println("PASS same ticket and plan revision after concurrent check-in across nodes");
  System.out.println("PASS purpose switch, gate authorization, concurrent public check-in (1 new + 1 duplicate), two students, receipt and board=2");
  JSONObject saved=one.status();cfg(host,"closed",start);
  denied(()->one.verify(saved,code));
  System.out.println("PASS closed rule invalidates already scanned code on peer");
  booking(a,b,boss.api,one.api,two.api);
 }
}

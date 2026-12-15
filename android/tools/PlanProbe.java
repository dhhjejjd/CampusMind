package app.campusmind.mobile;

import java.nio.file.*;
import java.util.*;
import org.json.*;

/** Called only with a new temporary account vault and two isolated loopback ports. */
public final class PlanProbe {
 static JSONObject vault;
 static Api as(String name,String port)throws Exception{
  int p=Integer.parseInt(port);check(p>1024&&p!=18088&&p!=18880);
  Api api=new Api("http://127.0.0.1:"+p);api.login(name,vault.getString(name));return api;
 }
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 interface Attempt {void run()throws Exception;}
 static void reject(Attempt a,int status)throws Exception{
  try{a.run();throw new AssertionError("unexpected acceptance");}
  catch(SecurityException x){check(status==403);}
  catch(Api.Rejected x){check(x.status==status);}
 }
 static JSONObject event(Api a,int id)throws Exception{
  for(Object value:a.get("/api/state").getJSONArray("events"))
   if(((JSONObject)value).getInt("id")==id)return (JSONObject)value;
  throw new AssertionError();
 }
 static int create(Api club,Api admin,String place,long start)throws Exception{
  int id=club.post("/api/create","title",place+"原生计划验证","place",place,"capacity","3","starts",""+start,
    "ends",""+(start+3600),"deadline",""+(start-120),"offer_seconds","600").getInt("id");
  club.post("/api/submit","id",""+id,"revision","1");
  admin.post("/api/approve","id",""+id,"revision",""+event(admin,id).getInt("revision"));
  return id;
 }
 static void save(Api api,int revision,int... ids)throws Exception{
  StringJoiner list=new StringJoiner(","),versions=new StringJoiner(",");
  for(int id:ids){list.add(""+id);versions.add(""+event(api,id).getInt("revision"));}
  api.post(PlanApi.PATH,"revision",""+revision,"ids",list.toString(),"versions",versions.toString());
 }
 public static void main(String[] args)throws Exception{
  Path file=Path.of(args[0]);check(file.getParent().getFileName().toString().startsWith("cm176-"));
  vault=new JSONObject(Files.readString(file));
  Api web=as("s001",args[1]),mobile=as("s001",args[2]),club=as("club",args[1]),admin=as("admin",args[2]),second=as("s002",args[2]);
  PlanApi plan=new PlanApi(mobile,"s001"),other=new PlanApi(second,"s002");
  check(plan.read().items.isEmpty()&&other.read().items.isEmpty());
  reject(()->new PlanApi(second,"s001").read(),403);
  reject(()->new PlanApi(club,"club").read(),403);
  reject(()->club.get(PlanApi.PATH),403);
  System.out.println("PASS student-only access, wrong-account and club rejection");
  long start=System.currentTimeMillis()/1000+7*86400;
  int a=create(club,admin,"南教楼",start),b=create(club,admin,"讲堂群",start+900),c=create(club,admin,"体育馆",start+4500);
  web.post("/api/join","id",""+a);
  save(web,0,a,b,c);
  PlanApi.Snapshot initial=plan.read();
  check(initial.preserve&&initial.reviewComplete);
  check(!initial.items.get(b).risks.isEmpty());
  JSONObject my=TicketAction.find(initial.state,"mine","event_id",a);
  check(TicketAction.blocked(initial.items.get(a).live,my,initial.now,false).isEmpty());
  System.out.println("PASS review, conflict, safe ticket protocol and preserve capability");
  check(initial.revision==1&&initial.items.size()==3&&initial.items.get(a).ticket.equals("已持票"));
  check(initial.items.get(b).conflicts.size()==1&&initial.items.get(b).conflicts.get(0).contains("已持票")&&initial.items.get(c).conflicts.isEmpty());
  check(initial.items.get(c).status.equals("报名开放"));
  check(other.read().items.isEmpty());reject(()->other.remove(initial,a),403);
  System.out.println("PASS cross-node read, owned ticket, overlap, adjacent intervals, isolated accounts");
  save(web,1,c,b,a);
  reject(()->plan.remove(initial,a),409);
  var fresh=plan.read();check(fresh.revision==2&&fresh.items.size()==3);
  System.out.println("PASS stale plan rejected with 409, other client changes retained");
  var changed=plan.read();changed.items.get(b).original.put("revision",9999);
  reject(()->plan.remove(changed,a),409);
  check(plan.read().revision==2);
  System.out.println("PASS wrong remaining event revision rejected with 409");
  var test=plan.read();JSONObject old=test.items.get(b).original;
  old.put("place","原场地");
  JSONObject synthetic=new JSONObject().put("saved",new JSONArray().put(old)).put("revision",1).put("eligible",false);
  var sample=new PlanApi.Snapshot(plan,synthetic,test.state);
  check(sample.items.get(b).changed&&sample.items.get(b).status.contains("资格"));
  System.out.println("PASS synthetic changed venue and lost eligibility");
  var result=plan.remove(fresh,a);
  check(result.revision==3&&new ArrayList<>(result.items.keySet()).equals(List.of(c,b)));
  check(result.items.get(b).conflicts.get(0).contains("已持票"));
  reject(()->plan.remove(fresh,a),409);
  check(plan.remove(plan.remove(result,c),b).items.isEmpty());
  PlanApi.Snapshot end=new PlanApi(web,"s001").read();
  check(end.revision==5&&end.items.isEmpty()&&other.read().items.isEmpty());
  check(event(admin,a).getInt("booked")==1&&event(admin,b).getInt("booked")==0&&event(admin,c).getInt("booked")==0);
  check(end.state.getJSONArray("mine").toList().equals(initial.state.getJSONArray("mine").toList()));
  System.out.println("PASS remove one, preserve order, duplicate rejected, clear last, cross-node readback, tickets unchanged");
 }
}

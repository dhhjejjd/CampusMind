package app.campusmind.mobile;

import java.io.InterruptedIOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Exercises the shipping Android transport against the disposable mobile197.py fixture. */
public final class HelpProbe {
 private static final BooleanSupplier ACTIVE=()->true;
 private static final String STUDENT="s001",OTHER="s002";
 private static void check(boolean value){
  if(!value)throw new AssertionError("study help protocol");
 }
 private static String id(){return UUID.randomUUID().toString();}
 private static JSONObject only(HelpApi help)throws Exception{
  JSONArray rows=help.read(ACTIVE).getJSONArray("items");
  check(rows.length()==1);
  return rows.getJSONObject(0);
 }
 private static void denied(HelpApiTest.Operation op)throws Exception{
  HelpApiTest.expect(SecurityException.class,op);
 }
 private static void conflict(HelpApiTest.Operation op)throws Exception{
  try{op.run();throw new AssertionError("stale command accepted");}
  catch(Api.Rejected e){check(e.status==409);}
 }
 public static void main(String[] args)throws Exception{
  Path root=Path.of(args[0]).toRealPath();
  int port=Integer.parseInt(args[1]);
  check(root.getFileName().toString().startsWith("cm175-")&&port>1024&&port<65536
    &&!Set.of(18080,18081,18082,18088,18880).contains(port));
  var vault=new JSONObject(Files.readString(root.resolve("private-accounts.json")));
  var api=new Api("http://127.0.0.1:"+port);
  api.login(STUDENT,vault.getString(STUDENT));
  var help=new HelpApi(api,STUDENT);
  var diagnosis=help.diagnose(ACTIVE,"下课后马上换教室，怎么判断会不会迟到？");
  check("manual".equals(diagnosis.getString("mode"))&&help.read(ACTIVE).getJSONArray("items").length()==0);

  String rid=id();
  // Drop a late acknowledgement at the application boundary. The service still sees a real HTTP write.
  var ticks=new AtomicInteger();
  HelpApiTest.expect(InterruptedIOException.class,
    ()->help.request(()->ticks.incrementAndGet()<=4,rid,"travel","group"));
  check(ticks.get()==5);
  var stored=only(help);
  check(stored.getString("id").equals(rid));
  var replay=help.request(ACTIVE,rid,"travel","group");
  check(replay.similar(stored)&&help.request(ACTIVE,id(),"travel","group").similar(stored));
  check(only(help).similar(stored));
  conflict(()->help.request(ACTIVE,rid,"travel","peer"));
  check(!help.demand(ACTIVE,"read",rid).getBoolean("shared"));
  check(!help.demand(ACTIVE,"optout",rid).getBoolean("shared"));
  check(help.demand(ACTIVE,"optin",rid).getBoolean("shared"));
  check(!help.demand(ACTIVE,"optout",rid).getBoolean("shared"));
  check(!help.demand(ACTIVE,"read",rid).getBoolean("shared"));
  System.out.println("PASS Android/JVM manual selection, simulated lost acknowledgement, same ID replay, independent opt-out");

  api.login(OTHER,vault.getString(OTHER));
  denied(()->help.read(ACTIVE));
  denied(()->help.request(ACTIVE,id(),"travel","group"));
  denied(()->help.withdraw(ACTIVE,rid));
  denied(()->help.diagnose(ACTIVE,"旧页"));
  denied(()->help.demand(ACTIVE,"optin",rid));
  var other=new HelpApi(api,OTHER);
  denied(()->other.demand(ACTIVE,"read",rid));
  denied(()->other.withdraw(ACTIVE,rid));
  check(other.read(ACTIVE).getJSONArray("items").length()==0);
  api.login(STUDENT,vault.getString(STUDENT));
  var owner=new HelpApi(api,STUDENT);
  check(only(owner).similar(stored)&&!owner.demand(ACTIVE,"read",rid).getBoolean("shared"));
  check(owner.withdraw(ACTIVE,rid).getBoolean("ok"));
  check(owner.withdraw(ACTIVE,rid).getBoolean("ok"));
  conflict(()->owner.request(ACTIVE,rid,"travel","group"));
  HelpApiTest.expect(Api.RequestUnavailable.class,()->owner.demand(ACTIVE,"read",rid));
  check(owner.read(ACTIVE).getJSONArray("items").length()==0);
  String fresh=id();
  check(owner.request(ACTIVE,fresh,"travel","group").getString("id").equals(fresh));
  check(!owner.demand(ACTIVE,"read",fresh).getBoolean("shared"));
  check(owner.demand(ACTIVE,"solve",fresh).getBoolean("solved"));
  String peer=id();
  check(owner.request(ACTIVE,peer,"boundary","peer").getString("id").equals(peer));
  denied(()->owner.demand(ACTIVE,"optin",peer));
  check(owner.withdraw(ACTIVE,peer).getBoolean("ok"));
  check(owner.read(ACTIVE).getJSONArray("items").length()==0);
  System.out.println("PASS Android/JVM switched account denied, stale withdrawal replay, solve and private peer request");
 }
}

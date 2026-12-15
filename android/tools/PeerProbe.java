package app.campusmind.mobile;

import java.io.InterruptedIOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONObject;

/** Only run against the disposable dual-node fixture. */
public final class PeerProbe {
 private static void check(boolean ok){if(!ok)throw new AssertionError("peer booking assertion");}
 private static Api login(JSONObject vault,String uid,int port)throws Exception{
  check(port>1024&&port<65536&&!Set.of(18080,18081,18082,18088,18880).contains(port));
  Api api=new Api("http://127.0.0.1:"+port);
  api.login(uid,vault.getString(uid));
  return api;
 }
 public static void main(String[] args)throws Exception{
  Path data=Path.of(args[0]).toRealPath();
  check(data.getFileName().toString().startsWith("cm175-"));
  var vault=new JSONObject(Files.readString(data.resolve("private-accounts.json")));
  int a=Integer.parseInt(args[1]),b=Integer.parseInt(args[2]);
  String learner=args[3],mentor=args[4],id=args[5],op=args[6];
  check(a!=b&&!learner.equals(mentor));
  boolean teaching=op.equals("mentor-cancel");
  String action=teaching?"cancel":op;
  String expected=switch(action){
   case "accept" -> "accepted";
   case "decline" -> "declined";
   case "cancel" -> "cancelled";
   default -> throw new AssertionError();
  };
  Api first=login(vault,teaching?mentor:learner,b);
  Api other=login(vault,teaching?learner:mentor,a);
  PeerApi actor=new PeerApi(first,teaching?mentor:learner);
  PeerApi partner=new PeerApi(other,teaching?learner:mentor);
  var view=actor.read().bookings.get(id);
  var peer=partner.read().bookings.get(id);
  check(view.mentor==teaching&&peer.mentor!=teaching&&view.permits(action));
  check(peer.slot.equals(view.slot)&&peer.state.equals(view.state)&&peer.permits(action)==action.equals("cancel"));
  try{partner.respond(view,action,()->true);throw new AssertionError("foreign row");}
  catch(SecurityException expectedError){}
  try{new PeerApi(other,teaching?mentor:learner).read();throw new AssertionError("changed identity");}
  catch(SecurityException expectedError){}
  try{actor.respond(view,action,()->false);throw new AssertionError("closed page");}
  catch(InterruptedIOException expectedError){}
  var checks=new AtomicInteger();
  try{actor.respond(view,action,()->checks.incrementAndGet()<=2);throw new AssertionError("late exit");}
  catch(InterruptedIOException expectedError){check(checks.get()==3);}
  check(actor.read().bookings.get(id).permits(action));
  var result=actor.respond(view,action,()->true).bookings.get(id);
  check(expected.equals(result.state)&&!result.permits(action));
  check(expected.equals(partner.read().bookings.get(id).state));
  try{actor.respond(view,action,()->true);throw new AssertionError("stale row");}
  catch(Api.Rejected error){check(error.status==409);}
  System.out.println("PASS Android transport on JVM: "+op);
 }
}

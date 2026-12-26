package app.campusmind.mobile;

import java.io.InterruptedIOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONObject;

/** Same-origin transport checks for a synthetic cm175- fixture only. No raw records in output. */
public final class PeerOfferProbe {
 private static void check(boolean ok){if(!ok)throw new AssertionError("peer offer contract");}
 private static Api login(JSONObject vault,int port,String uid)throws Exception{
  Api api=new Api("http://127.0.0.1:"+port);
  api.login(uid,vault.getString(uid));
  return api;
 }
 private static void stale(PeerApi service,PeerApi.Offer offer)throws Exception{
  try{service.hold(offer,()->true);throw new AssertionError("stale offer accepted");}
  catch(Api.Rejected expected){check(expected.status==409);}
 }
 public static void main(String[] args)throws Exception{
  Path data=Path.of(args[0]).toRealPath();
  int port=Integer.parseInt(args[1]);
  check(data.getFileName().toString().startsWith("cm175-")&&port>1024&&port<65536&&
    !Set.of(18080,18081,18082,18088,18880).contains(port));
  String uid=args[2],mentor=args[3],slot=args[4],action=args[5];
  check(!uid.equals(mentor)&&Set.of("accept","decline","withdraw","revoke").contains(action));
  var vault=new JSONObject(Files.readString(data.resolve("private-accounts.json")));
  Api api=login(vault,port,uid);
  PeerApi learner=new PeerApi(api,uid),teacher=new PeerApi(login(vault,port,mentor),mentor);
  var offer=learner.read().offers.get(slot);
  check(offer!=null&&offer.blocked.isEmpty()&&!teacher.read().offers.containsKey(slot));
  try{teacher.hold(offer,()->true);throw new AssertionError("foreign offer");}
  catch(SecurityException expected){}
  try{new PeerApi(api,mentor).read();throw new AssertionError("wrong owner");}
  catch(SecurityException expected){}
  try{learner.hold(offer,()->false);throw new AssertionError("old page");}
  catch(InterruptedIOException expected){}
  check(!learner.read().bookings.containsKey(offer.holdId));
  if(action.equals("withdraw")||action.equals("revoke")){
   if(action.equals("withdraw"))api.post("/compat/study-help","action","withdraw","id",offer.demand);
   else login(vault,port,"admin").post("/compat/peer-study","action","revoke","id",args[6]);
   stale(learner,offer);
   var fresh=learner.read();
   check(!fresh.offers.containsKey(slot)&&!fresh.bookings.containsKey(offer.holdId));
   System.out.println("PASS Android/JVM stale offer after "+action);return;
  }
  // Simulate a page exit after a successful POST but before the client consumes its acknowledgement.
  // The first three checks are preflight, pre-connect and pre-write. The fourth discards the response.
  AtomicInteger checks=new AtomicInteger();
  try{learner.hold(offer,()->checks.incrementAndGet()<4);throw new AssertionError("late page callback");}
  catch(InterruptedIOException expected){check(checks.get()==4);}
  var recovered=learner.read().bookings.get(offer.holdId);
  check(offer.matches(recovered)&&recovered.permits(action));
  var replay=learner.hold(offer,()->true);
  check(recovered.sameBooking(replay.bookings.get(offer.holdId)));
  check(replay.bookings.values().stream().filter(b->b.slot.equals(slot)&&b.permits("accept")).count()==1);
  var result=learner.respond(recovered,action,()->true).bookings.get(offer.holdId);
  check(result.state.equals(action.equals("accept")?"accepted":"declined"));
  var other=teacher.read().bookings.get(offer.holdId);
  check(other.mentor&&result.state.equals(other.state));
  if(action.equals("decline"))stale(learner,offer);
  else check(learner.hold(offer,()->true).bookings.get(offer.holdId).state.equals("accepted"));
  System.out.println("PASS Android/JVM offer "+action+", discarded acknowledgement, same ID, owner check, bilateral readback");
 }
}

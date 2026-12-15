package app.campusmind.mobile;

import java.io.*;
import java.util.UUID;
import org.json.*;

/** Offline checks. Uses synthetic JSON only, with no Android SDK or running service. */
public final class PeerOfferTest {
 private static final String SLOT=uuid(),DEMAND=uuid(),TOPIC="boundary";
 private static String uuid(){return UUID.randomUUID().toString();}
 private static void check(boolean ok){if(!ok)throw new AssertionError("offer state");}
 private static JSONObject request()throws Exception{
  return new JSONObject().put("id",DEMAND).put("topic",TOPIC).put("channel","peer").put("expires",9000);
 }
 private static JSONObject slot()throws Exception{
  return new JSONObject().put("id",SLOT).put("topic",TOPIC).put("starts",5000)
   .put("mine",false).put("capacity",2).put("available",1);
 }
 private static JSONObject booking(String id,String state)throws Exception{
  return new JSONObject().put("id",id).put("slot",SLOT).put("topic",TOPIC).put("starts",5000)
   .put("mentor",false).put("expires",4120).put("state",state);
 }
 private static JSONObject response(JSONObject... rows)throws Exception{
  return new JSONObject().put("now",4000).put("slots",new JSONArray(rows)).put("bookings",new JSONArray());
 }
 private static PeerApi.Offer offer(PeerApi api,JSONObject data,JSONObject demand)throws Exception{
  return api.new Snapshot(data,new JSONArray().put(demand)).offers.get(SLOT);
 }
 private static void bad(PeerApi api,JSONObject data)throws Exception{
  try{offer(api,data,request());throw new AssertionError("invalid slot accepted");}
  catch(IOException expected){}
 }
 public static void main(String[] args)throws Exception{
  Api client=new Api("https://example.invalid");
  PeerApi first=new PeerApi(client,"a"),other=new PeerApi(client,"b");
  var available=offer(first,response(slot()),request());
  check(available.blocked.isEmpty()&&available.demand.equals(DEMAND));
  check(available.sameChoice(offer(first,response(slot()),request())));
  check(!available.sameChoice(offer(other,response(slot()),request())));
  check(!available.sameChoice(offer(first,response(slot()),request().put("id",uuid()))));
  check(!available.sameChoice(offer(first,response(slot().put("available",2)),request())));
  check(!available.sameChoice(offer(first,response(slot().put("starts",5001)),request())));
  check(offer(first,response(slot().put("mine",true)),request())==null);
  check(offer(first,response(slot()),request().put("channel","group"))==null);
  check(offer(first,response(slot()),request().put("topic","other"))==null);
  check(offer(first,response(slot()),request().put("expires",5000))==null);
  check(!offer(first,response(slot().put("available",0)),request()).blocked.isEmpty());
  var own=slot().put("id",uuid()).put("mine",true);
  check(!offer(first,response(slot(),own.put("starts",5899)),request()).blocked.isEmpty());
  check(offer(first,response(slot(),own.put("starts",5900)),request()).blocked.isEmpty());
  bad(first,response(slot(),slot()));
  bad(first,response(slot().put("starts",4000)));
  bad(first,response(slot().put("available",3)));
  bad(first,response(slot().put("capacity",4)));
  bad(first,response(slot().put("mine","false")));
  var held=booking(available.holdId,"held");
  var result=first.new Snapshot(response(slot()).put("bookings",new JSONArray().put(held)),new JSONArray().put(request()));
  check(available.matches(result.bookings.get(available.holdId)));
  check(!result.offers.get(SLOT).blocked.isEmpty());
  check(!available.matches(first.new Snapshot(response().put("bookings",
    new JSONArray().put(booking(available.holdId,"declined"))),new JSONArray()).bookings.get(available.holdId)));
  try{other.hold(available,()->true);throw new AssertionError("foreign row");}
  catch(SecurityException expected){}
  try{first.hold(available,()->false);throw new AssertionError("stale callback");}
  catch(InterruptedIOException expected){}
  System.out.println("PASS offline offer scope, availability, stale request, conflicts, account and callback checks");
 }
}

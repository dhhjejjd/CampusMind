package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.UUID;
import org.json.JSONObject;

/** Offline protocol checks. No network request is required. */
public final class HelpApiTest {
 interface Operation { void run() throws Exception; }
 static void expect(Class<? extends Exception> type,Operation op)throws Exception{
  try{op.run();}catch(Exception e){if(type.isInstance(e))return;throw e;}
  throw new AssertionError("missing "+type.getSimpleName());
 }
 public static void main(String[] args)throws Exception{
  var client=new HelpApi(new Api("http://127.0.0.1:1"),"synthetic");
  String id=UUID.randomUUID().toString();
  expect(InterruptedIOException.class,()->client.read(()->false));
  expect(InterruptedIOException.class,()->client.withdraw(()->false,id));
  expect(InterruptedIOException.class,()->client.request(()->false,id,"boundary","group"));
  expect(InterruptedIOException.class,()->client.demand(()->false,"optin",id));
  expect(InterruptedIOException.class,()->client.diagnose(()->false,"合成问题"));
  expect(IllegalArgumentException.class,()->client.diagnose(()->false," "));
  expect(IllegalArgumentException.class,()->client.diagnose(()->false,"题".repeat(501)));
  expect(IllegalArgumentException.class,()->client.withdraw(()->false,"other"));
  expect(IllegalArgumentException.class,()->client.request(()->false,id,"unknown","group"));
  expect(IllegalArgumentException.class,()->client.request(()->false,id,"boundary","public"));
  expect(IllegalArgumentException.class,()->client.demand(()->false,"draft",id));
  var row=new JSONObject().put("id",id).put("topic","travel").put("channel","peer")
    .put("created",100L).put("expires",200L);
  HelpApi.checkItem(row);
  for(String key:new String[]{"id","topic","channel"})
   expect(IOException.class,()->HelpApi.checkItem(new JSONObject(row.toString()).put(key,"invalid")));
  expect(IOException.class,()->HelpApi.checkItem(new JSONObject(row.toString()).put("expires",100L)));
  expect(IOException.class,()->HelpApi.checkItem(new JSONObject(row.toString()).put("text","合成私题")));
  System.out.println("PASS HelpApi offline: page cancellation, field limits, scope, ID and response shape");
 }
}

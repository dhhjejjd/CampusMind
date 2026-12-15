package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Account-bound transport. Only explicit commands may send text, create help or opt into a count. */
final class HelpApi {
 private static final String HELP="/study-help.jsp", DEMAND="/demand.jsp";
 private static final List<String> TOPICS=Arrays.asList("boundary","containment","travel","literature","other");
 private final Api api;
 private final String uid;

 HelpApi(Api api,String uid){
  if(api==null||uid==null||uid.trim().isEmpty())throw new IllegalArgumentException();
  this.api=api;this.uid=uid;
 }
 private static void active(BooleanSupplier current)throws InterruptedIOException{
  if(!current.getAsBoolean())throw new InterruptedIOException();
 }
 private JSONObject exchange(BooleanSupplier current,String path,String... fields)throws Exception{
  synchronized(api){
   active(current);
   JSONObject me=api.get("/api/auth/me");
   if(!"student".equals(me.optString("role"))||!uid.equals(me.optString("user"))||
      !uid.equals(me.optString("effective")))throw new SecurityException();
   active(current);
   // Api checks the page again immediately before writing. An unknown outcome is never auto-retried.
   JSONObject reply=fields.length==0?api.get(path):api.postForm(path,current,fields);
   active(current);
   return reply;
  }
 }
 private static boolean uuid(String value){
  try{return value!=null&&UUID.fromString(value).toString().equals(value);}
  catch(IllegalArgumentException invalid){return false;}
 }
 private static boolean channel(String value){return "group".equals(value)||"peer".equals(value);}
 private static void check(boolean valid)throws IOException{
  if(!valid)throw new IOException();
 }
 static void checkItem(JSONObject row)throws Exception{
  check(row.length()==5&&uuid(row.getString("id"))&&TOPICS.contains(row.getString("topic"))
        &&channel(row.getString("channel"))&&row.getLong("created")>0
        &&row.getLong("expires")>row.getLong("created"));
 }
 JSONObject read(BooleanSupplier current)throws Exception{
  JSONObject data=exchange(current,HELP);
  long now=data.getLong("now");
  check(now>0);
  JSONArray items=data.getJSONArray("items");
  Set<String> ids=new HashSet<>(),topics=new HashSet<>();
  for(int i=0;i<items.length();i++){
   JSONObject row=items.getJSONObject(i);
   checkItem(row);
   check(ids.add(row.getString("id"))&&topics.add(row.getString("topic"))&&row.getLong("expires")>now);
  }
  return data;
 }
 JSONObject diagnose(BooleanSupplier current,String text)throws Exception{
  if(text==null||text.trim().isEmpty()||text.length()>500)throw new IllegalArgumentException();
  JSONObject data=exchange(current,HELP,"action","diagnose","text",text,"consent","1");
  String mode=data.getString("mode"),topic=data.getString("topic"),quote=data.getString("evidence");
  check(TOPICS.contains(topic)&&("cloud".equals(mode)||"manual".equals(mode)&&"other".equals(topic)));
  check(!data.getString("question").trim().isEmpty()&&("other".equals(topic)?quote.isEmpty():
        !quote.isEmpty()&&quote.length()<=40&&text.contains(quote)));
  return data;
 }
 JSONObject request(BooleanSupplier current,String id,String topic,String channel)throws Exception{
  if(!uuid(id)||!TOPICS.contains(topic)||!channel(channel))throw new IllegalArgumentException();
  JSONObject row=exchange(current,HELP,"action","request","id",id,"topic",topic,
                          "channel",channel,"consent","1");
  checkItem(row);
  // A duplicate request can legitimately return the canonical ID of an earlier submission.
  check(topic.equals(row.getString("topic"))&&channel.equals(row.getString("channel")));
  return row;
 }
 JSONObject withdraw(BooleanSupplier current,String id)throws Exception{
  if(!uuid(id))throw new IllegalArgumentException();
  JSONObject ack=exchange(current,HELP,"action","withdraw","id",id);
  check(Boolean.TRUE.equals(ack.get("ok")));
  return ack;
 }
 JSONObject demand(BooleanSupplier current,String action,String rid)throws Exception{
  if(!uuid(rid)||!Arrays.asList("read","optin","optout","solve").contains(action))
   throw new IllegalArgumentException();
  JSONObject data="optin".equals(action)?
    exchange(current,DEMAND,"action",action,"rid",rid,"consent","1"):
    exchange(current,DEMAND,"action",action,"rid",rid);
  check(rid.equals(data.getString("rid"))&&TOPICS.contains(data.getString("topic"))
        &&data.get("shared") instanceof Boolean&&Boolean.valueOf("solve".equals(action)).equals(data.get("solved")));
  if(!"read".equals(action))check(data.getBoolean("shared")=="optin".equals(action));
  JSONArray events=data.getJSONArray("events");
  for(int i=0;i<events.length();i++){
   JSONObject event=events.getJSONObject(i);
   check(event.getLong("id")>0&&event.getLong("starts")>0&&!event.getString("title").isEmpty()
         &&!event.getString("place").isEmpty()&&!event.getString("reason").isEmpty());
  }
  return data;
 }
}

package app.campusmind.mobile;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Account-bound transport. Only explicit commands may send text, create help or opt into a count. */
final class HelpApi {
 private static final String HELP="/compat/study-help", DEMAND="/compat/demand";
 private static final List<String> TOPICS=Arrays.asList("boundary","containment","travel","literature","other");
 private final Api api;
 private final String uid;

 HelpApi(Api api,String uid){
  if(api==null||uid==null||Api.strip(uid).isEmpty())throw new IllegalArgumentException();
  this.api=api;this.uid=uid;
 }
 private static void active(BooleanSupplier current)throws InterruptedIOException{
  if(!current.getAsBoolean())throw new InterruptedIOException();
 }
 private JSONObject exchange(BooleanSupplier current,String path,String... fields)throws Exception{
  synchronized(api){
   active(current);
   JSONObject me=api.get("/api/auth/me");
   if(!"student".equals(me.opt("role"))||!uid.equals(me.opt("user"))||
      !uid.equals(me.opt("effective")))throw new SecurityException();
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
  if(text==null||Api.strip(text).isEmpty()||text.length()>500)throw new IllegalArgumentException();
  JSONObject data=exchange(current,HELP,"action","diagnose","text",text,"consent","1");
  String mode=data.getString("mode"),topic=data.getString("topic"),quote=data.getString("evidence");
  check(TOPICS.contains(topic)&&("cloud".equals(mode)||"manual".equals(mode)&&"other".equals(topic)));
  check(!Api.strip(data.getString("question")).isEmpty()&&("other".equals(topic)?quote.isEmpty():
        !quote.isEmpty()&&quote.length()<=40&&text.contains(quote)));
  return data;
 }
 // Keep diagnose() for older callers. A failed contrast must never silently grant cloud access.
 JSONObject contrast(BooleanSupplier current,String draft,boolean once)throws Exception{
  if(draft==null||Api.strip(draft).isEmpty()||draft.length()>500)throw new IllegalArgumentException();
  JSONObject data=exchange(current,HELP,"action","contrast","text",draft,"consent",once?"1":"0");
  checkContrast(data,draft,once);
  return data;
 }
 private static String required(JSONObject data,String field)throws Exception{
  Object raw=data.get(field);
  check(raw instanceof String&&!Api.strip((String)raw).isEmpty());
  return (String)raw;
 }
 static String topic(String key){
  if("and".equals(key)||"or".equals(key))return "literature";
  if("boundary".equals(key)||"travel".equals(key)||"containment".equals(key))return key;
  throw new IllegalArgumentException("unknown exercise");
 }
 static void checkContrast(JSONObject data,String draft,boolean once)throws Exception{
  String mode=required(data,"mode");
  required(data,"question");
  required(data,"uncertainty");
  if(data.has("clarify"))check(data.get("clarify") instanceof Boolean);
  JSONArray pair=data.getJSONArray("candidates");
  if("manual".equals(mode)){
   check("other".equals(data.getString("topic"))&&pair.length()==0&&
         "".equals(data.get("yes"))&&"".equals(data.get("no"))&&"".equals(data.get("evidence")));
   return;
  }
  check(("rule".equals(mode)||once&&"cloud".equals(mode))&&pair.length()==2);
  String yes=required(data,"yes"),no=required(data,"no");
  check(Arrays.asList("boundary/travel","containment/travel","containment/boundary","or/and").contains(yes+"/"+no));
  Set<String> keys=new HashSet<>();
  for(int i=0;i<2;i++){
   JSONObject c=pair.getJSONObject(i);
   String key=required(c,"key"),quote=required(c,"evidence");
   check((key.equals(yes)||key.equals(no))&&keys.add(key)&&topic(key).equals(required(c,"topic")));
   check(quote.codePointCount(0,quote.length())>=2&&quote.length()<=40&&draft.contains(quote)
         &&Api.strip(quote).equals(quote)&&quote.codePoints().anyMatch(Character::isLetterOrDigit)
         &&quote.codePoints().noneMatch(Character::isISOControl));
   required(c,"label");
   if(i==0)check(quote.equals(data.get("evidence"))&&topic(key).equals(data.get("topic")));
  }
 }
 JSONObject variant(BooleanSupplier current,String key,Integer choice,JSONObject issued)throws Exception{
  topic(key);
  if((choice==null)!=(issued==null)||choice!=null&&(choice<0||choice>2))throw new IllegalArgumentException();
  JSONObject data=choice==null?exchange(current,HELP,"action","variant","key",key)
      :exchange(current,HELP,"action","variant","key",key,"choice",choice.toString());
  checkVariant(data,issued);
  return data;
 }
 static void checkVariant(JSONObject data,JSONObject issued)throws Exception{
  String prompt=required(data,"prompt");
  JSONArray options=data.getJSONArray("options");
  check(options.length()==3);
  Set<String> seen=new HashSet<>();
  for(int i=0;i<3;i++){
   Object value=options.get(i);
   check(value instanceof String&&!Api.strip((String)value).isEmpty()&&seen.add((String)value));
   if(issued!=null)check(value.equals(issued.getJSONArray("options").get(i)));
  }
  if(issued==null){
   check(!data.has("answer")&&!data.has("why"));
  }else{
   check(prompt.equals(issued.getString("prompt"))&&data.get("answer") instanceof Integer);
   check(data.getInt("answer")>=0&&data.getInt("answer")<3);
   required(data,"why");
  }
 }

 /** Transient view state. A new draft or different concept invalidates every old answer. */
 static final class Lesson {
  private volatile long revision;
  String key="",selectedTopic="";
  JSONObject contrast,exercise;
  Integer attempt;
  boolean unsure,maySupplement;
  long revision(){return revision;}
  void clear(){
   revision++;key=selectedTopic="";contrast=exercise=null;attempt=null;unsure=maySupplement=false;
  }
  boolean begin(boolean once){
   if(once&&!maySupplement)return false;
   clear();return true;
  }
  boolean fallback(long token,int code){
   if(token!=revision||(code!=400&&code!=404&&code!=405&&code!=501))return false;
   clear();return true;
  }
  boolean suggest(long token,JSONObject data,boolean once){
   if(token!=revision)return false;
   clear();contrast=data;maySupplement=!once;return true;
  }
  void choose(String name){
   clear();
   if("literature".equals(name)||"other".equals(name)){selectedTopic=name;return;}
   selectedTopic=topic(name);key=name;
  }
  void select(String field){
   if(contrast==null||"manual".equals(contrast.optString("mode")))throw new IllegalStateException();
   JSONObject pair=contrast;
   if("unsure".equals(field)){
    clear();contrast=pair;unsure=true;
   }else{
    String pick=("yes".equals(field)||"no".equals(field))?pair.optString(field):field;
    if(!pick.equals(pair.optString("yes"))&&!pick.equals(pair.optString("no")))throw new IllegalArgumentException();
    choose(pick);contrast=pair;
   }
  }
  boolean accept(long token,Integer choice,JSONObject data){
   if(token!=revision||key.isEmpty()||attempt!=null||((choice==null)!=(exercise==null)))return false;
   revision++;exercise=data;attempt=choice;return true;
  }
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

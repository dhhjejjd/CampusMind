package app.campusmind.mobile;

import java.io.IOException;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;

/** Only read-only chat, with a fresh, explicit confirmation for each send. */
final class ChatTurn {
 private final String path,role,owner;
 final String thread,revision,question;
 final String id=UUID.randomUUID().toString();

 static String prompt(String role){
  switch(role){
   case "student":return "问活动、地点或个人日程";
   case "gate":return "现在有几场可以核验？";
   case "club":return "我有多少份活动草稿和待审申请？";
   case "admin":return "还有多少活动待审核？";
   case "system":return "当前节点的内存和主库连接如何？";
   case "auditor":return "近一天有哪些审计统计？";
   default:return "";
  }
 }
 static boolean supported(JSONObject identity){
  if(identity==null||!(identity.opt("role") instanceof String)||prompt(identity.optString("role")).isEmpty())return false;
  Object account=identity.opt("user");
  return account instanceof String&&!Api.strip((String)account).isEmpty()&&account.equals(identity.opt("effective"));
 }
 ChatTurn(JSONObject identity,String thread,String revision,String question){
  if(!supported(identity))throw new SecurityException();
  String input=question==null?"":Api.strip(question);
  if(input.isEmpty()||input.length()>600)throw new IllegalArgumentException();
  this.owner=identity.optString("user");this.role=identity.optString("role");
  this.path="student".equals(role)?"/compat/student-chat":"/api/agent/chat/stream";
  this.thread=thread;this.revision=revision;this.question=input;
 }
 boolean current(JSONObject me,String activeThread,String seq){
  return supported(me)&&owner.equals(me.optString("user"))&&role.equals(me.optString("role"))
      &&thread.equals(activeThread)&&revision.equals(seq);
 }
 String provider(Api api)throws Exception{
  JSONObject info;
  try{info=api.get(path+"?cloud=status");}
  catch(Api.Rejected unavailable){
   if(unavailable.status==404||unavailable.status==405||unavailable.status==501)return "";
   throw unavailable;
  }
  if(!Boolean.TRUE.equals(info.opt("configured")))return "";
  for(String key:new String[]{"provider","model"})
   if(!(info.opt(key) instanceof String)||Api.strip(info.optString(key)).isEmpty())throw new IOException();
  return info.optString("provider")+"/"+info.optString("model");
 }
 JSONObject send(Api api,String provider,BooleanSupplier live)throws Exception{
  if(provider==null||Api.strip(provider).isEmpty())throw new IllegalArgumentException();
  synchronized(api){
   if(!live.getAsBoolean())throw new java.io.InterruptedIOException();
   if(!current(api.get("/api/auth/me"),thread,revision))throw new SecurityException();
   return api.postForm(path,live,"cloudConsent",provider,"q",question,"thread",thread,
                       "revision",revision,"requestId",id);
  }
 }
 boolean matches(JSONObject result){
  Object seq=result.opt("seq"),body=result.opt("reply");
  return (seq instanceof Integer||seq instanceof Long)
      &&((Number)seq).longValue()==Long.parseLong(revision)+1
      &&id.equals(result.opt("request_id"))&&question.equals(result.opt("question"))
      &&body instanceof String&&!Api.strip((String)body).isEmpty();
 }
}

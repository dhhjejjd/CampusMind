package app.campusmind.mobile;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.locks.Lock;
import java.util.concurrent.locks.ReentrantReadWriteLock;
import org.json.*;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Api {
 private static final String FORM="application/x-www-form-urlencoded;charset=UTF-8";
 final String base;
 volatile String token="";
 private final ReentrantReadWriteLock credentialLock=new ReentrantReadWriteLock();
 private static boolean debugHttp(URI u){
  if(!"http".equalsIgnoreCase(u.getScheme())||u.getPort()<1)return false;
  String h=u.getHost(); if(h==null)return false;
  return "127.0.0.1".equals(h)||"localhost".equalsIgnoreCase(h)||"10.0.2.2".equals(h);
 }
 Api(String address)throws Exception{
  URI u=new URI(address.trim());
  String host=u.getHost();
  if(host==null||u.getPort()==0||u.getPort()>65535||u.getUserInfo()!=null||u.getRawQuery()!=null||u.getFragment()!=null||!Arrays.asList("","/").contains(u.getRawPath())||
    !("https".equals(u.getScheme())||debugHttp(u))) throw new IOException();
  base=debugHttp(u)?"http://"+("localhost".equalsIgnoreCase(host)?"127.0.0.1":host)+":"+u.getPort()
                   :u.getScheme()+"://"+u.getRawAuthority();
 }
 // Match the service's String.strip() even on API 26, including full-width spaces.
 static String strip(String text){
  int start=0,end=text.length();
  while(start<end&&Character.isWhitespace(text.charAt(start)))start++;
  while(start<end&&Character.isWhitespace(text.charAt(end-1)))end--;
  return text.substring(start,end);
 }
 JSONObject get(String path)throws Exception{return request(false,path);}
 JSONObject post(String path,String... kv)throws Exception{return request(true,path,kv);}
 JSONObject postJson(String path,JSONObject body,java.util.function.BooleanSupplier current)throws Exception{
  renewIfDue();
  if(!current.getAsBoolean())throw new InterruptedIOException();
  return exchange("application/json;charset=UTF-8",path,body.toString().getBytes(UTF_8),current);
 }
 long refreshAt;
 JSONObject request(boolean post,String path,String... kv)throws Exception{
  // Serial refresh before dispatch. Never replay a write after an unknown outcome.
  if(post)return postForm(path,()->true,kv);
  renewIfDue();
  return exchange(null,path,null);
 }
 JSONObject postForm(String path,java.util.function.BooleanSupplier current,String... kv)throws Exception{
  if(!path.equals("/api/auth/logout")&&!path.equals("/api/auth/refresh"))renewIfDue();
  if(!current.getAsBoolean())throw new InterruptedIOException();
  return exchange(FORM,path,form(kv),current);
 }
 private static byte[] form(String... kv)throws Exception{
  StringJoiner j=new StringJoiner("&");
  for(int i=0;i<kv.length;i+=2)j.add(kv[i]+"="+URLEncoder.encode(kv[i+1],"UTF-8"));
  return j.toString().getBytes(UTF_8);
 }
 void renewIfDue()throws Exception{
  Lock read=credentialLock.readLock();read.lock();
  try{
   if(token.isEmpty()||System.nanoTime()<refreshAt)return;
  }finally{read.unlock();}
  Lock write=credentialLock.writeLock();
  // If a long request is still using the current token, defer rotation instead of
  // making later requests queue behind it. The old token remains valid until refresh.
  if(!write.tryLock())return;
  try{
   if(!token.isEmpty()&&System.nanoTime()>=refreshAt){
    String renewed=exchangeLocked(FORM,"/api/auth/refresh",new byte[0]).getString("token");
    token=renewed;refreshAt=System.nanoTime()+180_000_000_000L;
   }
  }finally{write.unlock();}
 }
 static final class RequestUnavailable extends SecurityException{}
 static final class Rejected extends IOException{
  final int status;
  Rejected(int status,String message){super(message);this.status=status;}
 }
 private JSONObject exchange(String contentType,String path,byte[] body)throws Exception{
  return exchange(contentType,path,body,()->true);
 }
 private JSONObject exchange(String contentType,String path,byte[] body,java.util.function.BooleanSupplier current)throws Exception{
  Lock read=credentialLock.readLock();read.lock();
  try{return exchangeLocked(contentType,path,body,current);}finally{read.unlock();}
 }
 private JSONObject exchangeLocked(String contentType,String path,byte[] body)throws Exception{
  return exchangeLocked(contentType,path,body,()->true);
 }
 private JSONObject exchangeLocked(String contentType,String path,byte[] body,java.util.function.BooleanSupplier current)throws Exception{
  boolean post=contentType!=null;
  HttpURLConnection h=(HttpURLConnection)new URL(base+path).openConnection();
  try{
   h.setConnectTimeout(7000);
   // A slow AI response must not hold a global client lock. Ordinary calls fail fast,
   // while the explicitly streaming AI endpoints get a bounded, independent budget.
   int readTimeout=path.startsWith("/api/attendance/")?6500:
     path.startsWith("/api/rounds")||path.equals("/compat/peer-study")?10000:
     path.startsWith("/api/ai/")||path.equals("/api/agent/chat/stream")?65000:15000;
   h.setReadTimeout(readTimeout);h.setRequestProperty("Cache-Control","no-store");h.setUseCaches(false);h.setInstanceFollowRedirects(false);
   if(!token.isEmpty())h.setRequestProperty("Authorization","Bearer "+token);
   if(post){
    h.setRequestMethod("POST");h.setRequestProperty("Content-Type",contentType);
    h.setFixedLengthStreamingMode(body.length);h.setDoOutput(true);
    try(OutputStream out=h.getOutputStream()){
     // Connection establishment can outlive the current page. Check again before writing the decision.
     if(!current.getAsBoolean())throw new InterruptedIOException();
     out.write(body);
    }
   }
   int status=h.getResponseCode();
   if(status==403&&"/compat/demand".equals(path))throw new RequestUnavailable();
   if(status==401||status==403)throw new SecurityException();
   if((status>=400&&status<500)||status==501){
    String error="";
    try(BufferedReader err=new BufferedReader(new InputStreamReader(h.getErrorStream(),UTF_8))){
     String line=err.readLine();
     if(line!=null&&line.length()<1024)error=new JSONObject(line).optString("error");
    }catch(Exception ignored){}
    throw new Rejected(status,error);
   }
   if(status!=200)throw new IOException();
   try(BufferedReader in=new BufferedReader(new InputStreamReader(h.getInputStream(),UTF_8))){
    if(post&&(path.equals("/compat/student-chat")||path.equals("/api/agent/chat/stream")))return readChat(in);
    StringBuilder b=new StringBuilder();String line;
    while((line=in.readLine())!=null){
     if(b.length()+line.length()>5000000)throw new IOException();
     b.append(line);
    }
    return new JSONObject(b.toString());
   }
  }finally{h.disconnect();}
 }
 // Bound the complete stream, including temporary status and delta frames.
 // Read in chunks so a missing line terminator cannot create an unbounded line.
 static JSONObject readChat(Reader input)throws Exception{
  int remaining=5_000_000;
  char[] chunk=new char[4096];
  StringBuilder line=new StringBuilder();
  for(int n;(n=input.read(chunk,0,Math.min(chunk.length,remaining+1)))!=-1;){
   for(int i=0;i<n;i++){
    if(--remaining<0)throw new IOException();
    if(chunk[i]!='\n'){line.append(chunk[i]);continue;}
    JSONObject answer=chatFrame(line);
    if(answer!=null)return answer;
    line.setLength(0);
   }
  }
  if(line.length()>0){
   JSONObject answer=chatFrame(line);
   if(answer!=null)return answer;
  }
  throw new IOException();
 }
 private static JSONObject chatFrame(StringBuilder line)throws Exception{
  if(line.indexOf("\u0000")>=0)throw new IOException();
  JSONTokener tokens=new JSONTokener(line.toString());
  JSONObject frame=new JSONObject(tokens);
  while(tokens.more()){
   char extra=tokens.next();
   if(extra!=' '&&extra!='\t'&&extra!='\r')throw new IOException();
  }
  if("error".equals(frame.opt("type")))throw new IOException();
  return "done".equals(frame.opt("type"))?frame.getJSONObject("data"):null;
 }
 void login(String user,String pass)throws Exception{
  Lock write=credentialLock.writeLock();write.lock();
  try{
   token=exchangeLocked(FORM,"/api/auth/login",form("user",user,"password",pass)).getString("token");
   refreshAt=System.nanoTime()+180_000_000_000L;
  }finally{write.unlock();}
 }
}

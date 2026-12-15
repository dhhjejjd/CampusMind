package app.campusmind.mobile;
import java.io.*;
import java.net.*;
import java.util.*;
import org.json.*;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Api {
 private static final String FORM="application/x-www-form-urlencoded;charset=UTF-8";
 final String base;
 volatile String token="";
 Api(String address)throws Exception{
  URI u=new URI(address.trim());
  String host=u.getHost();
  if(host==null||u.getUserInfo()!=null||u.getRawQuery()!=null||u.getFragment()!=null||!Arrays.asList("","/").contains(u.getPath())||
    !("https".equals(u.getScheme())||"http".equals(u.getScheme())&&Arrays.asList("127.0.0.1","10.0.2.2").contains(host))) throw new IOException();
  base=u.getScheme()+"://"+u.getRawAuthority();
 }
 JSONObject get(String path)throws Exception{return request(false,path);}
 JSONObject post(String path,String... kv)throws Exception{return request(true,path,kv);}
 synchronized JSONObject postJson(String path,JSONObject body,java.util.function.BooleanSupplier current)throws Exception{
  renewIfDue();
  if(!current.getAsBoolean())throw new InterruptedIOException();
  return exchange("application/json;charset=UTF-8",path,body.toString().getBytes(UTF_8),current);
 }
 long refreshAt;
 synchronized JSONObject request(boolean post,String path,String... kv)throws Exception{
  // Serial refresh before dispatch. Never replay a write after an unknown outcome.
  if(post)return postForm(path,()->true,kv);
  renewIfDue();
  return exchange(null,path,null);
 }
 synchronized JSONObject postForm(String path,java.util.function.BooleanSupplier current,String... kv)throws Exception{
  if(!path.equals("/api/auth/logout")&&!path.equals("/api/auth/refresh"))renewIfDue();
  if(!current.getAsBoolean())throw new InterruptedIOException();
  StringJoiner j=new StringJoiner("&");
  for(int i=0;i<kv.length;i+=2)j.add(kv[i]+"="+URLEncoder.encode(kv[i+1],"UTF-8"));
  return exchange(FORM,path,j.toString().getBytes(UTF_8),current);
 }
 synchronized void renewIfDue()throws Exception{
  if(!token.isEmpty()&&System.nanoTime()>=refreshAt){
   token=exchange(FORM,"/api/auth/refresh",new byte[0]).getString("token");
   refreshAt=System.nanoTime()+180_000_000_000L;
  }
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
  boolean post=contentType!=null;
  HttpURLConnection h=(HttpURLConnection)new URL(base+path).openConnection();
  try{
   h.setConnectTimeout(7000);h.setReadTimeout(path.startsWith("/api/attendance/")?6500:
     path.startsWith("/api/rounds")||path.equals("/peer-study.jsp")?10000:65000);h.setRequestProperty("Cache-Control","no-store");h.setUseCaches(false);h.setInstanceFollowRedirects(false);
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
   if(status==403&&"/demand.jsp".equals(path))throw new RequestUnavailable();
   if(status==401||status==403)throw new SecurityException();
   if(status>=400&&status<500){
    String error="";
    try(BufferedReader err=new BufferedReader(new InputStreamReader(h.getErrorStream(),UTF_8))){
     String line=err.readLine();
     if(line!=null&&line.length()<1024)error=new JSONObject(line).optString("error");
    }catch(Exception ignored){}
    throw new Rejected(status,error);
   }
   if(status!=200)throw new IOException();
   try(BufferedReader in=new BufferedReader(new InputStreamReader(h.getInputStream(),UTF_8))){
    StringBuilder b=new StringBuilder();String line;
    while((line=in.readLine())!=null){
     if(b.length()+line.length()>5000000)throw new IOException();
     if(path.equals("/student-chat.jsp")&&post){
      JSONObject frame=new JSONObject(line);
      if("done".equals(frame.optString("type")))return frame.getJSONObject("data");
     }else b.append(line);
    }
    return new JSONObject(b.toString());
   }
  }finally{h.disconnect();}
 }
 synchronized void login(String user,String pass)throws Exception{
  token=post("/api/auth/login","user",user,"password",pass).getString("token");
  refreshAt=System.nanoTime()+180_000_000_000L;
 }
}

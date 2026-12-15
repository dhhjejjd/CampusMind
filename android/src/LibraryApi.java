package app.campusmind.mobile;

import java.io.*;
import java.net.*;
import java.util.*;
import org.json.*;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Personal scope only. No document, preview, request URL or session is logged or cached. */
final class LibraryApi {
 static final int MAX=8*1024*1024;
 private static final String ROOT="/api/knowledge";
 private final Api api;
 LibraryApi(Api api){this.api=api;}
 static final class Issue extends IOException {
  Issue(String text){super(text);}
 }
 static byte[] read(InputStream in,int limit)throws IOException{
  if(in==null)throw new Issue("无法读取文件，请重新选择。");
  ByteArrayOutputStream out=new ByteArrayOutputStream();
  byte[] buf=new byte[16384];
  for(int n;(n=in.read(buf))!=-1;){
   if(n>limit-out.size())throw new Issue(limit==MAX?"文件超过 8 MB，请压缩后再试。":"响应过大，请使用网页端查看。");
   out.write(buf,0,n);
  }
  return out.toByteArray();
 }
 private String request(String method,String path,byte[] payload)throws Exception{
  synchronized(api){
   if(api.token.isEmpty())throw new SecurityException();
   api.renewIfDue();
   HttpURLConnection h=(HttpURLConnection)new URL(api.base+ROOT+path).openConnection();
   try{
    h.setConnectTimeout(7000);h.setReadTimeout(70000);h.setUseCaches(false);h.setInstanceFollowRedirects(false);
    h.setRequestMethod(method);h.setRequestProperty("Authorization","Bearer "+api.token);
    h.setRequestProperty("Cache-Control","no-store");
    if(payload!=null){
     h.setRequestProperty("Content-Type","application/octet-stream");
     h.setDoOutput(true);h.setFixedLengthStreamingMode(payload.length);
     try(OutputStream o=h.getOutputStream()){o.write(payload);}
    }
    int status=h.getResponseCode();
    switch(status){
     case 200:case 202:break;
     case 401:case 403:throw new SecurityException();
     case 404:throw new Issue(path.isEmpty()?"服务端未启用隐私库。":"未找到文档或该功能尚未开启。");
     case 409:throw new Issue("文档已更新，请刷新后重新核对。");
     case 413:throw new Issue("文件大小或个人容量超限，请先整理资料。");
     case 400:case 422:throw new Issue("服务端未接受该请求，请检查文档格式和文件名。");
     case 429:throw new Issue("操作频繁，请稍后刷新。");
     default:throw new Issue("服务暂不可用（"+status+"），请刷新核对后再操作。");
    }
    try(InputStream in=h.getInputStream()){return new String(read(in,4*1024*1024),UTF_8);}
   }finally{h.disconnect();}
  }
 }
 static String field(JSONObject row,String key){return row.isNull(key)?"":row.optString(key);}
 static String path(String id)throws Issue{
  if(!id.matches("[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}"))throw new Issue("文档标识异常，请刷新。");
  return "/personal/"+id;
 }
 private static String checked(JSONObject row)throws Exception{
  if(!"personal".equals(field(row,"scope")))throw new SecurityException();
  if(row.getLong("version")<1)throw new Issue("版本无效，请刷新。");
  return path(row.getString("id"));
 }
 static boolean matches(JSONObject row,String text){
  return (field(row,"name")+" "+field(row,"folder")+" "+field(row,"tags")).toLowerCase(Locale.ROOT).contains(text.trim().toLowerCase(Locale.ROOT));
 }
 List<JSONObject> list()throws Exception{
  JSONArray all=new JSONArray(request("GET","",null));
  List<JSONObject> rows=new ArrayList<>();
  for(int i=0;i<all.length();i++){
   JSONObject r=all.getJSONObject(i);
   if(!"personal".equals(field(r,"scope"))||"trash".equals(field(r,"state")))continue;
   checked(r);rows.add(r);
  }
  return rows;
 }
 JSONArray preview(JSONObject row)throws Exception{
  JSONArray refs=new JSONObject(request("GET",checked(row)+"/preview",null)).getJSONArray("sources");
  for(int i=0;i<refs.length();i++){
   JSONObject ref=refs.getJSONObject(i);
   if(!row.getString("id").equals(ref.getString("document"))||row.getLong("version")!=ref.getLong("version"))
    throw new Issue("引文与文档版本不符，已停止显示。请刷新列表。");
  }
  return refs;
 }
 static String format(String name)throws Issue{
  if(name.length()>180||!name.matches("(?i)[^/\\\\\\p{Cntrl}\\u202a-\\u202e]+\\.(pdf|docx?|xlsx?|txt|md)"))
   throw new Issue("请使用普通文件名，支持 PDF、Word、Excel、TXT、MD。");
  return name.substring(name.lastIndexOf('.')+1).toLowerCase(Locale.ROOT);
 }
 private void receipt(String json,String id,long prior)throws Exception{
  JSONObject ack=new JSONObject(json);
  if(!id.equals(ack.getString("document"))||ack.getLong("version")<=prior)
   throw new Issue("操作回执与预期不符，请先刷新核对。");
 }
 String upload(String name,byte[] bytes)throws Exception{
  if(bytes.length==0||bytes.length>MAX)throw new Issue("仅接受 1 字节至 8 MB 的文件。");
  String id=UUID.randomUUID().toString();
  receipt(request("PUT",path(id)+"?expectedVersion=0&format="+format(name)+"&name="+URLEncoder.encode(name,"UTF-8").replace("+","%20"),bytes),id,0);
  return id;
 }
 void delete(JSONObject row)throws Exception{
  long v=row.getLong("version");
  receipt(request("DELETE",checked(row)+"?expectedVersion="+v,null),row.getString("id"),v);
 }
}

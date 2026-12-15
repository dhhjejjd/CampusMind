package app.campusmind.mobile;

import com.sun.net.httpserver.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

/** Default is a synthetic fixture. --isolated is for a dedicated empty local test service only. */
public final class LibraryProbe {
 static final String ID="aca24f30-1860-42d6-bbb9-d64a34746707";
 static int mode=0;
 static final String ROOT="/api/knowledge",DOC=ROOT+"/personal/"+ID;
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 static void send(HttpExchange h,int status,String s)throws IOException{
  byte[] data=s.getBytes(StandardCharsets.UTF_8);
  h.sendResponseHeaders(status,data.length);h.getResponseBody().write(data);h.close();
 }
 static void handle(HttpExchange h)throws IOException{
  String p=h.getRequestURI().getPath(),q=h.getRequestURI().getRawQuery(),verb=h.getRequestMethod();
  try{
   if(p.equals("/api/auth/refresh")){send(h,200,"{\"token\":\"refreshed\"}");return;}
   check("Bearer refreshed".equals(h.getRequestHeaders().getFirst("Authorization")));
   if(mode==1){send(h,403,"{}");return;}
   if(mode==2){send(h,409,"{}");return;}
   if(mode==3){send(h,503,"{}");return;}
   if(verb.equals("GET")&&p.equals(ROOT)){
    JSONArray all=new JSONArray();
    for(String scope:new String[]{"personal","club","demo","personal"})
     all.put(new JSONObject().put("scope",scope).put("id",ID).put("version",2).put("name","Notes.md").put("folder","课堂").put("tags","演示").put("state",all.length()==3?"trash":"ready"));
    send(h,200,all.toString());return;
   }
   if(verb.equals("GET")&&p.equals(DOC+"/preview")){
    JSONObject source=new JSONObject().put("document",mode==5?"other":ID).put("version",mode==4?1:2).put("location","段落 1").put("text","合成内容");
    send(h,200,new JSONObject().put("sources",new JSONArray().put(source)).toString());return;
   }
   if(verb.equals("DELETE")&&p.equals(DOC)){
    check("expectedVersion=2".equals(q));
    send(h,202,new JSONObject().put("document",ID).put("version",3).toString());return;
   }
   if(verb.equals("PUT")&&p.startsWith(ROOT+"/personal/")){
    String id=p.substring(p.lastIndexOf('/')+1);
    UUID.fromString(id);
    check(q.equals("expectedVersion=0&format=md&name=%E6%A0%B7%E6%9C%AC%20A.md"));
    check(Arrays.equals(h.getRequestBody().readAllBytes(),new byte[]{1,2,3}));
    check("application/octet-stream".equals(h.getRequestHeaders().getFirst("Content-Type")));
    send(h,202,new JSONObject().put("document",id).put("version",1).toString());return;
   }
   send(h,400,"{}");
  }catch(Throwable ex){send(h,500,"{}");}
 }
 interface Test {void run()throws Exception;}
 static void reject(Class<? extends Throwable> kind,Test call)throws Exception{
  try{call.run();}catch(Exception ex){if(kind.isInstance(ex))return;throw ex;}
  throw new AssertionError();
 }
 static JSONObject find(LibraryApi docs,String id)throws Exception{
  for(JSONObject row:docs.list())if(id.equals(row.getString("id")))return row;
  return null;
 }
 static void isolated()throws Exception{
  URI base=new URI(Objects.requireNonNull(System.getenv("CM_BASE")));
  if(!"http".equals(base.getScheme())||!"127.0.0.1".equals(base.getHost())||base.getPort()<=1024||base.getPort()==18088||base.getPort()==18880||base.getPort()>65535)
   throw new IllegalArgumentException("Only an isolated loopback fixture is allowed");
  Api api=new Api(base.toString());
  api.login(Objects.requireNonNull(System.getenv("CM_USER")),Objects.requireNonNull(System.getenv("CM_PASSWORD")));
  try{
   check("student".equals(api.get("/api/auth/me").getString("role")));
   LibraryApi docs=new LibraryApi(api);
   if(!docs.list().isEmpty())throw new IllegalStateException("Isolated test requires empty personal scope");
   String marker="Mock"+UUID.randomUUID().toString().replace("-","");
   String id=docs.upload("合成测试 "+marker+".md",("# Synthetic fixture\n\n"+marker+" 测试片段。").getBytes(StandardCharsets.UTF_8));
   try{
    JSONObject row=null;
    for(int i=0;i<35;i++){
     row=find(docs,id);
     if(row!=null&&"ready".equals(row.optString("state")))break;
     Thread.sleep(1000);
    }
    check(row!=null&&"ready".equals(row.optString("state"))&&LibraryApi.matches(row,marker));
    JSONArray refs=docs.preview(row);
    check(refs.length()>0&&refs.getJSONObject(0).getString("text").contains(marker)&&!refs.getJSONObject(0).getString("location").isEmpty());
    if(System.getenv("CM_SECOND_USER")!=null){
     Api second=new Api(base.toString());
     second.login(System.getenv("CM_SECOND_USER"),System.getenv("CM_SECOND_PASSWORD"));
     try{
      LibraryApi other=new LibraryApi(second);
      check(find(other,id)==null);
      JSONObject target=row;
      try{check(other.preview(target).length()==0);}
      catch(SecurityException|LibraryApi.Issue e){check(e instanceof SecurityException||e.getMessage().startsWith("未找到文档"));}
      check(find(docs,id)!=null);
      System.out.println("PASS second student cannot list or preview first student document");
     }finally{second.post("/api/auth/logout");}
    }
    JSONObject stale=new JSONObject(row.toString()).put("version",row.getLong("version")+1);
    reject(LibraryApi.Issue.class,()->docs.delete(stale));
    check(find(docs,id)!=null);
    System.out.println("PASS isolated student upload, ready, metadata filter, citation, stale delete refusal");
   }finally{
    JSONObject mine=find(docs,id);
    if(mine!=null&&mine.getLong("version")==1&&LibraryApi.matches(mine,marker))docs.delete(mine);
    check(find(docs,id)==null);
    System.out.println("PASS isolated synthetic item absent after delete");
   }
  }finally{api.post("/api/auth/logout");}
 }
 public static void main(String[] args)throws Exception{
  if(args.length!=0){check(args.length==1&&args[0].equals("--isolated"));isolated();return;}
  HttpServer srv=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  srv.createContext("/",LibraryProbe::handle);srv.start();
  try{
   Api api=new Api("http://127.0.0.1:"+srv.getAddress().getPort());
   LibraryApi docs=new LibraryApi(api);
   reject(SecurityException.class,docs::list);
   api.token="synthetic";api.refreshAt=System.nanoTime()-1;
   List<JSONObject> list=docs.list();check(list.size()==1);
   JSONObject row=list.get(0);
   for(String term:new String[]{"NOTES","课堂","演示"})check(LibraryApi.matches(row,term));
   check(!LibraryApi.matches(row,"missing"));
   check(docs.preview(row).getJSONObject(0).getString("location").equals("段落 1"));
   docs.upload("样本 A.md",new byte[]{1,2,3});docs.delete(row);
   mode=1;reject(SecurityException.class,docs::list);
   mode=2;reject(LibraryApi.Issue.class,()->docs.delete(row));
   mode=3;reject(LibraryApi.Issue.class,docs::list);
   for(mode=4;mode<=5;mode++)reject(LibraryApi.Issue.class,()->docs.preview(row));
   reject(SecurityException.class,()->docs.delete(new JSONObject(row.toString()).put("scope","club")));
   reject(LibraryApi.Issue.class,()->LibraryApi.path("../x"));
   for(String name:new String[]{"../test.md","bad.exe","a\\b.txt","file\u202e.docx","a\nb.txt"})
    reject(LibraryApi.Issue.class,()->LibraryApi.format(name));
   reject(LibraryApi.Issue.class,()->LibraryApi.read(new ByteArrayInputStream(new byte[9]),8));
   reject(LibraryApi.Issue.class,()->docs.upload("空.txt",new byte[0]));
   System.out.println("PASS synthetic library: scoped list, filter, citations, PUT, DELETE, refresh, access, stale version, invalid files, unavailable");
  }finally{srv.stop(0);}
 }
}


package app.campusmind.mobile;
import java.nio.ByteBuffer;
import java.net.*;
import java.util.concurrent.atomic.AtomicInteger;
import com.sun.net.httpserver.HttpServer;

public final class SitePairTest {
 interface Check {void run()throws Exception;}
 static void reject(Check action)throws Exception{
  try{action.run();}catch(Exception expected){return;}
  throw new AssertionError("unexpected acceptance");
 }
 static void diagnosis(String url,String hint)throws Exception{
  try{SitePair.check(new URL(url));}
  catch(Exception failure){
   String message=SitePair.guidance(failure);
   require(message.contains(hint)&&!message.contains("private-detail"));return;
  }
  throw new AssertionError("unexpected probe success");
 }
 static void require(boolean v){if(!v)throw new AssertionError();}
 static HttpServer node(int id,AtomicInteger seen)throws Exception{
  HttpServer h=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  h.createContext("/",x->{
   if(!x.getRequestURI().toString().equals("/api/board")||x.getRequestHeaders().containsKey("Authorization")){x.sendResponseHeaders(400,-1);x.close();return;}
   seen.incrementAndGet();
   byte[] data=("{\"events\":[],\"updated\":1,\"node\":"+id+"}").getBytes(java.nio.charset.StandardCharsets.UTF_8);
   x.sendResponseHeaders(200,data.length);try(var o=x.getResponseBody()){o.write(data);}
  });h.start();return h;
 }
 static void switchPorts()throws Exception{
  AtomicInteger x=new AtomicInteger(),y=new AtomicInteger();
  HttpServer first=node(1,x),second=node(2,y);
  try{
   for(HttpServer h:new HttpServer[]{first,second,first}){
    String base=(h==first?"http://localhost:":"http://127.0.0.1:")+h.getAddress().getPort()+"/";
    SitePair.probe(base);
    if(new Api(base).get("/api/board").getInt("node")!=(h==first?1:2))throw new AssertionError("wrong node");
   }
   if(x.get()!=4||y.get()!=2)throw new AssertionError("unexpected count");
   System.out.println("PASS A-B-A public probe and client read, 6 requests, distinct loopback ports");
  }finally{first.stop(0);second.stop(0);}
 }
 static void reviewLogin() throws Exception {
  require(ReviewLogin.origin(new java.io.ByteArrayInputStream("https://Demo.Example.org:443/".getBytes()))
    .equals("https://demo.example.org"));
  for(String bad : new String[]{"","http://127.0.0.1:80","https://example.org/path","https://a.example.org?x=1",
    "https://"+"a".repeat(281)+".org"})
   reject(()->ReviewLogin.origin(new java.io.ByteArrayInputStream(bad.getBytes())));
  AtomicInteger logins=new AtomicInteger(),reads=new AtomicInteger();
  HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/", exchange->{
   String path=exchange.getRequestURI().getPath();
   int status=200;
   String body="{}";
   if(path.equals("/api/auth/login")&&exchange.getRequestMethod().equals("POST")){
    exchange.getRequestBody().readAllBytes();
    if(logins.incrementAndGet()==1)status=403;
    else body="{\"token\":\"test-session\"}";
   }else if(!"Bearer test-session".equals(exchange.getRequestHeaders().getFirst("Authorization")))status=401;
   else if(path.equals("/api/auth/me"))body="{\"user\":\"student\",\"role\":\"student\"}";
   else if(path.equals("/api/state")){
    int read=reads.incrementAndGet();
    if(read==1)status=503;
    else if(read==3)status=401;
    else body="{\"updated\":1,\"events\":[]}";
   }else status=404;
   byte[] bytes=body.getBytes(java.nio.charset.StandardCharsets.UTF_8);
   exchange.sendResponseHeaders(status,bytes.length);
   try(var stream=exchange.getResponseBody()){stream.write(bytes);}
  });
  server.start();
  try{
   Api api=new Api("http://127.0.0.1:"+server.getAddress().getPort());
   ReviewLogin login=new ReviewLogin(api,"student");
   reject(()->login.load("wrong"));
   require(!login.canReload()&&logins.get()==1);
   reject(()->login.load("test"));
   require(login.canReload()&&login.state==null&&reads.get()==1);
   login.load("");
   require(logins.get()==2&&login.identity!=null&&login.state!=null);
   reject(()->login.load(""));
   require(!login.canReload()&&api.token.isEmpty()&&logins.get()==2);
   System.out.println("PASS review origin, denied login, session reuse after a failed schedule read, expiry");
  }finally{server.stop(0);}
 }
 public static void main(String[] args)throws Exception{
  reviewLogin();
  switchPorts();
  require(SitePair.debugOrigin(" http://localhost:19088/ ").equals("http://127.0.0.1:19088"));
  require(SitePair.debugOrigin(SitePair.EMULATOR).equals(SitePair.EMULATOR));
  reject(()->SitePair.debugOrigin("https://school.example"));
  reject(()->SitePair.debugOrigin("http://192.168.0.1:8080"));
  require(SitePair.guidance(new javax.net.ssl.SSLHandshakeException("private-detail")).contains("证书"));
  require(SitePair.guidance(new SocketTimeoutException()).contains("超时"));
  require(SitePair.guidance(new UnknownHostException()).contains("域名"));
  require(SitePair.guidance(new ConnectException()).contains("端口"));
  final String base="https://school.example", label=SitePair.label(base);
  var matrix=QrCodec.encode(SitePair.TAG+base);
  ByteBuffer frame=ByteBuffer.allocate(640*640);
  for(int y=0;y<640;y++)for(int x=0;x<640;x++)frame.put((byte)(matrix.get(x,y)?0:255));
  frame.flip();
  require(base.equals(SitePair.scan(QrCodec.decode(frame,640,640,640))));
  require(base.equals(SitePair.verify("https://School.example:443/",label)));
  reject(()->SitePair.verify(base+":7443",label));
  reject(()->SitePair.verify("https://other.example",label));
  require(SitePair.debug("http://192.0.2.10:18088") == false);
  require(SitePair.debug("http://192.168.1.20:18088") == false);
  require(SitePair.debug("http://192.168.20:18088") == false);
  require(SitePair.debug("http://127.0.0.1:18088"));
  for(String bad:new String[]{"http://127.0.0.1:65536","http://10.0.2.2:8080/x",
      "http://localhost:0","http://127.0.0.1:9000/%2f","http://localhost:18088?x=1"}){
   require(!SitePair.debug(bad));
   reject(()->new Api(bad));
  }
  require(SitePair.debug("http://10.0.2.2:65535/"));
  require(new Api("http://LOCALHOST:19088/").base.equals("http://127.0.0.1:19088"));
  reject(()->SitePair.scan(base));
  for(String url:new String[]{SitePair.USB,"http://school.example","https://a@school.example",
    "https://school.example:65536","https://school.example:0","https://school.example/%2e",
    "https://school.example#key","https://school.example?q=value","https://school.example/x",
    "https://example.invalid\\@school.example","https://127.0.0.1"})
    reject(()->SitePair.scan(SitePair.TAG+url));
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  var reads=new AtomicInteger();
  server.createContext("/",x->{
   try{
    if(x.getRequestHeaders().containsKey("Authorization")||!x.getRequestMethod().equals("GET"))throw new AssertionError();
    String path=x.getRequestURI().getPath();
    if(path.matches("/(404|429|503)")){
     x.sendResponseHeaders(Integer.parseInt(path.substring(1)),-1);return;
    }
    if(path.equals("/redirect")){
     x.getResponseHeaders().add("Location","/ok");x.sendResponseHeaders(302,-1);return;
    }
    byte[] data=path.equals("/bad")?"{}".getBytes():path.equals("/limit")?new byte[2097153]:"{\"events\":[],\"updated\":1}".getBytes();
    if(path.equals("/malformed"))data="private-detail".getBytes();
    if(path.equals("/ok"))reads.incrementAndGet();
    x.sendResponseHeaders(200,data.length);x.getResponseBody().write(data);
   }finally{x.close();}
  });
  server.start();
  try{
   String site="http://127.0.0.1:"+server.getAddress().getPort();
   SitePair.check(new URL(site+"/ok"));
   diagnosis(site+"/redirect","跳转");
   diagnosis(site+"/bad","不匹配");
   diagnosis(site+"/malformed","不匹配");
   diagnosis(site+"/limit","不匹配");
   diagnosis(site+"/404","根地址");
   diagnosis(site+"/429","429");
   diagnosis(site+"/503","503");
   require(reads.get()==1);
  }finally{server.stop(0);}
  if(args.length>0)SitePair.probe(SitePair.USB);
  System.out.println("PASS site QR round trip, origin and independent code, bounded public GET, redirect and malformed response refused");
 }
}

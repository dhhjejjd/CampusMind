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
 static void require(boolean v){if(!v)throw new AssertionError();}
 public static void main(String[] args)throws Exception{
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
    if(path.equals("/redirect")){
     x.getResponseHeaders().add("Location","/ok");x.sendResponseHeaders(302,-1);return;
    }
    byte[] data=path.equals("/bad")?"{}".getBytes():path.equals("/limit")?new byte[2097153]:"{\"events\":[],\"updated\":1}".getBytes();
    if(path.equals("/ok"))reads.incrementAndGet();
    x.sendResponseHeaders(200,data.length);x.getResponseBody().write(data);
   }finally{x.close();}
  });
  server.start();
  try{
   String site="http://127.0.0.1:"+server.getAddress().getPort();
   SitePair.check(new URL(site+"/ok"));
   for(String suffix:new String[]{"/redirect","/bad","/limit"})reject(()->SitePair.check(new URL(site+suffix)));
   require(reads.get()==1);
  }finally{server.stop(0);}
  if(args.length>0)SitePair.probe(SitePair.USB);
  System.out.println("PASS site QR round trip, origin and independent code, bounded public GET, redirect and malformed response refused");
 }
}

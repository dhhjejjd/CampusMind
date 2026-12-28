package app.campusmind.mobile;

import com.sun.net.httpserver.HttpsConfigurator;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpsServer;
import java.net.*;
import java.nio.file.*;
import java.security.KeyStore;
import java.util.concurrent.atomic.AtomicInteger;
import javax.net.ssl.*;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Isolated JVM only. No device trust, system hosts or actual campus endpoints. */
public final class PortableOriginTest {
 static final class Node implements AutoCloseable {
  final HttpsServer server;
  final AtomicInteger reads=new AtomicInteger();
  final String origin;
  Node(String host, KeyStore trust, char[] fixturePass) throws Exception {
   this(host,trust,fixturePass,null);
  }
  Node(String host, KeyStore trust, char[] fixturePass, HttpHandler handler) throws Exception {
   Path keys=Path.of(host+".p12");
   int result=new ProcessBuilder(Path.of(System.getProperty("java.home"),"bin","keytool"+
     (java.io.File.separatorChar=='\\'?".exe":"")).toString(),"-genkeypair","-alias","site",
     "-keyalg","EC","-groupname","secp256r1","-keystore",keys.toString(),"-storetype","PKCS12",
     "-storepass:env","FIXTURE_PASS","-dname","CN="+host,"-ext","SAN=dns:"+host,"-validity","1")
     .inheritIO().start().waitFor();
   if(result!=0)throw new AssertionError("fixture certificate");
   KeyStore ks=KeyStore.getInstance(keys.toFile(),fixturePass);
   trust.setCertificateEntry(host,ks.getCertificate("site"));
   KeyManagerFactory km=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
   km.init(ks,fixturePass);
   SSLContext ctx=SSLContext.getInstance("TLS");
   ctx.init(km.getKeyManagers(),null,null);
   server=HttpsServer.create(new InetSocketAddress("127.0.0.1",0),0);
   server.setHttpsConfigurator(new HttpsConfigurator(ctx));
   if(handler!=null)server.createContext("/api/",handler);
   else server.createContext("/api/board",x->{
    try{
     if(x.getRequestHeaders().containsKey("Authorization")||!"GET".equals(x.getRequestMethod())){
      x.sendResponseHeaders(400,-1);return;
     }
     reads.incrementAndGet();
     byte[] body=("{\"events\":[],\"updated\":1,\"site\":\""+host+"\"}").getBytes(UTF_8);
     x.sendResponseHeaders(200,body.length);
     x.getResponseBody().write(body);
    }finally{x.close();}
   });
   origin="https://"+host+":"+server.getAddress().getPort();
   server.start();
  }
  public void close(){server.stop(0);}
 }
 static void trustFixture(KeyStore trust)throws Exception{
   var tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
   tm.init(trust);
   var tls=SSLContext.getInstance("TLS");
   tls.init(null,tm.getTrustManagers(),null);
   HttpsURLConnection.setDefaultSSLSocketFactory(tls.getSocketFactory());
 }
 public static void main(String[] args)throws Exception{
  var trust=KeyStore.getInstance("PKCS12");
  trust.load(null,null);
  char[] fixturePass=System.getenv("FIXTURE_PASS").toCharArray();
  try(Node a=new Node("a.campus.test",trust,fixturePass);Node b=new Node("b.campus.test",trust,fixturePass)){
   trustFixture(trust);
   for(Node n:new Node[]{a,b,a}){
    String site=SitePair.verify(SitePair.scan(SitePair.TAG+n.origin+"/"),SitePair.label(n.origin));
    SitePair.probe(site);
    if(!new URI(site).getHost().equals(new Api(site).get("/api/board").getString("site")))
     throw new AssertionError("wrong site");
   }
   try{
    SitePair.probe(a.origin.replace("a.campus.test","b.campus.test"));
    throw new AssertionError("wrong TLS name accepted");
   }catch(SSLHandshakeException expected){
    if(!(expected.getCause() instanceof java.security.cert.CertificateException))throw expected;
   }
   if(a.reads.get()!=4||b.reads.get()!=2)throw new AssertionError("unexpected request count");
   System.out.println("PASS HTTPS A-B-A, 6 public GETs, mismatched certificate rejected before HTTP");
  }
 }
}

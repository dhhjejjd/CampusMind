package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpRequest;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class CloudGatewayTest {
    private static HttpRequest request(URI uri,String body){
        return HttpRequest.newBuilder(uri).timeout(Duration.ofSeconds(3))
            .header("Content-Type","application/json")
            .POST(HttpRequest.BodyPublishers.ofString(body,StandardCharsets.UTF_8)).build();
    }

    @Test void stringAndStreamCallsReuseOneConnectionAndPreserveResponses()throws Exception{
        var calls=new AtomicInteger();
        var ports=ConcurrentHashMap.<Integer>newKeySet();
        var http=HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(),0),0);
        http.createContext("/",exchange->{
            calls.incrementAndGet();
            ports.add(exchange.getRemoteAddress().getPort());
            exchange.getRequestBody().readAllBytes();
            boolean stream="/stream".equals(exchange.getRequestURI().getPath());
            int status=stream?429:503;
            byte[] bytes=(stream?"stream-body":"string-body").getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type","text/plain; charset=utf-8");
            exchange.sendResponseHeaders(status,bytes.length);
            try(var out=exchange.getResponseBody()){out.write(bytes);}
        });
        http.start();
        try{
            URI root=URI.create("http://127.0.0.1:"+http.getAddress().getPort());
            var text=CloudGateway.sendString(request(root.resolve("/string"),"one"));
            assertEquals(503,text.statusCode());
            assertEquals("string-body",text.body());

            var stream=CloudGateway.sendStream(request(root.resolve("/stream"),"two"));
            assertEquals(429,stream.statusCode());
            try(var body=stream.body()){
                assertEquals("stream-body",new String(body.readAllBytes(),StandardCharsets.UTF_8));
            }

            assertEquals(2,calls.get());
            assertEquals(1,ports.size(),"string and streaming calls should reuse the shared pooled client");
        }finally{http.stop(0);}
    }
}

package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.time.Duration;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ModelServiceTest {
    private static HttpServer server(int status,String payload,AtomicInteger calls,Set<Integer> ports)throws Exception{
        var result=HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(),0),0);
        result.createContext("/api/generate",exchange->{
            calls.incrementAndGet();
            ports.add(exchange.getRemoteAddress().getPort());
            exchange.getRequestBody().readAllBytes();
            byte[] bytes=payload.getBytes(java.nio.charset.StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type","application/json");
            exchange.sendResponseHeaders(status,bytes.length);
            try(var out=exchange.getResponseBody()){out.write(bytes);}
        });
        result.start();
        return result;
    }

    @Test void sequentialModelCallsReuseOneConnection()throws Exception{
        var calls=new AtomicInteger();
        var ports=ConcurrentHashMap.<Integer>newKeySet();
        var http=server(200,"{\"response\":\"ok\",\"done\":true}",calls,ports);
        try{
            var endpoint=URI.create("http://127.0.0.1:"+http.getAddress().getPort()+"/api/generate");
            var body=Map.<String,Object>of("prompt","test","stream",false);
            var first=ModelService.post(endpoint,body,Duration.ofSeconds(3));
            var second=ModelService.post(endpoint,body,Duration.ofSeconds(3));
            assertEquals(200,first.statusCode());
            assertEquals(first.body(),second.body());
            assertEquals(2,calls.get());
            assertEquals(1,ports.size(),"sequential calls should reuse the pooled HTTP connection");
        }finally{http.stop(0);}
    }

    @Test void nonSuccessStatusFailsBeforeResponseParsing()throws Exception{
        var calls=new AtomicInteger();
        var ports=ConcurrentHashMap.<Integer>newKeySet();
        var http=server(503,"{\"error\":\"busy\"}",calls,ports);
        try{
            var endpoint=URI.create("http://127.0.0.1:"+http.getAddress().getPort()+"/api/generate");
            var error=assertThrows(IOException.class,()->ModelService.post(endpoint,Map.of("prompt","test"),Duration.ofSeconds(3)));
            assertEquals("模型服务返回 HTTP 503",error.getMessage());
            assertEquals(1,calls.get());
        }finally{http.stop(0);}
    }

    @Test void syncAndAsyncRequestsShareOneConnection()throws Exception{
        var calls=new AtomicInteger();
        var ports=ConcurrentHashMap.<Integer>newKeySet();
        var http=server(200,"{\"response\":\"ok\",\"done\":true}",calls,ports);
        try{
            var endpoint=URI.create("http://127.0.0.1:"+http.getAddress().getPort()+"/api/generate");
            var body=Map.<String,Object>of("prompt","test","stream",false);
            var first=ModelService.post(endpoint,body,Duration.ofSeconds(3));
            var second=ModelService.sendAsync(ModelService.request(endpoint,body,Duration.ofSeconds(3))).get();
            assertEquals(200,first.statusCode());
            assertEquals(first.body(),second.body());
            assertEquals(2,calls.get());
            assertEquals(1,ports.size(),"sync and async calls should reuse the pooled HTTP connection");
        }finally{http.stop(0);}
    }
}

package campus.web;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.util.*;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.concurrent.*;
import java.util.concurrent.atomic.LongAdder;
import jakarta.servlet.http.HttpServletRequest;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v2/ops")
public class OpsController {
    public record Access(long time,String level,String route,long costMs,int status,String traceId){}
    private static final Deque<Access> recent=new ArrayDeque<>();
    private static final LongAdder requests=new LongAdder(),primary=new LongAdder(),replica=new LongAdder();
    public static synchronized void observe(String path,int status,long ms,String trace,String source){
        requests.increment();if("primary".equals(source))primary.increment();if("replica".equals(source))replica.increment();
        // Only retain route groups. Never collect account names, query strings, prompts or tokens.
        String route=path.startsWith("/api/knowledge/")?"/api/knowledge":path.startsWith("/api/v2/events/")?"/api/v2/events":
            path.matches("/(?:api/|compat/)?[A-Za-z-]{1,40}(?:\\.jsp)?")?path:"/other";
        recent.addFirst(new Access(System.currentTimeMillis(),status>=500?"ERROR":status>=400?"WARN":"INFO",route,ms,status,trace));
        while(recent.size()>250)recent.removeLast();
    }
    private final MeterRegistry registry;
    private final CampusRelay api;
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    public OpsController(MeterRegistry registry,CampusRelay api){this.registry=registry;this.api=api;}
    private static void allow(Identity.User u){Api.allow(u!=null&&Set.of("system","admin").contains(u.role())&&u.scope().isBlank());}
    private Object local(){
        Map<String,Object> m=new LinkedHashMap<>();m.put("node",System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat")));
        synchronized(OpsController.class){m.put("logs",List.copyOf(recent));}
        m.put("requests",requests.sum());m.put("primary",primary.sum());m.put("replica",replica.sum());
        for(String result:List.of("hit","miss")){var c=registry.find("campus.cache.lookups").tag("outcome",result).counter();m.put(result,c==null?0:c.count());}
        m.put("queue",null);
        if(api.broker!=null&&api.broker.isOpen())try(var ch=api.broker.createChannel()){
            m.put("queue",ch.queueDeclarePassive("campus.screen."+m.get("node")+".v2").getMessageCount());
        }catch(Exception ignored){}
        return m;
    }
    @GetMapping("/node") Object node(@AuthenticationPrincipal Identity.User u){allow(u);return local();}
    @GetMapping Object overview(@AuthenticationPrincipal Identity.User u,HttpServletRequest r){
        allow(u);if(Api.LOCAL)return List.of(local());
        var futures=List.of("web1","web2").stream().map(host->{
            var b=HttpRequest.newBuilder(URI.create("http://"+host+":8080/api/v2/ops/node")).timeout(Duration.ofSeconds(4)).header("Authorization",r.getHeader("Authorization"));
            if(r.getHeader("X-Campus-Grant")!=null)b.header("X-Campus-Grant",r.getHeader("X-Campus-Grant"));
            return client.sendAsync(b.GET().build(),HttpResponse.BodyHandlers.ofByteArray()).handle((resp,err)->{
                if(err==null&&resp.statusCode()==200)try{return (Object)Api.json.readTree(resp.body());}catch(Exception ignored){}
                return Map.of("node",host,"offline",true);
            });
        }).toList();return futures.stream().map(CompletableFuture::join).toList();
    }
}

package campus.web;

import campus.access.Identity;
import campus.infra.CampusRelay;
import campus.infra.HttpSupport;
import campus.infra.RequestMetrics;
import campus.infra.RuntimeSettings;
import io.micrometer.core.instrument.MeterRegistry;
import jakarta.servlet.http.HttpServletRequest;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import static campus.infra.HttpSupport.allow;

@RestController
@RequestMapping("/api/v2/ops")
public class OpsController {
    private final MeterRegistry registry;
    private final CampusRelay api;
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    public OpsController(MeterRegistry registry,CampusRelay api){this.registry=registry;this.api=api;}
    private static void allow(Identity.User u){HttpSupport.allow(u!=null&&Set.of("system","admin").contains(u.role())&&u.scope().isBlank());}
    private Object local(){
        var m=RequestMetrics.snapshot();
        for(String result:List.of("hit","miss")){var c=registry.find("campus.cache.lookups").tag("outcome",result).counter();m.put(result,c==null?0:c.count());}
        m.put("queue",null);
        if(api.broker!=null&&api.broker.isOpen())try(var ch=api.broker.createChannel()){
            m.put("queue",ch.queueDeclarePassive("campus.screen."+m.get("node")+".v2").getMessageCount());
        }catch(Exception ignored){}
        return m;
    }
    @GetMapping("/node") Object node(@AuthenticationPrincipal Identity.User u){allow(u);return local();}
    @GetMapping Object overview(@AuthenticationPrincipal Identity.User u,HttpServletRequest r){
        allow(u);if(RuntimeSettings.LOCAL)return List.of(local());
        var futures=List.of("web1","web2").stream().map(host->{
            var b=HttpRequest.newBuilder(URI.create("http://"+host+":8080/api/v2/ops/node")).timeout(Duration.ofSeconds(4)).header("Authorization",r.getHeader("Authorization"));
            if(r.getHeader("X-Campus-Grant")!=null)b.header("X-Campus-Grant",r.getHeader("X-Campus-Grant"));
            return client.sendAsync(b.GET().build(),HttpResponse.BodyHandlers.ofByteArray()).handle((resp,err)->{
                if(err==null&&resp.statusCode()==200)try{return (Object)HttpSupport.json.readTree(resp.body());}catch(Exception ignored){}
                return Map.of("node",host,"offline",true);
            });
        }).toList();return futures.stream().map(CompletableFuture::join).toList();
    }
}

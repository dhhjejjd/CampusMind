package campus.event;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.time.Duration;
import java.util.concurrent.ThreadLocalRandom;
import io.micrometer.core.instrument.MeterRegistry;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Component;

@Component
public class HotEvents {
    private final ObjectProvider<RedissonClient> clients;
    private final MeterRegistry metrics;
    public HotEvents(ObjectProvider<RedissonClient> clients,MeterRegistry metrics){this.clients=clients;this.metrics=metrics;}
    private String key(int id,boolean guest){return "campus:missing:"+id+":"+guest;}
    public boolean missing(int id,boolean guest){
        if(Api.LOCAL)return false;
        try{return clients.getObject().getBucket(key(id,guest),StringCodec.INSTANCE).isExists();}
        catch(RuntimeException e){count("unavailable");return false;}
    }
    public void absent(int id,boolean guest){
        if(!Api.LOCAL)try{clients.getObject().getBucket(key(id,guest),StringCodec.INSTANCE).set("1",Duration.ofSeconds(2));}
        catch(RuntimeException e){count("unavailable");}
    }
    public void invalidate(int id){
        if(!Api.LOCAL)try{clients.getObject().getKeys().delete(key(id,true),key(id,false));}
        catch(RuntimeException e){count("unavailable");}
    }
    public void count(String outcome){metrics.counter("campus.cache.lookups","outcome",outcome).increment();}
    public void delivered(){metrics.counter("campus.queue.deliveries").increment();}
}
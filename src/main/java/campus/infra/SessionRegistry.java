package campus.infra;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import org.springframework.stereotype.Component;
import org.springframework.beans.factory.ObjectProvider;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import java.time.Duration;

@Component
public class SessionRegistry {
    private static ObjectProvider<RedissonClient> clients;
    public SessionRegistry(ObjectProvider<RedissonClient> redis){clients=redis;}
    public static void issue(String digest,String uid){
        if(!Api.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).set(uid,Duration.ofHours(8));
    }
    public static boolean matches(String digest,String uid){
        return Api.LOCAL || uid.equals(clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).get());
    }
    public static void revoke(String digest){
        if(!Api.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).delete();
    }
}
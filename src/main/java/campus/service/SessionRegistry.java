package campus.service;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import org.springframework.stereotype.Component;
import org.springframework.beans.factory.ObjectProvider;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import java.time.Duration;

@Component
public class SessionRegistry {
    private static ObjectProvider<RedissonClient> clients;
    SessionRegistry(ObjectProvider<RedissonClient> redis){clients=redis;}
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
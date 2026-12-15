package campus;

import org.springframework.stereotype.Component;
import org.springframework.beans.factory.ObjectProvider;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import java.time.Duration;

@Component
class SessionRegistry {
    private static ObjectProvider<RedissonClient> clients;
    SessionRegistry(ObjectProvider<RedissonClient> redis){clients=redis;}
    static void issue(String digest,String uid){
        if(!Api.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).set(uid,Duration.ofHours(8));
    }
    static boolean matches(String digest,String uid){
        return Api.LOCAL || uid.equals(clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).get());
    }
    static void revoke(String digest){
        if(!Api.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).delete();
    }
}
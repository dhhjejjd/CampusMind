package campus.infra;

import java.time.Duration;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Component;

@Component
public class SessionRegistry {
    private final ObjectProvider<RedissonClient> clients;

    public static SessionRegistry from(jakarta.servlet.http.HttpServletRequest request) {
        return org.springframework.web.context.support.WebApplicationContextUtils
            .getRequiredWebApplicationContext(request.getServletContext()).getBean(SessionRegistry.class);
    }

    public SessionRegistry(ObjectProvider<RedissonClient> redis){clients=redis;}
    public void issue(String digest,String uid){
        if(!RuntimeSettings.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).set(uid,Duration.ofHours(8));
    }
    public boolean matches(String digest,String uid){
        return RuntimeSettings.LOCAL || uid.equals(clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).get());
    }
    public void revoke(String digest){
        if(!RuntimeSettings.LOCAL)clients.getObject().getBucket("campus:session:"+digest,StringCodec.INSTANCE).delete();
    }
}

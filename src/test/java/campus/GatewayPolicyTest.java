package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import com.rabbitmq.client.AMQP;
import com.rabbitmq.client.impl.LongStringHelper;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class GatewayPolicyTest {
    @Test void explicitNodeRetryBudget() {
        var props=new AMQP.BasicProperties.Builder().headers(Map.of("x-death",List.of(
            Map.of("queue",LongStringHelper.asLongString("node.retry"),"count",5L),
            Map.of("queue",LongStringHelper.asLongString("node"),"count",4L)))).build();
        assertEquals(4,CampusRelay.retryCount(props,"node"));
        assertEquals(0,CampusRelay.retryCount(props,"second"));
        assertEquals(0,CampusRelay.retryCount(new AMQP.BasicProperties(),"node"));
    }
    @Test void credentialRedactionIncludesAllThreeJwtSegments(){
        var value="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1MTIzIn0."+"a".repeat(43);
        assertFalse(Identity.safePrompt(value).contains("."));
        assertFalse(Identity.safePrompt(Identity.secret()).matches("[A-Za-z0-9_-]{43}"));
    }
}

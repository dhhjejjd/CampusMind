package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import static org.junit.jupiter.api.Assertions.*;
import java.net.ConnectException;
import org.junit.jupiter.api.Test;
import org.springframework.http.ResponseEntity;

class AiControllerTest {
    private static final class ProbeProxy extends AiGateway {
        private final ResponseEntity<byte[]> reply;
        private final Exception failure;
        ProbeProxy(ResponseEntity<byte[]> reply,Exception failure){this.reply=reply;this.failure=failure;}
        @Override ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent)throws Exception{
            if(failure!=null)throw failure;
            return reply;
        }
    }
    private static ResponseEntity<byte[]> json(int status,String value){
        return ResponseEntity.status(status).body(value.getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }
    @Test void connectionFailureFailsClosedAsUnavailable(){
        assertFalse(AiController.serviceReady(new ProbeProxy(null,new ConnectException("offline"))));
    }
    @Test void malformedOrUnreadyProbeFailsClosed(){
        assertFalse(AiController.serviceReady(new ProbeProxy(json(200,"{"),null)));
        assertFalse(AiController.serviceReady(new ProbeProxy(json(200,"{\"ready\":false}"),null)));
        assertFalse(AiController.serviceReady(new ProbeProxy(json(503,"{\"ready\":true}"),null)));
        assertTrue(AiController.serviceReady(new ProbeProxy(json(200,"{\"ready\":true}"),null)));
    }
}

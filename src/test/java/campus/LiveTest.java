package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import jakarta.websocket.*;
import java.lang.reflect.Proxy;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class LiveTest {
    private static <T> T stub(Class<T> type,java.lang.reflect.InvocationHandler handler){
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},handler));
    }
    @Test void coalescesWhileBusyAndClosesOnDeliveryFailure(){
        var messages=new ArrayList<String>();
        var pending=new ArrayDeque<SendHandler>();
        var remote=stub(RemoteEndpoint.Async.class,(obj,method,args)->{
            if(method.getName().equals("sendText")){
                messages.add((String)args[0]);
                pending.add((SendHandler)args[1]);
            }
            return null;
        });
        var session=stub(Session.class,(obj,method,args)->switch(method.getName()){
            case "getAsyncRemote" -> remote;
            case "hashCode" -> System.identityHashCode(obj);
            case "equals" -> obj==args[0];
            default -> null;
        });
        var endpoint=new Live();
        endpoint.open(session);
        try{
            for(int i=0;i<100;i++)Live.changed();
            endpoint.heartbeat(session,"ping");
            assertEquals(List.of("refresh"),messages);
            pending.remove().onResult(new SendResult());
            assertEquals(List.of("refresh","pong"),messages);
            pending.remove().onResult(new SendResult());
            assertEquals(List.of("refresh","pong","refresh"),messages);
            pending.remove().onResult(new SendResult(new java.io.IOException()));
            assertFalse(Live.peers.containsKey(session));
            Live.changed();
            assertEquals(3,messages.size());
        }finally{endpoint.close(session);}
    }
}

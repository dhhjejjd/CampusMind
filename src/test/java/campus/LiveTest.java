package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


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

    @Test void rejectsConnectionsAfterConfiguredLimit(){
        var first=stub(Session.class,(obj,method,args)->switch(method.getName()){
            case "hashCode" -> System.identityHashCode(obj);
            case "equals" -> obj==args[0];
            default -> null;
        });
        var second=stub(Session.class,(obj,method,args)->switch(method.getName()){
            case "hashCode" -> System.identityHashCode(obj);
            case "equals" -> obj==args[0];
            default -> null;
        });
        boolean registered;
        boolean rejected;
        try{
            var register=Live.class.getDeclaredMethod("register",Session.class,int.class);
            register.setAccessible(true);
            registered=(Boolean)register.invoke(null,first,1);
            rejected=(Boolean)register.invoke(null,second,1);
        }catch(ReflectiveOperationException error){throw new AssertionError(error);}
        try{
            assertTrue(registered);
            assertFalse(rejected);
            assertEquals(1,Live.peers.size());
        }finally{Live.peers.remove(first);Live.peers.remove(second);}
    }
}

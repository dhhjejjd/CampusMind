package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import jakarta.websocket.*;
import java.lang.reflect.Proxy;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class LiveTest {
    private static <T> T stub(Class<T> type,java.lang.reflect.InvocationHandler handler){
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},handler));
    }
    private static int limit(String raw){
        try{
            var method=Live.class.getDeclaredMethod("parseLimit",String.class);
            method.setAccessible(true);
            return (Integer)method.invoke(null,raw);
        }catch(ReflectiveOperationException error){throw new AssertionError(error);}
    }
    private static boolean register(Session session,int limit){
        try{
            var method=Live.class.getDeclaredMethod("register",Session.class,int.class);
            method.setAccessible(true);
            return (Boolean)method.invoke(null,session,limit);
        }catch(ReflectiveOperationException error){throw new AssertionError(error);}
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

    @Test void invalidConnectionLimitsFallBackToSafeDefault(){
        assertEquals(256,limit(null));
        assertEquals(256,limit(""));
        assertEquals(256,limit("  "));
        assertEquals(256,limit("oops"));
        assertEquals(256,limit("15"));
        assertEquals(16,limit("16"));
        assertEquals(4096,limit("4096"));
        assertEquals(256,limit("4097"));
    }

    @Test void concurrentRegistrationNeverExceedsLimit() throws Exception {
        int limit=16, attempts=64;
        var sessions=new ArrayList<Session>();
        for(int i=0;i<attempts;i++){
            sessions.add(stub(Session.class,(obj,method,args)->switch(method.getName()){
                case "hashCode" -> System.identityHashCode(obj);
                case "equals" -> obj==args[0];
                default -> null;
            }));
        }
        var ready=new CountDownLatch(attempts);
        var start=new CountDownLatch(1);
        ExecutorService pool=Executors.newFixedThreadPool(attempts);
        try{
            for(var session:sessions)pool.submit(()->{
                ready.countDown();
                try{start.await();}catch(InterruptedException interrupted){Thread.currentThread().interrupt();}
                register(session,limit);
            });
            assertTrue(ready.await(5,TimeUnit.SECONDS));
            start.countDown();
            pool.shutdown();
            assertTrue(pool.awaitTermination(5,TimeUnit.SECONDS));
        }finally{pool.shutdownNow();Live.peers.clear();}
        assertTrue(Live.peers.size()<=limit);
    }
}

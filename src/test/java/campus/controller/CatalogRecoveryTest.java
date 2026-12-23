package campus.controller;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.sql.SQLException;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class CatalogRecoveryTest {
    @Test void lostConfirmRollsBackAndRedeliversSameId() throws Exception {
        var ids=new java.util.ArrayList<String>();
        com.rabbitmq.client.Channel channel=(com.rabbitmq.client.Channel)java.lang.reflect.Proxy.newProxyInstance(
            getClass().getClassLoader(),new Class[]{com.rabbitmq.client.Channel.class},(target,method,args)->{
                switch(method.getName()){
                    case "basicPublish" -> {
                        var props=(com.rabbitmq.client.AMQP.BasicProperties)args[2];
                        assertEquals(2,props.getDeliveryMode().intValue());
                        ids.add(props.getMessageId());
                    }
                    case "waitForConfirmsOrDie" -> {
                        if(ids.size()==2)throw new java.util.concurrent.TimeoutException();
                    }
                    default -> throw new AssertionError(method.getName());
                }
                return null;
            });
        try(var c=java.sql.DriverManager.getConnection("jdbc:h2:mem:outbox205;MODE=MySQL;DATABASE_TO_LOWER=TRUE");
            var statement=c.createStatement()){
            statement.execute("CREATE TABLE outbox(id INT PRIMARY KEY,event_id INT,action VARCHAR(32),sent INT)");
            statement.execute("INSERT INTO outbox VALUES(1,11,'/create',0),(2,12,'/create',0)");
            c.setAutoCommit(false);
            assertThrows(java.util.concurrent.TimeoutException.class,()->CampusRelay.publishPending(c,channel));
            c.rollback();
            CampusRelay.publishPending(c,channel);
            c.commit();
            CampusRelay.publishPending(c,channel);
            assertEquals(List.of("1","2","1","2"),ids);
            try(var r=statement.executeQuery("SELECT COUNT(*) FROM outbox WHERE sent=1")){
                assertTrue(r.next());assertEquals(2,r.getInt(1));
            }
        }
    }
    @Test void onlyConnectionFailuresRetryAndEveryCallProbesReplica(){
        class Fake extends CatalogService {
            int tries, fallbacks;
            Fake(){super(null);}
            public List<Map<String,Object>> history(){
                if(++tries==1)throw new IllegalStateException(new SQLException("offline","08006"));
                if(tries==3)throw new IllegalArgumentException("bad filter");
                return List.of(Map.of("id",2));
            }
            public List<Map<String,Object>> primaryHistory(){fallbacks++;return List.of(Map.of("id",1));}
        }
        Fake fake=new Fake();
        var api=new CatalogController(fake);
        var first=api.history();
        assertEquals("primary",first.getHeaders().getFirst("X-Read-Source"));
        assertEquals("no-store",first.getHeaders().getCacheControl());
        assertEquals(1,first.getBody().get(0).get("id"));
        assertEquals(2,api.history().getBody().get(0).get("id"));
        assertThrows(IllegalArgumentException.class,api::history);
        assertEquals(1,fake.fallbacks);
        assertFalse(CatalogController.unavailable(new SQLException("bad SQL","42000")));
    }
}

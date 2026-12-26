package campus;

import campus.access.Identity;
import campus.booking.TicketActions;
import campus.booking.Workflow;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.nio.file.*;
import java.sql.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.*;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.now;
import static org.junit.jupiter.api.Assertions.*;

class TicketActionsTest {
    private final String db="jdbc:h2:mem:t"+UUID.randomUUID()+";MODE=MySQL;DATABASE_TO_LOWER=TRUE;LOCK_TIMEOUT=5000";
    private Connection c;
    private final Identity.User student=new Identity.User("a","student","a","","");

    @BeforeEach void setup() throws Exception {
        c=DriverManager.getConnection(db);
        for(String sql:Files.readAllLines(Path.of("init.sql")))
            if(sql.matches("CREATE TABLE (IF NOT EXISTS )?(events|tickets|notices|outbox|campus_time_action|project_team|project_member)\\(.*"))
                change(c,sql);
        change(c,"INSERT INTO events(id,title,place,capacity,phase,starts,deadline,ends,offer_seconds) VALUES(1,'test','体育馆',1,'live',?,?,?,120)",now()-50,now()-100,now()+3600);
        change(c,"INSERT INTO tickets(id,event_id,student,state,token) VALUES(5,1,'a','booked','one'),(6,1,'b','waiting','two')");
        Identity.active.set(student);
        c.setAutoCommit(false);
    }
    @AfterEach void cleanup() throws Exception { Identity.active.remove(); c.close(); }

    static HttpServletRequest request(Map<String,String> params){
        return (HttpServletRequest)Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class},(o,m,args)->switch(m.getName()){
                case "getParameter" -> params.get(args[0]);
                case "getMethod" -> "POST";
                default -> null;
            });
    }
    Map<String,Object> mine() throws SQLException { return TicketActions.mine(c,"a",now(),true).get(0); }
    Map<String,String> snapshot() throws SQLException {
        var t=mine();
        return new HashMap<>(Map.of("actionVersion","1","revision",t.get("revision").toString(),
            "ticketId",t.get("ticket_id").toString(),"ticketState",t.get("state").toString(),"expires",t.get("expires").toString()));
    }
    void apply(String op,Map<String,String> fields) throws Exception {
        Workflow.apply(c,request(fields),"/"+op,"a",1);
    }

    @Test void boundaries() {
        var booked=new TicketActions(1,1,"booked",0,2,"live",100,false);
        assertEquals("",booked.denial(false,99));
        assertEquals("活动已结束",booked.denial(false,100));
        var offered=new TicketActions(1,1,"offered",95,2,"live",100,false);
        for(boolean confirm:List.of(false,true)){
            assertTrue(offered.denial(confirm,94).isEmpty());
            assertFalse(offered.denial(confirm,95).isEmpty());
            for(String phase:List.of("ended","cancelled","draft"))
                assertFalse(new TicketActions(1,1,"offered",130,2,phase,100,false).denial(confirm,94).isEmpty());
        }
    }

    @Test void afterStartRefundAndPromotionAreAtomic() throws Exception {
        assertEquals(true,mine().get("canCancel"));
        assertEquals(false,mine().get("canConfirm"));
        apply("cancel",snapshot());
        assertTrue(TicketActions.mine(c,"a",now(),true).isEmpty());
        var offer=TicketActions.mine(c,"b",now(),true).get(0);
        assertEquals("offered",offer.get("state"));
        assertEquals(true,offer.get("canConfirm"));
        assertEquals(true,offer.get("canCancel"));
        assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of()));
        assertEquals(1,rows(c,"SELECT id FROM notices").size());
    }

    @Test void noDowngradeOrStaleSnapshot() throws Exception {
        var expected=snapshot();
        for(String key:expected.keySet()){
            var invalid=new HashMap<>(expected);invalid.remove(key);
            assertThrows(IllegalArgumentException.class,()->apply("cancel",invalid),key);
        }
        for(String key:expected.keySet()){
            var invalid=new HashMap<>(expected);invalid.put(key,"42");
            assertThrows(IllegalArgumentException.class,()->apply("cancel",invalid),key);
        }
        change(c,"UPDATE events SET revision=revision+1 WHERE id=1");
        assertThrows(IllegalArgumentException.class,()->apply("cancel",expected));
        assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of("ticketId","6")));
        apply("cancel",Map.of("ticketId","5"));
        assertTrue(TicketActions.mine(c,"a",now(),true).isEmpty());
    }

    @Test void staleOfferCannotCancelConfirmedSeat() throws Exception {
        change(c,"UPDATE tickets SET state='offered',expires=? WHERE id=5",now()+100);
        var expected=snapshot();
        change(c,"UPDATE tickets SET expires=expires+1 WHERE id=5");
        assertThrows(IllegalArgumentException.class,()->apply("confirm",expected));
        var pending=snapshot();
        apply("confirm",pending);
        assertThrows(IllegalArgumentException.class,()->apply("confirm",pending));
        assertThrows(IllegalArgumentException.class,()->apply("cancel",pending));
        assertEquals("booked",mine().get("state"));
        assertEquals(0L,mine().get("expires"));
    }

    @Test void evenLegacyRequestsMustRespectLatestRule() throws Exception {
        for(String state:List.of("in","offered")){
            change(c,"UPDATE tickets SET state=?,expires=? WHERE id=5",state,now()-1);
            assertEquals(false,mine().get("canCancel"));
            assertFalse(mine().get("cancelReason").toString().isEmpty());
            assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of()));
            assertThrows(IllegalArgumentException.class,()->apply("confirm",Map.of()));
        }
        change(c,"UPDATE tickets SET state='booked',expires=0 WHERE id=5");
        change(c,"UPDATE events SET ends=? WHERE id=1",now());
        assertEquals(false,mine().get("canCancel"));
        assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of()));
        assertEquals("booked",mine().get("state"));
    }

    @Test void delegatedGateCannotManageOwnSeat() throws Exception {
        Identity.active.set(new Identity.User("a","gate","a","1",""));
        var t=TicketActions.mine(c,"a",now(),false).get(0);
        assertEquals(false,t.get("canCancel"));
        assertEquals(false,t.get("canConfirm"));
        assertEquals("请切换回学生身份",t.get("cancelReason"));
        assertThrows(SecurityException.class,()->apply("cancel",Map.of()));
    }

    @Test void leaderMustDisbandFirst() throws Exception {
        change(c,"INSERT INTO project_team VALUES('t',1,'test','a',3,'forming',1)");
        change(c,"INSERT INTO project_member VALUES(1,'a','t')");
        assertEquals(false,mine().get("canCancel"));
        assertTrue(mine().get("cancelReason").toString().contains("解散"));
        assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of()));
        change(c,"DELETE FROM project_team WHERE id='t'");
        apply("cancel",Map.of());
    }

    @Test void oldAssistantIntentCannotReleaseChangedSeat() throws Exception {
        change(c,"UPDATE tickets SET state='offered',expires=? WHERE id=5",now()+80);
        var prepared=(Map<?,?>)AccountActions.handle(c,request(Map.of("action","cancel","id","1")),"prepareAction",student);
        assertEquals(mine().get("expires"),prepared.get("expires"));
        apply("confirm",snapshot());
        assertThrows(IllegalArgumentException.class,()->apply("cancel",Map.of("intent",prepared.get("code").toString())));
        assertEquals("booked",mine().get("state"));
        var fresh=(Map<?,?>)AccountActions.handle(c,request(Map.of("action","cancel","id","1")),"prepareAction",student);
        apply("cancel",Map.of("intent",fresh.get("code").toString()));
        assertTrue(rows(c,"SELECT * FROM campus_time_action").isEmpty());
    }

    @Test void raceBetweenConfirmAndDeclineCommitsOnce() throws Exception {
        change(c,"UPDATE tickets SET state='offered',expires=? WHERE id=5",now()+100);
        var expected=snapshot(); c.commit();
        var ready=new CyclicBarrier(2);
        var pool=Executors.newFixedThreadPool(2);
        try {
            var futures=new ArrayList<Future<Boolean>>();
            for(String action:List.of("/cancel","/confirm")) futures.add(pool.submit(()->{
                Identity.active.set(student);
                try(Connection con=DriverManager.getConnection(db)){
                    con.setAutoCommit(false);
                    ready.await(5,TimeUnit.SECONDS);
                    try {
                        Workflow.apply(con,request(expected),action,"a",1);
                        con.commit();
                        return true;
                    } catch(IllegalArgumentException rejected) {
                        con.rollback();
                        return false;
                    }
                } finally {Identity.active.remove();}
            }));
            boolean cancelled=futures.get(0).get(10,TimeUnit.SECONDS);
            assertNotEquals(cancelled,futures.get(1).get(10,TimeUnit.SECONDS));
            assertEquals(1,Workflow.occupied(c,1));
            assertEquals(cancelled,TicketActions.mine(c,"a",now(),true).isEmpty());
            assertEquals(cancelled?"offered":"waiting",TicketActions.mine(c,"b",now(),true).get(0).get("state"));
        } finally {pool.shutdownNow();}
    }
}

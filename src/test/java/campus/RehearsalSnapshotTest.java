package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.UUID;
import org.junit.jupiter.api.*;
import static campus.venue.RehearsalSnapshot.*;
import static org.junit.jupiter.api.Assertions.*;

class RehearsalSnapshotTest {
    private Connection db;
    private final Identity.User club = new Identity.User("host","club","host","","session");
    @BeforeEach void setup() throws Exception {
        db = DriverManager.getConnection("jdbc:h2:mem:"+UUID.randomUUID()+";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        try(var s=db.createStatement()){
            s.execute("CREATE TABLE events(id INT PRIMARY KEY,owner VARCHAR,phase VARCHAR,revision INT,starts BIGINT,ends BIGINT,capacity INT)");
            RoundService.schema(db);
            s.execute("CREATE TABLE outbox(id BIGINT PRIMARY KEY,event_id INT,action VARCHAR)");
            s.execute("INSERT INTO events VALUES(1,'host','live',3,90,200,9)");
            s.execute("CREATE TABLE tickets(id BIGINT,event_id INT,student VARCHAR,state VARCHAR,expires BIGINT)");
            s.execute("INSERT INTO tickets VALUES(1,1,'aa','booked',0),(2,1,'bb','in',0),(3,1,'cc','offered',103),"
                    +"(4,1,'dd','offered',100),(5,1,'ee','waiting',0),(6,1,'ff','booked',0),(7,1,'gg','booked',0)");
            s.execute("CREATE TABLE project_member(event_id INT,student VARCHAR,team VARCHAR)");
            s.execute("INSERT INTO project_member VALUES(1,'aa','pair'),(1,'bb','pair'),(1,'ff','open')");
            s.execute("CREATE TABLE project_team(id VARCHAR,event_id INT,stage VARCHAR,revision INT,capacity INT,leader VARCHAR)");
            s.execute("INSERT INTO project_team VALUES('pair',1,'ready',2,2,'aa'),('open',1,'forming',1,4,'ff')");
        }
    }
    @AfterEach void close() throws Exception {db.close();}

    @Test void fixedAndActiveReservationsExpireWithoutChangingTickets() throws Exception {
        var roster=read(db,1,3,club,100);
        assertEquals(103,roster.validUntil());
        var plan=preview(roster,3,1);
        assertEquals(4,plan.booked());
        assertEquals(1,plan.offered());
        assertEquals(1,plan.arrived());
        assertEquals(1,plan.waiting());
        assertEquals(4,plan.groups());
        assertEquals(3,plan.fixed());
        assertEquals(2,plan.teams());
        assertEquals(java.util.List.of(new Proposal(4,1)),plan.proposals());
        var blocked=preview(roster,2,9);
        assertFalse(blocked.feasible());
        assertEquals(1,blocked.fixedShortage());
        assertTrue(blocked.proposals().isEmpty());
        assertEquals(roster.snapshot(),read(db,1,3,club,102).snapshot());
        var expired=read(db,1,3,club,103);
        assertNotEquals(roster.snapshot(),expired.snapshot());
        assertEquals(0,expired.offered());
        assertEquals(2,Api.rows(db,"SELECT id FROM tickets WHERE state='offered'").size());
    }

    @Test void snapshotTracksIdentityEvenIfTotalsMatch() throws Exception {
        var original=read(db,1,3,club,100);
        Api.change(db,"UPDATE tickets SET id=101 WHERE id=7");
        var sameCount=read(db,1,3,club,100);
        assertNotEquals(original.snapshot(),sameCount.snapshot());
        assertEquals(original.booked(),sameCount.booked());
        Api.change(db,"UPDATE project_team SET revision=revision+1");
        assertNotEquals(sameCount.snapshot(),read(db,1,3,club,100).snapshot());
        Api.change(db,"DELETE FROM tickets WHERE id=2");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
    }

    @Test void invalidMembershipCannotBeUsedToSplitOrAssign() throws Exception {
        Api.change(db,"UPDATE project_team SET leader='cc' WHERE id='pair'");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
        Api.change(db,"UPDATE project_team SET leader='aa',capacity=1 WHERE id='pair'");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
        Api.change(db,"UPDATE project_team SET capacity=2 WHERE id='pair'");
        Api.change(db,"UPDATE project_team SET stage='ready' WHERE id='open'");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
        Api.change(db,"UPDATE project_team SET stage='forming' WHERE id='open'");
        Api.change(db,"UPDATE tickets SET state='offered', expires=103 WHERE id=6");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
    }

    @Test void scopeAndLifecycle() throws Exception {
        assertThrows(SecurityException.class,()->read(db,1,3,new Identity.User("helper","club","host","","s"),100));
        assertThrows(SecurityException.class,()->read(db,1,3,new Identity.User("host","club","host","1","s"),100));
        assertThrows(Changed.class,()->read(db,1,2,club,100));
        assertThrows(Changed.class,()->read(db,1,3,club,200));
        Api.change(db,"UPDATE events SET phase='cancelled'");
        assertThrows(Changed.class,()->read(db,1,3,club,100));
    }
}

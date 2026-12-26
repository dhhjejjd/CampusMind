package campus;

import campus.access.Identity;
import campus.booking.Workflow;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.infra.Values;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.nio.file.*;
import java.sql.*;
import java.util.*;
import org.junit.jupiter.api.*;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.now;
import static org.junit.jupiter.api.Assertions.*;

class VenueImpactTest {
    private final Identity.User club=new Identity.User("organizer","club","organizer","","");
    private final Identity.User admin=new Identity.User("director","admin","director","","");
    private final long start=now()+7200, end=start+3600;
    private Connection c;
    private PlanReview.Network network;
    @BeforeEach void setup() throws Exception {
        c=DriverManager.getConnection("jdbc:h2:mem:v"+UUID.randomUUID()+";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        for(String sql:Files.readString(Path.of("init.sql")).split(";")){
            if(sql.strip().matches("(?s)CREATE TABLE (IF NOT EXISTS )?(events|tickets|campus_venues|event_resource|event_shift|venue_changes|change_receipts|move_answers|move_previews|calendar_lock|notices|event_room)\\s*\\(.*"))
                change(c,sql.strip());
        }
        network=new PlanReview.Network(json.readTree(Path.of("src/main/webapp/assets/campus-geo.json").toFile()));
        change(c,"INSERT INTO calendar_lock VALUES (1)");
        change(c,"INSERT INTO campus_venues VALUES('a','体育馆',120,'投影','open','',1),('b','图书馆总馆',120,'投影','open','',1),('c','讲堂群',120,'投影','open','',1)");
        event(1,"体育馆",start,end,"organizer");
        event(2,"体育馆",start-3600,start-900,"organizer");
        event(3,"讲堂群",start-7200,start-4800,"otherClub");
        c.setAutoCommit(false);
        Identity.active.set(club);
    }
    private void event(int id,String place,long a,long b,String who)throws SQLException{
        change(c,"INSERT INTO events(id,title,place,capacity,phase,owner,starts,ends) VALUES(?,'private-title',?,110,'live',?,?,?)",id,place,who,a,b);
    }
    private void tickets(int src,int n,String state)throws SQLException {
        for(int i=1;i<=n;i++)change(c,"INSERT INTO tickets(event_id,student,state,token) VALUES(?,?,?,?)",src,"private-member"+i,state,UUID.randomUUID().toString());
    }
    private JsonNode simulate(Identity.User who)throws SQLException{
        return json.valueToTree(VenueImpact.compare(c,1,who,1,"投影",now(),network));
    }
    private static HttpServletRequest request(Map<String,String> form){
        return (HttpServletRequest)Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),new Class<?>[]{HttpServletRequest.class},
                (p,m,a)->m.getName().equals("getParameter")?form.get(a[0]):null);
    }
    private long count(String table)throws SQLException{return Values.number(rows(c,"SELECT COUNT(*) n FROM "+table).get(0),"n");}
    @AfterEach void close()throws Exception{Identity.active.remove();c.close();}

    @Test void exactThresholdAndRealNetwork()throws Exception{
        tickets(1,10,"booked");tickets(2,10,"in");
        var response=simulate(club);
        var opts=response.path("scenarios");
        assertEquals(4,opts.size());
        assertEquals("current",opts.get(0).get("kind").asText());
        assertEquals(10,opts.get(0).at("/impact/assessed").asInt());
        assertEquals(0,opts.get(0).at("/impact/conflicts").intValue());
        assertEquals(10,opts.get(1).at("/impact/newConflicts").asInt());
        assertEquals(10,opts.get(2).at("/impact/conflicts").asInt());
        assertEquals("delay",opts.get(3).get("kind").asText());
        assertEquals(start+1200,opts.get(3).get("starts").asLong());
        assertTrue(opts.get(1).path("canPreview").asBoolean());
        assertFalse(opts.get(3).path("canPreview").asBoolean());
        assertFalse(response.toString().contains("private-"));
        assertEquals(0,count("move_previews"));assertEquals(0,count("venue_changes"));assertEquals(0,count("notices"));
        assertEquals(20,count("tickets"));
    }
    @Test void suppressedIfAnySingleSmallTransition()throws Exception{
        tickets(1,9,"booked");
        assertTrue(simulate(club).at("/scenarios/0/impact").isNull());
        tickets(2,9,"booked");
        for(int i=10;i<=30;i++)change(c,"INSERT INTO tickets(event_id,student,state,token) VALUES(1,?,'in',?)","person"+i,UUID.randomUUID().toString());
        for(var v:simulate(club).path("scenarios"))assertTrue(v.get("impact").isNull());
    }
    @Test void dataBoundToAuthorizedRoles()throws Exception{
        tickets(1,10,"booked");tickets(3,10,"booked");tickets(2,10,"waiting");
        var owned=simulate(club);
        assertEquals("owned",owned.path("scope").asText());
        assertEquals(10,owned.at("/scenarios/0/impact/unknown").asInt());
        assertTrue(owned.at("/scenarios/0/impact/conflicts").isNull());
        var campus=simulate(admin);
        assertEquals("campus",campus.path("scope").asText());
        assertEquals(10,campus.at("/scenarios/0/impact/assessed").asInt());
        assertFalse(campus.at("/scenarios/1/canPreview").asBoolean());
        for(var outsider:List.of(Identity.PUBLIC,new Identity.User("student","student","organizer","",""),
                new Identity.User("otherClub","club","otherClub","",""),new Identity.User("staff","gate","organizer","organizer",""),
                new Identity.User("staff","admin","staff","fake","")))
            assertThrows(SecurityException.class,()->simulate(outsider));
        var delegated=simulate(new Identity.User("member","club","organizer","organizer",""));
        assertTrue(delegated.at("/scenarios/0/impact").isNull());
    }
    @Test void delayStaffingResourcesAndCapacity()throws Exception{
        change(c,"UPDATE campus_venues SET seats=99,availability='maintenance',equipment='' WHERE id='b'");
        change(c,"INSERT INTO event_resource VALUES(1,'device','camera',?,?),(3,'device','camera',?,?)",start,end,end,end+300);
        change(c,"INSERT INTO event_shift VALUES('a',1,'private-member','duty',?,?,'accepted',1),('b',3,'private-member','duty',?,?,'pending',1)",start,end,end,end+300);
        var opts=simulate(club).path("scenarios");
        assertEquals("c",opts.get(1).path("venueId").asText());
        assertEquals(3,opts.get(2).path("blockers").size());
        assertFalse(opts.get(2).path("canPreview").asBoolean());
        assertTrue(opts.get(3).path("blockers").toString().contains("排班"));
        assertTrue(opts.get(3).path("blockers").toString().contains("设备"));
        assertFalse(opts.toString().contains("private-member"));
    }
    @Test void venueConflictDoesNotExposeEventName()throws Exception{
        event(4,"讲堂群",start,end,"otherClub");
        var opts=simulate(club).path("scenarios");
        assertEquals("场地时段冲突",opts.get(2).at("/blockers/0").asText());
        assertFalse(opts.toString().contains("private-title"));
    }
    @Test void stalePreviewAndSubmitFailWithoutChanges()throws Exception{
        assertThrows(VenueImpact.Changed.class,()->VenueImpact.compare(c,1,club,2,"",now(),network));
        for(var fields:List.of(Map.of("venue","b","revision","1"),Map.of("venue","b","revision","1","venueVersion","3"),
                Map.of("venue","b","revision","2","venueVersion","1"))) {
            assertThrows(VenueImpact.Changed.class,()->VenueDirectory.preview(c,request(fields),1,"organizer"));
        }
        assertEquals(0,count("move_previews"));
        var before=preview();
        change(c,"UPDATE campus_venues SET version=version+1 WHERE id='b'");
        assertThrows(IllegalArgumentException.class,()->VenueDirectory.submit(c,request(Map.of("preview",before)),"organizer",1));
        assertEquals(0,count("venue_changes"));
    }
    private String preview()throws Exception{
        var fields=Map.of("venue","b","revision","1","venueVersion","1","needs","投影");
        var preview=(Map<?,?>)VenueDirectory.preview(c,request(fields),1,"organizer");
        return preview.get("preview").toString();
    }
    @Test void simulationToApprovedMoveIsExplicitAndIdempotent()throws Exception{
        tickets(1,10,"booked");
        assertTrue(simulate(club).at("/scenarios/1/canPreview").asBoolean());
        var submit=request(Map.of("preview",preview()));
        VenueDirectory.submit(c,submit,"organizer",1);
        VenueDirectory.submit(c,submit,"organizer",1);
        assertEquals(1,count("venue_changes"));assertEquals(0,count("notices"));
        String batch=rows(c,"SELECT id FROM venue_changes").get(0).get("id").toString();
        var approve=request(Map.of("batch",batch));
        assertThrows(SecurityException.class,()->VenueAgent.apply(c,approve,"/venueApprove","organizer",1));
        Identity.active.set(admin);
        VenueAgent.apply(c,approve,"/venueApprove","director",1);
        VenueAgent.apply(c,approve,"/venueApprove","director",1);
        assertEquals(10,count("notices"));assertEquals(10,count("change_receipts"));
        assertEquals("图书馆总馆",Workflow.event(c,1).get("place"));
        assertEquals(2,Values.number(Workflow.event(c,1),"revision"));
    }
    @Test void absentRoutesAndTiedStopsCannotBeCountedAsSafe()throws Exception{
        tickets(1,10,"booked");tickets(2,10,"in");
        network=new PlanReview.Network(json.createObjectNode());
        var alternative=simulate(club).at("/scenarios/1");
        assertEquals(10,alternative.at("/impact/unknown").asInt());
        assertTrue(alternative.at("/impact/conflicts").isNull());
        assertTrue(alternative.at("/impact/newConflicts").isNull());
        assertTrue(alternative.at("/impact/resolved").isNull());
        event(4,"讲堂群",start-3600,start-900,"organizer");
        tickets(4,10,"booked");
        for(var opt:simulate(club).path("scenarios")){
            assertEquals(10,opt.at("/impact/unknown").asInt());
            assertTrue(opt.at("/impact/conflicts").isNull());
        }
    }
    @Test void thousandTicketsDeduplicatedAcrossThreeEvents()throws Exception{
        change(c,"UPDATE campus_venues SET seats=1100");
        change(c,"UPDATE events SET capacity=1000");
        event(4,"讲堂群",end+7200,end+8100,"organizer");
        change(c,"UPDATE events SET capacity=1000 WHERE id=4");
        try(var p=c.prepareStatement("INSERT INTO tickets(event_id,student,state,token) VALUES(?,?,'booked',?)")){
            for(int i=0;i<1000;i++)for(int event:List.of(1,2,4)){
                p.setInt(1,event);p.setString(2,"private-member"+i);
                p.setString(3,UUID.randomUUID().toString());p.addBatch();
            }
            p.executeBatch();
        }
        var response=simulate(club);
        for(var opt:response.path("scenarios")){
            assertEquals(1000,opt.at("/impact/sample").asInt());
            assertEquals(1000,opt.at("/impact/assessed").asInt());
        }
        assertEquals(1000,response.at("/scenarios/1/impact/newConflicts").asInt());
        assertFalse(response.toString().contains("private-"));
        assertEquals(3000,count("tickets"));
    }
}

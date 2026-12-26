package campus;

import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import jakarta.servlet.ServletContext;
import java.lang.reflect.Proxy;
import java.nio.file.*;
import java.sql.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import static campus.community.PersonalPlan.*;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static org.junit.jupiter.api.Assertions.*;

class PlanReviewTest {
    private static final Path MAP=Path.of("src/main/webapp/assets/campus-geo.json");
    private static final ServletContext CONTEXT=(ServletContext)Proxy.newProxyInstance(
        PlanReviewTest.class.getClassLoader(),new Class[]{ServletContext.class},(proxy,m,args)->{
            if(!m.getName().equals("getResourceAsStream")||!args[0].equals("/assets/campus-geo.json"))
                throw new UnsupportedOperationException();
            return Files.newInputStream(MAP);
        });

    private static Connection fixture()throws Exception{
        var c=DriverManager.getConnection("jdbc:h2:mem:"+UUID.randomUUID()+";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        change(c,"CREATE TABLE events(id INT PRIMARY KEY,title VARCHAR,place VARCHAR,phase VARCHAR,starts BIGINT,ends BIGINT,deadline BIGINT,capacity INT,revision INT)");
        change(c,"CREATE TABLE tickets(student VARCHAR,event_id INT,state VARCHAR,expires BIGINT)");
        change(c,"CREATE TABLE event_shift(student VARCHAR,event_id INT,stage VARCHAR,starts BIGINT,ends BIGINT)");
        change(c,"CREATE TABLE attendance_rule(event_id INT PRIMARY KEY,register_at BIGINT)");
        change(c,"INSERT INTO events VALUES (1,'A','体育馆','live',2000,2500,1900,10,1),(2,'B','图书馆总馆','live',3935,4300,3800,10,2),(3,'C','田径场','live',5000,5500,4900,10,3)");
        return c;
    }

    private static Snapshot save(Connection c,Snapshot before,Map<String,String> fields)throws Exception{
        return PersonalPlan.update(c,before,true,fields::get,1000);
    }

    @Test void preserveFrozenFieldsAndLocks()throws Exception{
        try(var c=fixture()){
            var empty=Snapshot.read("[]");
            assertEquals(15,empty.gap());
            assertFalse(empty.avoidSteps());
            assertTrue(empty.lockedIds().isEmpty());
            var initial=save(c,empty,Map.of("ids","1,2,3","versions","1,2,3","gap","8","avoidSteps","1","lockedIds","2,3"));
            var prior=Snapshot.read(json.writeValueAsString(initial));
            var legacy=Snapshot.read(json.writeValueAsString(initial.saved()));
            assertEquals(prior.saved(),legacy.saved());
            assertEquals(15,legacy.gap());
            change(c,"UPDATE events SET place='讲堂群',revision=7 WHERE id=2");
            change(c,"UPDATE events SET phase='cancelled' WHERE id=1");
            // Removal is permitted even when unrelated items are stale or eligibility is lost.
            var kept=PersonalPlan.update(c,prior,false,Map.of("ids","1,2","versions","1,2","preserve","1")::get,1000);
            assertEquals(prior.saved().subList(0,2),kept.saved());
            assertEquals(List.of(2),kept.lockedIds());
            assertEquals(8,kept.gap());
            assertTrue(kept.avoidSteps());
            var mixed=save(c,kept,Map.of("ids","2,3","versions","2,3","preserveIds","2"));
            assertEquals(prior.saved().get(1),mixed.saved().get(0));
            var confirmed=save(c,mixed,Map.of("ids","2","versions","7","lockedIds",""));
            assertEquals("讲堂群",confirmed.saved().get(0).get("place").asText());
            assertTrue(confirmed.lockedIds().isEmpty());
            var cleared=save(c,mixed,Map.of("ids","","versions","","preserve","1"));
            assertTrue(cleared.saved().isEmpty()&&cleared.lockedIds().isEmpty());
        }
    }

    @Test void duplicateWriteParametersCannotSelectAnEmptyFirstValue(){
        for(String field : List.of("ids","revision","expectedOwner","preserve"))
            assertThrows(IllegalArgumentException.class,()->PersonalPlan.checkWriteParameters(
                Map.of(field,new String[]{"","1"})));
        PersonalPlan.checkWriteParameters(Map.of("ids",new String[]{""}));
    }

    @Test void partialSyncCannotSilentlyClearAnotherDevicesPlan()throws Exception{
        try(var c=fixture()){
            var saved=save(c,Snapshot.read("[]"),Map.of("ids","1","versions","1","lockedIds","1",
                "journey","today||||walk|999"));
            for(var missing:List.of(Map.of("gap","8"),Map.of("avoidSteps","1"),
                    Map.of("ids","  "),Map.of("ids","\t","versions","","preserve","1"))){
                assertThrows(IllegalArgumentException.class,()->save(c,saved,missing));
            }
            // Legacy clients clear with an explicit empty string, without versions.
            var cleared=save(c,saved,Map.of("ids",""));
            assertTrue(cleared.saved().isEmpty());
            assertTrue(cleared.lockedIds().isEmpty());
            assertNull(cleared.journey());
        }
    }

    @Test void rejectInvalidPreservation()throws Exception{
        try(var c=fixture()){
            var before=save(c,Snapshot.read("[]"),Map.of("ids","1,2","versions","1,2"));
            for(var bad:List.of(
                Map.of("ids","1,3","versions","1,3","preserve","1"),
                Map.of("ids","2,1","versions","2,1","preserve","1"),
                Map.of("ids","2","preserve","1"),
                Map.of("ids","1","preserveIds","2","versions","1"),
                Map.of("ids","1,3","preserveIds","3","versions","1,3"),
                Map.of("ids","1,1","versions","1,1"),
                Map.of("ids","1","lockedIds","2"),
                Map.of("ids","1","gap","121"),
                Map.of("ids","1","avoidSteps","2")))
                assertThrows(IllegalArgumentException.class,()->save(c,before,bad));
            assertThrows(Conflict.class,()->save(c,before,Map.of("ids","2","versions","7","preserve","1")));
            assertThrows(Conflict.class,()->save(c,before,Map.of("ids","2","versions","1")));
        }
    }

    @Test void networkAndTimeLimits()throws Exception{
        var graph=json.readTree(MAP.toFile());var paths=new PlanReview.Network(graph);
        assertEquals(642,paths.meters("体育馆","图书馆总馆",false)); // 607 + 14 + 21
        assertEquals(-1,paths.meters("体育馆","图书馆总馆",true));
        assertEquals(303,paths.meters("南教楼","图书馆总馆",true)); // 278 + 4 + 21
        int ordinary=0,stepFree=0;
        for(var a:graph.path("pois"))
            for(var b:graph.path("pois")){
                var from=a.get("name").asText();var to=b.get("name").asText();
                if(from.equals(to))continue;
                if(paths.meters(from,to,false)>=0)ordinary++;
                if(paths.meters(from,to,true)>=0)stepFree++;
            }
        int n=graph.path("pois").size();
        assertTrue(n>=13,"keep all previously verified locations");
        assertEquals(n*(n-1),ordinary);
        // Only the sports hall remains disconnected when stairs are excluded.
        assertEquals((n-1)*(n-2),stepFree);
        for(var point:graph.path("pois")){
            var name=point.path("name").asText();
            if(!name.equals("体育馆"))assertEquals(-1,paths.meters(name,"体育馆",true));
        }
        var a=new PlanReview.Stop(1,"A","体育馆",55000,57590); // 23:59:50 in Shanghai
        var b=new PlanReview.Stop(2,"B","图书馆东馆",71989,75000);
        assertTrue(PlanReview.transfer(a,b,0,false,paths).contains("待核实"));
        assertNull(PlanReview.transfer(a,new PlanReview.Stop(2,"B","图书馆东馆",71990,75000),0,false,paths));
    }

    @Test void handoffExpiresAtFirstStartOrMidnightAndRespectsEligibility()throws Exception{
        try(var c=fixture()){
            var old=Snapshot.read("[]");
            var fields=Map.of("ids","1","versions","1","journey","tomorrow|下午|阅读|音乐|walk|999");
            var next=Snapshot.read(json.writeValueAsString(save(c,old,fields)));
            assertEquals("明天下午 · 阅读 · 避开音乐 · 少走路",next.journey().label());
            assertTrue(next.response(1,true,1999).containsKey("journey"));
            assertFalse(next.response(1,true,2000).containsKey("journey"));
            assertFalse(next.response(1,false,1000).containsKey("journey"));
            assertNull(save(c,next,Map.of("ids","","versions","","preserve","1")).journey());
            assertEquals(next.journey(),save(c,next,Map.of("ids","1","versions","1")).journey());
            assertNull(save(c,next,Map.of("ids","1","versions","1","journey","")).journey());
            assertNull(save(c,next,Map.of("ids","2","versions","2")).journey());
            assertThrows(Conflict.class,()->save(c,next,Map.of("ids","1","versions","2","journey",fields.get("journey"))));
            assertThrows(IllegalArgumentException.class,()->save(c,next,Map.of("ids","1","journey","today||free text||walk|995")));
            change(c,"UPDATE events SET starts=90000 WHERE id=1");
            var late=update(c,old,true,Map.of("ids","1","journey","today||||margin|57599")::get,57599);
            assertEquals(57600,late.journey().expires());
            assertThrows(Conflict.class,()->update(c,old,true,Map.of("ids","1","journey","today||||margin|57599")::get,57600));
            assertThrows(Conflict.class,()->save(c,next,Map.of("ids","1","journey","today||||walk|700")));
        }
    }

    @Test void scopedReviewAndTransferBoundary()throws Exception{
        try(var c=fixture()){
            var old=save(c,Snapshot.read("[]"),Map.of("ids","2","versions","2"));
            change(c,"INSERT INTO tickets VALUES ('me',1,'booked',0)");
            change(c,"INSERT INTO event_shift VALUES ('another',3,'accepted',3900,4050),('me',3,'pending',3900,4050)");
            var result=old.response(1,true);
            PlanReview.add(c,"me",old.saved(),true,15,false,1000,result,CONTEXT);
            assertEquals(Map.of(2,List.of()),result.get("risks")); // exact 535+900 seconds
            assertEquals(Map.of(2,2L),result.get("liveVersions"));
            PlanReview.add(c,"me",old.saved(),true,15,true,1000,result,CONTEXT);
            assertEquals(Map.of(2,List.of("跨馆路线待核实 · A")),result.get("risks"));
            change(c,"UPDATE events SET starts=3934,revision=3 WHERE id=2");
            change(c,"UPDATE event_shift SET stage='accepted' WHERE student='me'");
            PlanReview.add(c,"me",old.saved(),true,15,false,1000,result,CONTEXT);
            assertEquals(Map.of(2,List.of("时间已调整","与已接受岗位冲突","步行与缓冲不足（约需 24 分钟，间隔 23 分钟） · A")),result.get("risks"));
            change(c,"UPDATE tickets SET state='offered',expires=1000");
            PlanReview.add(c,"me",old.saved(),true,15,false,1000,result,CONTEXT);
            assertEquals(Map.of(2,List.of("时间已调整","与已接受岗位冲突")),result.get("risks"));
            change(c,"UPDATE events SET phase='cancelled' WHERE id=2");
            PlanReview.add(c,"me",old.saved(),true,15,false,1000,result,CONTEXT);
            assertEquals(Map.of(2,List.of("已关闭或不可见")),result.get("risks"));
            assertEquals(Map.of(2,0L),result.get("liveVersions"));
        }
    }
}

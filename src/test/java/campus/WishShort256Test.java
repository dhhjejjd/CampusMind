package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.study.StudyInput;
import campus.venue.*;
import campus.web.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class WishShort256Test {
    private static java.sql.Connection fixture() throws Exception {
        var c=DriverManager.getConnection("jdbc:h2:mem:;MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        try {
            change(c,"CREATE TABLE events(id INT PRIMARY KEY,place VARCHAR(100),starts BIGINT,ends BIGINT,phase VARCHAR(12))");
            change(c,"CREATE TABLE tickets(event_id INT,student VARCHAR(64),state VARCHAR(12),expires BIGINT)");
            for(String file:List.of("wishes.sql","study-help.sql")){
                String sql=Files.readString(Path.of("src/main/webapp/WEB-INF",file));
                for(String statement:sql.split(";"))if(!statement.isBlank())change(c,statement);
            }
            return c;
        } catch(Exception e){ c.close(); throw e; }
    }

    @Test void wishesFollowThePublishedTitlePolicyAndCheckCategoryOnlyForRestrictions() throws Exception {
        var w=new java.util.HashMap<String,Object>();
        w.put("closed",0);
        w.put("slot_b",Long.MAX_VALUE);
        for(String topic:List.of("boundary","containment","travel","literature")){
            String title=StudyMatch.title(topic);
            w.put("title",title);
            w.put("kind","工作坊");
            WishMix.describe(null,w,Identity.PUBLIC);
            assertEquals(topic,w.remove("mixTopic"));
            for(String cue:List.of("须到场","线 下","实 验","仅限现场","现场必修","签到","考勤","测验")){
                w.put("title",title+cue);
                w.put("kind","工作坊");
                WishMix.describe(null,w,Identity.PUBLIC);
                assertFalse(w.containsKey("mixTopic"));
                w.put("title",title);
                w.put("kind",cue);
                WishMix.describe(null,w,Identity.PUBLIC);
                assertFalse(w.containsKey("mixTopic"));
            }
        }
        w.put("title","答疑");
        w.put("kind","文献检索");
        WishMix.describe(null,w,Identity.PUBLIC);
        assertFalse(w.containsKey("mixTopic"));
    }

    @Test void changedMentorCalendarBlocksNewHoldsButKeepsManagement() throws Exception {
        try(var c=fixture()){
            change(c,"INSERT INTO peer_skill VALUES('help','m','boundary','approved',1,NULL)");
            change(c,"INSERT INTO peer_slot VALUES('slot','help',5000,1,0)");
            change(c,"INSERT INTO study_request VALUES('d','s','boundary','peer',100,5001,'active',NULL)");
            change(c,"INSERT INTO events VALUES(1,'v',5899,6200,'live')");
            change(c,"INSERT INTO tickets VALUES(1,'m','booked',301)");
            for(String state:List.of("booked","in","offered")){
                change(c,"UPDATE tickets SET state=?",state);
                assertFalse(PeerStudy.hasSupply(c,"s","boundary",5000,300));
                assertTrue(PeerStudy.visibleSlots(c,"s",300).isEmpty());
                assertEquals(true,PeerStudy.visibleSlots(c,"m",300).get(0).get("mine"));
                assertThrows(StudyInput.Changed.class,()->PeerStudy.hold(c,"s","h",300,"d","slot","boundary",5000));
                assertThrows(StudyInput.Changed.class,()->PeerStudy.hold(c,"s","h",300,null,"slot",null,0));
                assertTrue(rows(c,"SELECT id FROM peer_booking").isEmpty());
            }
            assertTrue(PeerStudy.hasSupply(c,"s","boundary",5000,301));
            assertEquals(1,PeerStudy.visibleSlots(c,"s",301).size());
            change(c,"UPDATE tickets SET state='booked'");
            change(c,"UPDATE events SET starts=5900");
            assertTrue(PeerStudy.hasSupply(c,"s","boundary",5000,300));
            change(c,"UPDATE events SET starts=4800,ends=5000");
            PeerStudy.hold(c,"s","h",300,"d","slot","boundary",5000);
            assertTrue(PeerStudy.sameBooking(c,"s","h",301,"d","slot","boundary",5000));
        }
    }

    @Test void previewRejectsClosedStartedAndUnavailableSlots() throws Exception {
        try(var c=fixture()){
            String id=UUID.randomUUID().toString();
            long start=700000, edge=start-7*86400;
            change(c,"INSERT INTO campus_wish VALUES(?,'s','t','k',1,2,1000,?,900,NULL,NULL,0,100)",id,start);
            change(c,"INSERT INTO wish_short VALUES(?,'s','boundary',?,100)",id,start);
            change(c,"INSERT INTO peer_skill VALUES('help','m','boundary','approved',1,NULL)");
            change(c,"INSERT INTO peer_slot VALUES('slot','help',?,1,0)",start);
            assertEquals("later",WishMix.preview(c,id,"s","boundary",start,edge));
            assertEquals("open",WishMix.preview(c,id,"s","boundary",start,edge+1));
            assertFalse(PeerStudy.hasSupply(c,"m","boundary",start,edge+1));
            assertThrows(WishPlanning.Changed.class,()->WishMix.preview(c,id,"s","boundary",start,start));
            assertThrows(WishPlanning.Changed.class,()->WishMix.preview(c,id,"s","boundary",start,start+1));
            change(c,"INSERT INTO events VALUES(1,'east',?,?, 'live')",start-1,start+1);
            change(c,"INSERT INTO tickets VALUES(1,'s','booked',0)");
            assertEquals("busy",WishMix.preview(c,id,"s","boundary",start,edge+1));
            change(c,"UPDATE tickets SET state='cancelled'");
            change(c,"UPDATE peer_skill SET state='revoked'");
            assertEquals("waiting",WishMix.preview(c,id,"s","boundary",start,edge+1));
            change(c,"UPDATE peer_skill SET state='approved'");
            change(c,"INSERT INTO peer_booking VALUES('booking','slot','other','d','held',?,?)",edge+30,edge);
            assertEquals("waiting",WishMix.preview(c,id,"s","boundary",start,edge+29));
            assertEquals("open",WishMix.preview(c,id,"s","boundary",start,edge+30));
            change(c,"UPDATE peer_slot SET closed=1");
            assertEquals("waiting",WishMix.preview(c,id,"s","boundary",start,edge+30));
        }
    }

    @Test void guidedHoldRequiresExactSlotChannelAndUnexpiredRequest() throws Exception {
        try(var c=fixture()){
            change(c,"INSERT INTO peer_skill VALUES('help','m','boundary','approved',1,NULL)");
            change(c,"INSERT INTO peer_slot VALUES('slot','help',5000,1,0)");
            change(c,"INSERT INTO study_request VALUES('d','s','boundary','peer',100,4999,'active',NULL)");
            for(int end:List.of(4999,5000)){
                change(c,"UPDATE study_request SET expires=?",end);
                assertThrows(SecurityException.class,()->PeerStudy.hold(c,"s","h",200,"d","slot","boundary",5000));
            }
            change(c,"UPDATE study_request SET expires=5001,channel='group'");
            assertThrows(SecurityException.class,()->PeerStudy.hold(c,"s","h",200,"d","slot","boundary",5000));
            change(c,"UPDATE study_request SET channel='peer'");
            assertThrows(StudyInput.Changed.class,()->PeerStudy.hold(c,"s","h",200,"d","slot","travel",5000));
            assertThrows(StudyInput.Changed.class,()->PeerStudy.hold(c,"s","h",200,"d","slot","boundary",5001));
            assertTrue(rows(c,"SELECT id FROM peer_booking").isEmpty());
            PeerStudy.hold(c,"s","h",200,"d","slot","boundary",5000);
            assertEquals(1,rows(c,"SELECT id FROM peer_booking WHERE state='held' AND expires=320").size());
            assertTrue(PeerStudy.coversStart(c,"d","s","boundary",5000));
            assertFalse(PeerStudy.coversStart(c,"d","s","travel",5000));
            assertFalse(PeerStudy.coversStart(c,"d","other","boundary",5000));
            assertTrue(PeerStudy.sameBooking(c,"s","h",319,"d","slot","boundary",5000));
            assertFalse(PeerStudy.sameBooking(c,"s","h",320,"d","slot","boundary",5000));
            change(c,"UPDATE study_request SET channel='group'");
            assertFalse(PeerStudy.coversStart(c,"d","s","boundary",5000));
            change(c,"UPDATE study_request SET channel='peer',expires=5000");
            assertFalse(PeerStudy.coversStart(c,"d","s","boundary",5000));
            change(c,"UPDATE study_request SET expires=5001,active_key=NULL");
            assertFalse(PeerStudy.coversStart(c,"d","s","boundary",5000));
        }
    }

    @Test void shortWindowUsesItsOwnAvailabilityAndDoesNotJoinFullHourQueue() throws Exception {
        try (var c=fixture()) {
            String id=UUID.randomUUID().toString();
            change(c,"INSERT INTO campus_wish VALUES(?,'s','t','k',1,2,1000,5000,900,NULL,NULL,0,100)",id);
            change(c,"INSERT INTO wish_short VALUES(?,'s','boundary',5000,100)",id);
            WishMix.reset(c,id,"s");
            WishMix.track(c,id,"s");
            assertEquals(1,rows(c,"SELECT 1 FROM wish_short").size());
            assertTrue(rows(c,"SELECT 1 FROM wish_wait").isEmpty());
            change(c,"INSERT INTO events VALUES(1,'west',5900,7200,'live')");
            change(c,"INSERT INTO tickets VALUES(1,'s','booked',0)");
            assertEquals(Set.of("s"),WishMix.busy(c,id,5000,3600,200,"west"));
            assertTrue(WishMix.busy(c,id,5000,900,200,"").isEmpty());
            change(c,"UPDATE events SET starts=5899");
            assertEquals(Set.of("s"),WishMix.busy(c,id,5000,900,200,""));
            change(c,"INSERT INTO demand_class VALUES(1,'boundary','digest',100)");
            assertEquals(Set.of("s"),WishMix.committed(c,id,"boundary",200));
            change(c,"UPDATE campus_wish SET slot_b=5500");
            assertTrue(WishMix.busy(c,id,5500,900,200,"").isEmpty());
            change(c,"UPDATE campus_wish SET slot_b=5000");
            change(c,"CREATE TABLE calendar_lock(id INT PRIMARY KEY)");
            change(c,"INSERT INTO calendar_lock VALUES(1)");
            StudyHelp.erase(c,"s");
            assertTrue(rows(c,"SELECT 1 FROM wish_short").isEmpty());
        }
    }
}

package campus;

import static org.junit.jupiter.api.Assertions.*;

import campus.booking.Workflow;
import com.fasterxml.jackson.databind.JsonNode;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class BookingEventJourneyTest extends BookingFixture {
    private int create(long starts) throws Exception {
        return post("host","create","title","自习分享会","place","报告厅","capacity",10,
                "starts",starts,"ends",starts+1200,"deadline",starts-60).path("id").asInt();
    }

    private JsonNode review(String actor, String action, int id, int revision) throws Exception {
        return post(actor,"auth/prepareReview","action",action,"id",id,"revision",revision);
    }

    private void approveStep(String actor, String action, int id, int revision) throws Exception {
        var preview = review(actor,action,id,revision);
        assertEquals(revision,preview.at("/event/revision").asInt());
        assertEquals(id,preview.at("/event/id").asInt());
        assertEquals(actor.equals("host") ? "draft" : "pending",preview.at("/event/phase").asText());
        assertTrue(preview.path("expires").asLong() > preview.path("issued").asLong());
        var code = preview.path("code").asText();
        assertTrue(post(actor,action,"intent",code,"id",id,"revision",revision).path("ok").asBoolean());
        assertEquals(0,count("campus_time_action WHERE subject_id=? AND kind=?",actor,action));
        assertThrows(IllegalArgumentException.class,
                () -> post(actor,action,"intent",code,"id",id,"revision",revision));
    }

    @Test
    void submitAndApproveAreBoundToVersionOwnerAndSingleUseIntent() throws Exception {
        assertThrows(IllegalArgumentException.class, () -> create(time+10799));
        int id = create(time+10800);
        assertTrue(id > 1);
        assertThrows(SecurityException.class, () -> review("a","submit",id,1));
        assertThrows(IllegalArgumentException.class, () -> review("host","submit",id,2));
        var discarded = review("host","submit",id,1).path("code").asText();
        post("host","auth/discardReview","intent",discarded);
        assertThrows(IllegalArgumentException.class,
                () -> post("host","submit","id",id,"intent",discarded,"revision",1));
        assertEquals("draft",value("phase FROM events WHERE id=?",id));
        approveStep("host","submit",id,1);
        assertThrows(SecurityException.class, () -> post("host","approve","id",id,"revision",2));
        approveStep("admin","approve",id,2);
        assertEquals(1,count("events WHERE id=? AND phase='live' AND revision=3",id));
        assertEquals(1,count("outbox WHERE event_id=? AND action='/approve'",id));
        var item = authRead("admin","reviewHistory").get(0);
        assertEquals(id,item.path("id").asInt());
        assertFalse(item.has("code"));
        assertThrows(IllegalArgumentException.class, () -> post("admin","auth/forgetReview",
                "id",id,"revision",1,"expires",item.path("expires").asLong()));
        post("admin","auth/forgetReview","id",id,"revision",2,"expires",item.path("expires").asLong());
        assertEquals(0,authRead("admin","reviewHistory").size());
        assertEquals(1,authRead("host","reviewHistory").size());
    }

    @Test
    void incompleteNoticeRollsBackDraftAndValidNoticeCommitsAttachedChecklist() throws Exception {
        Object[] args = {"noticePlan",1,"title","编程练习","place","报告厅","capacity",12,
                "starts",time+12000,"ends",time+14000,"deadline",time+11000,
                "noticeTeam",3,"noticePerGroup",1,"noticeAssistants",2,"noticeDevices",3};
        var ex = assertThrows(IllegalArgumentException.class, () -> post("host","create",args));
        assertTrue(ex.getMessage().contains("电脑不足"));
        assertEquals(1,count("events"));
        assertEquals(0,count("outbox"));
        assertEquals(0,count("canvas_object"));
        args[args.length-1] = 4;
        int id = post("host","create",args).path("id").asInt();
        assertEquals(3,count("canvas_object WHERE event_id=? AND stage='待办'",id));
        assertEquals(3,count("canvas_history WHERE actor='host' AND revision=1"));
        assertEquals(1,count("outbox WHERE event_id=? AND action='/create'",id));
    }

    @Test
    void rejectedDraftRequiresCurrentVersionAndWithdrawalIsFinal() throws Exception {
        int id = create(time+14400);
        approveStep("host","submit",id,1);
        assertThrows(IllegalArgumentException.class, () -> post("admin","reject","id",id,"revision",1));
        post("admin","reject","id",id,"revision",2,"reason","缩减人数");
        assertEquals(1,count("notices WHERE event_id=? AND student='host' AND body LIKE '%缩减人数'",id));
        assertThrows(IllegalArgumentException.class,
                () -> post("host","edit","id",id,"revision",2,"place","报告厅","capacity",8));
        post("host","edit","id",id,"revision",3,"place","报告厅","capacity",8);
        assertEquals(1,count("events WHERE id=? AND capacity=8 AND revision=4 AND phase='rejected'",id));
        post("host","withdraw","id",id);
        assertThrows(IllegalArgumentException.class, () -> post("host","withdraw","id",id));
        assertEquals(1,count("events WHERE id=? AND phase='cancelled'",id));
    }

    @Test
    void onlyAdminCanExpandPublishedEventAndEndReleasesResources() throws Exception {
        ticket("a","booked");
        ticket("b","waiting");
        sql.update("INSERT INTO event_resource VALUES(1,'venue','报告厅',?,?)",time+7200,time+10800);
        assertThrows(SecurityException.class, () -> post("host","edit","place","报告厅","capacity",2));
        assertThrows(IllegalArgumentException.class, () -> post("admin","edit","place","报告厅","capacity",41));
        post("admin","edit","place","报告厅","capacity",2);
        assertEquals("offered",value("state FROM tickets WHERE student='b'"));
        assertEquals(2,Workflow.occupied(connection,1));
        post("host","end");
        assertEquals(0,count("event_resource"));
        assertEquals(2,count("notices WHERE body LIKE '%活动已结束%'"));
        assertThrows(IllegalArgumentException.class, () -> post("host","end"));
    }

    private String prepare(String uid, String action) throws Exception {
        return post(uid,"auth/prepareAction","id",1,"action",action).path("code").asText();
    }

    @Test
    void cancelPromotesFirstWaiterAndConfirmationIsBoundToExactTicketSnapshot() throws Exception {
        for (var uid : new String[]{"a","b","c"}) {
            var code = prepare(uid,"join");
            post(uid,"join","intent",code);
            assertThrows(IllegalArgumentException.class, () -> post(uid,"join","intent",code));
        }
        assertEquals(1,count("tickets WHERE state='booked'"));
        assertEquals(2,count("tickets WHERE state='waiting'"));
        String cancel = prepare("a","cancel");
        assertThrows(IllegalArgumentException.class, () -> post("a","cancel","intent",cancel,"ticketId",999));
        assertThrows(IllegalArgumentException.class, () -> post("b","cancel","intent",cancel));
        post("a","cancel","intent",cancel);
        assertEquals("waiting",value("state FROM tickets WHERE student='c'"));
        String confirm = prepare("b","confirm");
        var row = sql.queryForMap("SELECT * FROM tickets WHERE student='b'");
        assertEquals("offered",row.get("state"));
        Object[] snapshot = {"actionVersion",1,"ticketState","offered","ticketId",row.get("id"),
                "expires",row.get("expires"),"revision",2,"intent",confirm};
        assertThrows(IllegalArgumentException.class, () -> post("b","confirm",snapshot));
        snapshot[9] = 1;
        post("b","confirm",snapshot);
        assertThrows(IllegalArgumentException.class, () -> post("b","confirm",snapshot));
        assertEquals(1,count("tickets WHERE student='b' AND state='booked' AND expires=0"));
        assertEquals(1,Workflow.occupied(connection,1));
        assertEquals(1,count("outbox WHERE action='/confirm'"));
    }

    @Test
    void expiryNotifiesOnlyAffectedStudentsAndReadReceiptsArePerOwner() throws Exception {
        ticket("a","offered");
        ticket("b","waiting");
        sql.update("UPDATE events SET offer_seconds=0");
        sql.update("UPDATE tickets SET expires=? WHERE student='a'",time-1);
        post("c","join");
        assertEquals(0,count("tickets WHERE student='a'"));
        assertEquals("booked",value("state FROM tickets WHERE student='b'"));
        assertEquals("waiting",value("state FROM tickets WHERE student='c'"));
        assertEquals(0,count("notices WHERE student='c'"));
        var notice = value("id FROM notices WHERE student='a'");
        post("c","read","notice",notice);
        assertEquals(0,count("notices WHERE seen=1"));
        post("a","seen","notice",notice);
        assertEquals(1,count("notices WHERE seen=1 AND is_read=0"));
        post("a","read","notice",notice);
        assertEquals(1,count("notices WHERE student='a' AND seen=1 AND is_read=1"));
    }

    @Test
    void leaderCannotCancelAndMemberWithdrawalReopensTeam() throws Exception {
        var team = UUID.randomUUID().toString();
        sql.update("UPDATE events SET capacity=2");
        sql.update("INSERT INTO project_team VALUES(?,1,'小组','a',2,'ready',1)",team);
        sql.update("INSERT INTO project_member VALUES(1,'a',?),(1,'b',?)",team,team);
        ticket("a","booked");
        ticket("b","booked");
        assertThrows(IllegalArgumentException.class, () -> prepare("a","cancel"));
        assertThrows(IllegalArgumentException.class, () -> post("a","cancel"));
        assertEquals(2,count("project_member"));
        post("b","cancel");
        assertEquals(1,count("project_team WHERE stage='forming' AND revision=2"));
        assertEquals(1,count("project_member WHERE student='a'"));
        assertEquals(1,count("notices WHERE student='a' AND body LIKE '%取消报名%'"));
        assertEquals(1,count("tickets WHERE student='a'"));
    }
}

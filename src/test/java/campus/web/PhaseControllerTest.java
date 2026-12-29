package campus.web;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.web.PhaseController.Answer;
import campus.web.PhaseController.Poll;
import campus.web.PhaseController.Resource;
import campus.web.PhaseController.Room;
import campus.web.PhaseController.Schedule;
import campus.web.PhaseController.Team;
import com.fasterxml.jackson.databind.JsonNode;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.function.Executable;
import org.springframework.aop.framework.ProxyFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.annotation.AnnotationTransactionAttributeSource;
import org.springframework.transaction.interceptor.TransactionInterceptor;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.*;

class PhaseControllerTest extends WebDatabase {
    private PhaseController api;

    @BeforeEach
    void configureTransactionalService() {
        tables("project_team project_member interaction interaction_answer");
        var advice = new TransactionInterceptor();
        advice.setTransactionManager(new DataSourceTransactionManager(source));
        advice.setTransactionAttributeSource(new AnnotationTransactionAttributeSource());
        var factory = new ProxyFactory(new PhaseService(db));
        factory.addAdvice(advice);
        api = new PhaseController((PhaseService) factory.getProxy());
    }

    private static void status(int code, Executable call) {
        assertEquals(code, assertThrows(ResponseStatusException.class, call).getStatusCode().value());
    }

    private JsonNode overview(Identity.User user) {
        return HttpSupport.json.valueToTree(api.overview(1, user).data());
    }

    private int changes() {
        return count("SELECT COUNT(*) FROM outbox");
    }

    @Test
    void membershipIsIdempotentAndFinalizeRechecksEveryTicket() {
        var team = new Team("联合小组", 2);
        status(404, () -> api.overview(99, ALICE));
        status(404, () -> api.team(99, ALICE, team));
        assertThrows(SecurityException.class, () -> api.team(1, WAITING, team));
        assertThrows(SecurityException.class, () -> api.team(2, ALICE, team));
        assertThrows(SecurityException.class, () -> api.overview(1, WAITING));
        var id = (UUID) api.team(1, ALICE, team).data();
        status(409, () -> api.membership(1, id, "leave", ALICE));
        status(409, () -> api.membership(1, id, "finalize", ALICE));
        assertEquals(2, api.membership(1, id, "join", BOOKED).data());
        assertEquals(2, api.membership(1, id, "join", BOOKED).data());
        assertEquals(2, changes());
        status(409, () -> api.membership(1, id, "join", BOB));
        assertEquals(1, api.membership(1, id, "leave", BOOKED).data());
        assertEquals(2, api.membership(1, id, "join", BOB).data());
        assertThrows(SecurityException.class, () -> api.membership(1, id, "finalize", BOB));
        assertThrows(SecurityException.class, () -> api.membership(1, id, "disband", BOB));
        db.update("UPDATE tickets SET state='cancelled' WHERE student=?", BOB.uid());
        status(409, () -> api.membership(1, id, "finalize", ALICE));
        assertEquals("forming", overview(ALICE).at("/teams/0/stage").asText());
        db.update("UPDATE tickets SET state='booked' WHERE student=?", BOB.uid());
        assertEquals(2, api.membership(1, id, "finalize", ALICE).data());
        var member = overview(BOB).at("/teams/0");
        assertEquals(1, member.get("mine").intValue());
        assertEquals(0, member.get("captain").intValue());
        assertEquals(2, member.get("members").intValue());
        assertEquals("ready", member.get("stage").textValue());
        assertEquals(1, overview(ALICE).at("/teams/0/captain").intValue());
        status(409, () -> api.membership(1, id, "leave", BOB));
        assertEquals(0, api.membership(1, id, "disband", ALICE).data());
        assertEquals(0, count("SELECT COUNT(*) FROM project_member"));
        assertEquals(List.of(ALICE.uid(), BOB.uid()),
            db.queryForList("SELECT student FROM notices ORDER BY student", String.class));
        assertEquals(6, changes());
        status(409, () -> api.membership(1, id, "join", BOB));
    }

    @Test
    void duplicateMembershipRollsBackNewTeamAndNotification() {
        api.team(1, ALICE, new Team("原小组", 3));
        assertThrows(DataIntegrityViolationException.class,
            () -> api.team(1, ALICE, new Team("第二组", 3)));
        assertEquals(List.of("原小组"), db.queryForList("SELECT name FROM project_team", String.class));
        assertEquals(1, changes());
    }

    @Test
    void roomRequiresOwnerOrScopedAdminAndCurrentRevision() {
        var room = new Room(LIBRARY, 2, "  201  ", 1);
        var otherAdmin = new Identity.User("staff", "admin", "staff", "2", "");
        assertThrows(SecurityException.class, () -> api.room(1, otherAdmin, room));
        assertThrows(SecurityException.class, () -> api.room(1, user("other", "club"), room));
        status(409, () -> api.room(1, ADMIN, new Room(HALL, 1, "101", 1)));
        assertTrue(api.room(1, HOST, room).ok());
        assertEquals("201", db.queryForObject("SELECT room_name FROM event_room", String.class));
        status(409, () -> api.room(1, HOST, room));
        assertTrue(api.room(1, ADMIN, new Room(LIBRARY, 0, "", 2)).ok());
        assertEquals(0, count("SELECT COUNT(*) FROM event_room"));
        assertEquals(3, overview(HOST).get("revision").intValue());
        db.update("UPDATE events SET place=? WHERE id=1", HALL);
        status(409, () -> api.room(1, HOST, new Room(HALL, 1, "101", 3)));
        db.update("UPDATE events SET phase='ended' WHERE id=1");
        status(409, () -> api.room(1, HOST, new Room(HALL, 1, "101", 3)));
        assertEquals(2, changes());
    }

    @Test
    void activeEventCanOnlyBeRescheduledByAdminWithoutChangingVenue() {
        var schedule = new Schedule(now, now + 3600, LIBRARY, List.of(), 1);
        assertThrows(SecurityException.class, () -> api.schedule(1, HOST, schedule));
        status(409, () -> api.schedule(1, ADMIN, new Schedule(now, now + 3600, HALL, List.of(), 1)));
        status(409, () -> api.schedule(2, HOST, schedule));
        assertTrue(api.schedule(1, ADMIN, schedule).ok());
        assertEquals(1, overview(ADMIN).get("resources").size());
        assertEquals(0, overview(ALICE).get("resources").size());
        assertEquals(now, overview(HOST).get("starts").longValue());
        status(409, () -> api.schedule(1, ADMIN, schedule));
        assertEquals(1, changes());
    }

    @Test
    void scheduleRejectsResourceOverlapAndAcceptsTouchingBoundaries() {
        var duty = new Resource("duty", BOB.uid());
        var kit = new Resource("device", "投影");
        var next = new Schedule(now + 100, now + 500, HALL, List.of(duty, kit), 2);
        api.room(2, HOST, new Room(LIBRARY, 2, "201", 1));
        status(409, () -> api.schedule(2, HOST, new Schedule(now, now, HALL, List.of(), 2)));
        status(409, () -> api.schedule(2, HOST, new Schedule(now - 1, now + 60, HALL, List.of(), 2)));
        status(409, () -> api.schedule(2, HOST, new Schedule(now, now + 60, HALL, List.of(kit, kit), 2)));
        db.update("UPDATE campus_venues SET seats=11 WHERE name=?", HALL);
        status(409, () -> api.schedule(2, HOST, next));
        db.update("UPDATE campus_venues SET seats=12,availability='maintenance' WHERE name=?", HALL);
        status(409, () -> api.schedule(2, HOST, next));
        db.update("UPDATE campus_venues SET availability='open' WHERE name=?", HALL);
        db.update("INSERT INTO event_shift VALUES('s',1,?,'值班',?,?,'pending',1)", BOB.uid(), now, now + 101);
        status(409, () -> api.schedule(2, HOST, next));
        db.update("UPDATE event_shift SET ends=?", now + 100);
        db.update("INSERT INTO event_resource VALUES(1,'device',?,?,?)", kit.key(), now + 499, now + 600);
        status(409, () -> api.schedule(2, HOST, next));
        assertEquals(1, changes());
        assertEquals(1, count("SELECT COUNT(*) FROM event_room WHERE event_id=2"));
        db.update("UPDATE event_resource SET starts=?", now + 500);
        assertTrue(api.schedule(2, HOST, next).ok());
        assertEquals(3, count("SELECT revision FROM events WHERE id=2"));
        assertEquals(0, count("SELECT COUNT(*) FROM event_room WHERE event_id=2"));
        assertEquals(List.of("device", "duty", "venue"), db.queryForList(
            "SELECT kind FROM event_resource WHERE event_id=2 ORDER BY kind", String.class));
        assertEquals(2, changes());
    }

    private UUID poll(String kind, String window, String... choices) {
        return (UUID) api.poll(1, HOST, new Poll("活动反馈", kind, List.of(choices), window)).data();
    }

    private void answer(UUID id, Identity.User user, String... values) {
        assertTrue(api.answer(1, id, user, new Answer(List.of(values))).ok());
    }

    @Test
    void pollWindowEnforcesAttendanceAndClosingWhileProtectingText() {
        db.update("UPDATE events SET starts=? WHERE id=1", now + 1800);
        var survey = poll("open", "survey");
        var live = poll("open", "live");
        answer(survey, BOOKED, "课前问题");
        status(409, () -> answer(live, ALICE, "尚未开始"));
        db.update("UPDATE events SET starts=? WHERE id=1", now - 10);
        status(409, () -> answer(survey, BOOKED, "补交"));
        status(409, () -> answer(live, BOOKED, "未签到"));
        status(409, () -> answer(live, ALICE, "甲", "乙"));
        answer(live, ALICE, "仅主持人可见");
        api.moderate(1, live, "pin", null, HOST);
        var other = overview(BOB).at("/polls/0");
        assertEquals(live.toString(), other.get("id").textValue());
        assertTrue(other.get("accepting").booleanValue());
        assertEquals(0, other.get("responses").size());
        var host = overview(HOST).at("/polls/0");
        assertTrue(host.at("/responses/0/answer_text").asText().contains("仅主持人可见"));
        assertFalse(host.has("totals"));
        api.moderate(1, live, "close", null, ADMIN);
        status(409, () -> answer(live, ALICE, "关闭后"));
        assertEquals("closed", overview(ALICE).at("/polls/0/window").textValue());
        api.moderate(1, live, "unpin", null, HOST);
        assertEquals(0, count("SELECT SUM(pinned) FROM interaction"));
    }

    @Test
    void rankedResponsesAreReplacedAndScoredInPreferenceOrder() {
        var id = poll("rank", "live", "甲", "乙", "丙");
        status(409, () -> answer(id, ALICE));
        status(409, () -> answer(id, ALICE, "甲", "乙"));
        status(409, () -> answer(id, ALICE, "甲", "甲", "丙"));
        status(409, () -> answer(id, ALICE, "甲", "乙", "丁"));
        answer(id, ALICE, "甲", "乙", "丙");
        answer(id, ALICE, "丙", "乙", "甲");
        var poll = overview(HOST).at("/polls/0");
        assertEquals(1, poll.get("submissions").intValue());
        assertEquals(3, poll.at("/totals/丙").intValue());
        assertEquals(2, poll.at("/totals/乙").intValue());
        assertEquals(1, poll.at("/totals/甲").intValue());
        assertFalse(overview(ALICE).at("/polls/0").has("totals"));
    }

    @Test
    void mergingPollsCountsEachStudentOnceAndPrefersDestinationAnswer() {
        status(409, () -> poll("open", "live", "甲"));
        status(409, () -> poll("multi", "live", "甲"));
        status(409, () -> poll("multi", "live", "甲", "甲"));
        var source = poll("multi", "live", "甲", "乙");
        var dest = poll("multi", "live", "甲", "乙");
        var other = poll("multi", "live", "乙", "丙");
        answer(source, ALICE, "甲");
        answer(source, BOB, "甲", "乙");
        answer(dest, ALICE, "乙");
        assertThrows(SecurityException.class, () -> api.moderate(1, source, "merge", dest, ALICE));
        status(409, () -> api.moderate(1, source, "merge", source, HOST));
        status(409, () -> api.moderate(1, source, "merge", other, HOST));
        api.moderate(1, source, "merge", dest, HOST);
        status(409, () -> answer(source, BOB, "乙"));
        api.moderate(1, dest, "pin", null, HOST);
        var merged = overview(HOST).at("/polls/0");
        assertEquals(2, merged.get("participants").intValue());
        assertEquals(3, merged.get("submissions").intValue());
        assertEquals(1, merged.at("/totals/甲").intValue());
        assertEquals(2, merged.at("/totals/乙").intValue());
        var mine = overview(ALICE).at("/polls/0/responses");
        assertEquals(1, mine.size());
        assertEquals("[\"乙\"]", mine.at("/0/answer_text").textValue());
    }
}

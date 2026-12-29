package campus.web;

import campus.AssistantAlerts;
import campus.access.Identity;
import campus.infra.Values;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.time.Instant;
import java.time.ZoneId;
import java.util.UUID;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class CampusControllerTest extends WebSession {
    private final CampusController api = new CampusController();

    @FunctionalInterface
    private interface Handler {
        void handle(HttpServletRequest request, HttpServletResponse response) throws Exception;
    }

    private JsonNode call(Handler handler, int status, Identity.User user, String method, String... params)
            throws Exception {
        start(user, method, "/compat/", params);
        handler.handle(request, response);
        assertEquals(status, response.getStatus(), response.getContentAsString());
        assertEquals("UTF-8", request.getCharacterEncoding());
        assertTrue(response.getHeader("Cache-Control").contains("no-store"));
        var result = body();
        if (status >= 400) assertFalse(result.path("error").asText().isBlank());
        return result;
    }

    @Test
    void todoRetriesAndCrossAccountUpdatesCannotOverwriteAnotherTask() throws Exception {
        tables("assistant_todo");
        String id = UUID.randomUUID().toString();
        String due = String.valueOf(now + 1800);
        call(api::todo, 403, null, "GET");
        call(api::todo, 400, ALICE, "POST", "id", id, "op", "create", "title", "整理", "due", "1");
        assertEquals(0, count("SELECT COUNT(*) FROM assistant_todo"));
        var created = call(api::todo, 200, ALICE, "POST", "id", id, "op", "create",
            "title", " 整理笔记 ", "due", due);
        assertEquals(id, created.at("/tasks/0/task_id").textValue());
        var retry = call(api::todo, 200, ALICE, "POST", "id", id, "op", "create",
            "title", "另一个标题", "due", due);
        assertEquals("整理笔记", retry.at("/tasks/0/title").textValue());
        assertTrue(call(api::todo, 200, BOB, "GET").get("tasks").isEmpty());
        call(api::todo, 409, BOB, "POST", "id", id, "op", "done", "revision", "1");
        var later = call(api::todo, 200, ALICE, "POST", "id", id, "op", "later", "revision", "1");
        assertEquals(2, later.at("/tasks/0/revision").intValue());
        long postponed = later.at("/tasks/0/due_at").longValue();
        assertTrue(postponed >= now + 600 && postponed <= Values.now() + 600);
        call(api::todo, 409, ALICE, "POST", "id", id, "op", "cancel", "revision", "1");
        var done = call(api::todo, 200, ALICE, "POST", "id", id, "op", "done", "revision", "2");
        assertTrue(done.get("tasks").isEmpty());
        call(api::todo, 409, ALICE, "POST", "id", id, "op", "cancel", "revision", "3");
        assertEquals(1, count("SELECT COUNT(*) FROM assistant_todo WHERE stage='done' AND revision=3"));
        assertEquals(3, count("SELECT COUNT(*) FROM auth_audit WHERE actor=?", ALICE.uid()));
    }

    @Test
    void preferenceRejectsStaleDevicesAndInvalidDurations() throws Exception {
        tables("assistant_preference");
        var initial = call(api::preference, 200, ALICE, "GET", "account", ALICE.uid());
        assertEquals(0, initial.get("revision").intValue());
        call(api::preference, 403, ALICE, "GET", "account", BOB.uid());
        savePreference(400, "0", "17");
        assertEquals(1, savePreference(200, "0", "30").get("revision").intValue());
        savePreference(409, "0", "60");
        var current = call(api::preference, 200, ALICE, "GET", "account", ALICE.uid());
        assertEquals(30, current.get("gap_min").intValue());
        assertEquals("阅读", current.get("interest").textValue());
        assertEquals(2, savePreference(200, "1", "60").get("revision").intValue());
        assertEquals(2, count("SELECT COUNT(*) FROM auth_audit WHERE action='preference.save'"));
    }

    private JsonNode savePreference(int status, String revision, String gap) throws Exception {
        return call(api::preference, status, ALICE, "POST", "account", ALICE.uid(), "revision", revision,
            "gap_min", gap, "paused", "0", "quiet", "1", "interest", "阅读");
    }

    @Test
    void upcomingAndTopicAlertsAreDeduplicatedAndPausedSettingsSurviveRetries() throws Exception {
        tables("assistant_alert assistant_delivery");
        call(api::alerts, 403, HOST, "GET");
        assertEquals(0, call(api::alerts, 200, BOOKED, "GET").at("/settings/revision").intValue());
        saveAlert(400, "0", "5", "0");
        saveAlert(400, "0", "25", "0");
        var first = saveAlert(200, "0", "15", "0");
        assertEquals(1, first.at("/settings/revision").intValue());
        saveAlert(409, "0", "30", "1");
        db.update("UPDATE events SET starts=? WHERE id=1", now + 600);
        db.update("UPDATE events SET phase='live',title='阅读讲座',deadline=? WHERE id=2", now + 6600);
        try (var connection = source.getConnection()) {
            AssistantAlerts.execute(connection, BOOKED.uid(), now);
            AssistantAlerts.execute(connection, BOOKED.uid(), now);
        }
        assertEquals(2, count("SELECT COUNT(*) FROM notices WHERE student=?", BOOKED.uid()));
        assertEquals(2, count("SELECT COUNT(*) FROM assistant_delivery"));
        assertEquals(2, call(api::alerts, 200, BOOKED, "GET").get("recent").size());
        assertTrue(call(api::alerts, 200, BOB, "GET").get("recent").isEmpty());
        var paused = saveAlert(200, "1", "30", "1");
        assertEquals(2, paused.at("/settings/revision").intValue());
        db.update("UPDATE events SET starts=? WHERE id=1", now + 900);
        try (var connection = source.getConnection()) {
            AssistantAlerts.execute(connection, BOOKED.uid(), now);
        }
        assertEquals(2, count("SELECT COUNT(*) FROM notices"));
    }

    private JsonNode saveAlert(int status, String revision, String lead, String paused) throws Exception {
        return call(api::alerts, status, BOOKED, "POST", "revision", revision, "lead_min", lead, "week_day", "0",
            "at_hour", "8", "quiet", "0", "paused", paused, "topic", "阅读");
    }

    @Test
    void weeklyAndTopicRecommendationForOneEventProducingTwoReasonsSendsOnlyOneNotice() throws Exception {
        tables("assistant_alert assistant_delivery");
        var clock = Instant.ofEpochSecond(now).atZone(ZoneId.of("Asia/Shanghai"))
            .withHour(12).withMinute(0).withSecond(0);
        var at = clock.toEpochSecond();
        db.update("UPDATE events SET phase='live',title='阅读分享',starts=?,ends=?,deadline=? WHERE id=2",
            at + 86400, at + 90000, at + 80000);
        call(api::alerts, 200, BOB, "POST", "revision", "0", "lead_min", "0", "topic", "阅读",
            "week_day", String.valueOf(clock.getDayOfWeek().getValue()), "at_hour", "8", "quiet", "1", "paused", "0");
        try (var connection = source.getConnection()) {
            AssistantAlerts.execute(connection, BOB.uid(), at - 5 * 3600);
            assertEquals(0, count("SELECT COUNT(*) FROM notices"));
            AssistantAlerts.execute(connection, BOB.uid(), at);
            AssistantAlerts.execute(connection, BOB.uid(), at + 30);
        }
        assertEquals(1, count("SELECT COUNT(*) FROM notices"));
        var recent = call(api::alerts, 200, BOB, "GET").get("recent");
        assertEquals(1, recent.size());
        assertEquals(2, recent.get(0).get("reasons").intValue());
        assertEquals(2, recent.get(0).get("event_id").intValue());
    }

    @Test
    void pendingQuestionsStayPrivateUntilPublishedAndAnswered() throws Exception {
        tables("room_questions room_votes room_ballots room_polls");
        call(api::sessionRoom, 403, ALICE, "GET", "event", "2");
        call(api::sessionRoom, 403, BOOKED, "POST", "event", "1", "action", "ask", "body", "未签到");
        call(api::sessionRoom, 200, ALICE, "POST", "event", "1", "action", "ask", "body", "资料何时发布");
        call(api::sessionRoom, 400, ALICE, "POST", "event", "1", "action", "ask", "body", "重复");
        var own = call(api::sessionRoom, 200, ALICE, "GET", "event", "1");
        String id = own.at("/questions/0/id").textValue();
        assertEquals("pending", own.at("/questions/0/stage").textValue());
        assertTrue(call(api::sessionRoom, 200, BOB, "GET", "event", "1").get("questions").isEmpty());
        var screen = call(api::sessionRoom, 200, HOST, "GET", "event", "1", "projection", "1");
        assertFalse(screen.get("host").booleanValue());
        assertTrue(screen.get("questions").isEmpty());
        call(api::sessionRoom, 403, BOB, "POST", "event", "1", "action", "publish", "question", id);
        call(api::sessionRoom, 403, BOB, "POST", "event", "1", "action", "withdraw", "question", id);
        call(api::sessionRoom, 200, HOST, "POST", "event", "1", "action", "publish", "question", id);
        for (int repeat = 0; repeat < 2; repeat++) {
            call(api::sessionRoom, 200, BOB, "POST", "event", "1", "action", "upvote", "question", id);
        }
        call(api::sessionRoom, 200, HOST, "POST", "event", "1", "action", "answer",
            "question", id, "body", "结束后发布");
        var question = call(api::sessionRoom, 200, BOB, "GET", "event", "1").at("/questions/0");
        assertEquals(1, question.get("votes").intValue());
        assertEquals("answered", question.get("stage").textValue());
        assertEquals("结束后发布", question.get("response_text").textValue());
        assertFalse(question.has("author"));
        call(api::sessionRoom, 400, ALICE, "POST", "event", "1", "action", "withdraw", "question", id);
    }

    @Test
    void liveBallotsReplacePreviousChoiceAndFreezeAtClose() throws Exception {
        tables("room_questions room_votes room_ballots room_polls");
        call(api::sessionRoom, 400, HOST, "POST", "event", "1", "action", "poll",
            "prompt", "时间", "a", "上午", "b", "上午");
        call(api::sessionRoom, 200, HOST, "POST", "event", "1", "action", "poll",
            "prompt", "时间", "a", "上午", "b", "下午");
        call(api::sessionRoom, 400, ALICE, "POST", "event", "1", "action", "ballot", "choice", "3");
        call(api::sessionRoom, 200, ALICE, "POST", "event", "1", "action", "ballot", "choice", "1");
        call(api::sessionRoom, 200, ALICE, "POST", "event", "1", "action", "ballot", "choice", "2");
        call(api::sessionRoom, 200, ADMIN, "POST", "event", "1", "action", "endpoll");
        call(api::sessionRoom, 400, BOB, "POST", "event", "1", "action", "ballot", "choice", "1");
        var poll = call(api::sessionRoom, 200, BOB, "GET", "event", "1").at("/poll/0");
        assertEquals("ended", poll.get("stage").textValue());
        assertEquals(0, poll.get("a_count").intValue());
        assertEquals(1, poll.get("b_count").intValue());
    }

    @Test
    void minutesAndReviewRejectStaleWritersAndSummarizeActualAttendance() throws Exception {
        tables("room_questions room_minutes event_improvement");
        call(api::roomMinutes, 403, ALICE, "POST", "event", "1", "action", "publish");
        call(api::roomMinutes, 400, HOST, "POST", "event", "1", "action", "suggest");
        call(api::roomMinutes, 200, HOST, "POST", "event", "1", "action", "publish",
            "revision", "0", "body", "活动摘要");
        call(api::roomMinutes, 409, ADMIN, "POST", "event", "1", "action", "publish",
            "revision", "0", "body", "并发修改");
        call(api::roomMinutes, 200, ADMIN, "POST", "event", "1", "action", "publish",
            "revision", "1", "body", "修订摘要");
        var published = call(api::roomMinutes, 200, ALICE, "GET", "event", "1").get(0);
        assertEquals("修订摘要", published.get("body").textValue());
        assertFalse(published.has("editor"));
        call(api::eventReview, 403, ALICE, "GET", "event", "1");
        call(api::eventReview, 200, HOST, "POST", "event", "1", "revision", "0", "proposal", "提前提醒");
        call(api::eventReview, 409, HOST, "POST", "event", "1", "revision", "0", "proposal", "旧版内容");
        var review = call(api::eventReview, 200, ADMIN, "GET", "event", "1");
        assertEquals(3, review.get("confirmed").intValue());
        assertEquals(2, review.get("checked").intValue());
        assertEquals(1, review.get("waiting").intValue());
        assertEquals(3, review.get("timeline").size());
        assertEquals(1, review.get("history").size());
        assertEquals("提前提醒", review.at("/history/0/proposal").textValue());
    }

    @Test
    void shiftsRejectBookingConflictsAndRequireMatchingStudentAndRevision() throws Exception {
        String id = UUID.randomUUID().toString();
        String[] invite = {"event", "1", "action", "invite", "id", id, "student", BOOKED.uid(),
            "duty", "引导", "starts", String.valueOf(now + 900), "ends", String.valueOf(now + 1800)};
        call(api::staffShift, 403, ALICE, "POST", invite);
        call(api::staffShift, 200, HOST, "POST", invite);
        call(api::staffShift, 400, HOST, "POST", invite);
        assertEquals(1, count("SELECT COUNT(*) FROM notices"));
        assertTrue(call(api::staffShift, 200, BOB, "GET").isEmpty());
        assertEquals("pending", call(api::staffShift, 200, BOOKED, "GET").at("/0/stage").textValue());
        String[] accept = {"event", "1", "action", "accept", "id", id, "revision", "1"};
        call(api::staffShift, 403, ALICE, "POST", accept);
        call(api::staffShift, 400, BOOKED, "POST", accept);
        db.update("DELETE FROM tickets WHERE student=?", BOOKED.uid());
        call(api::staffShift, 200, BOOKED, "POST", accept);
        call(api::staffShift, 409, BOOKED, "POST", accept);
        assertEquals("accepted", call(api::staffShift, 200, HOST, "GET", "event", "1").at("/0/stage").textValue());
        call(api::staffShift, 200, BOOKED, "POST", "event", "1", "action", "leave", "id", id, "revision", "2");
        var shift = call(api::staffShift, 200, BOOKED, "GET").get(0);
        assertEquals("left", shift.get("stage").textValue());
        assertEquals(3, shift.get("revision").intValue());
    }
}

package campus.community;

import campus.StudyHelp;
import campus.StudyLab;
import campus.study.PeerStudy;
import campus.study.StudyCards;
import com.fasterxml.jackson.databind.JsonNode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.junit.jupiter.api.Assertions.*;

class PeerStudyJourneyTest extends CommunityFixture {
    private final Endpoint help = new StudyHelp()::handle;
    private final Endpoint peer = new PeerStudy()::handle;
    private final Endpoint lab = new StudyLab()::handle;
    private final Endpoint card = new StudyCards()::handle;
    private final String skill = id(), slot = id(), demand = id(), booking = id();
    private final long start = now + 7200;

    @BeforeEach
    void studySchema() throws Exception {
        schema("study-help");
    }

    private JsonNode register(String user, String key, String channel, int status) throws Exception {
        return post(help, user, status, "request", "id", key, "topic", "travel", "channel", channel, "consent", 1);
    }

    private JsonNode offer(String key, long time, int seats, int status) throws Exception {
        return post(peer, "mentor", status, "offer", "id", key, "topic", "travel", "starts", time, "capacity", seats);
    }

    private void openSlot() throws Exception {
        register("learner", demand, "peer", 200);
        post(peer, "mentor", 200, "apply", "id", skill, "topic", "travel");
        post(peer, "admin", 200, "approve", "id", skill);
        offer(slot, start, 1, 200);
        var available = get(peer, "learner").at("/slots/0");
        assertEquals(slot, available.get("id").asText());
        assertEquals(1, available.get("available").asInt());
        assertFalse(available.has("mentor"));
    }

    private void reserve() throws Exception {
        openSlot();
        post(peer, "learner", 200, "hold", "id", booking, "slot", slot, "rid", demand);
        post(peer, "learner", 200, "accept", "id", booking);
        assertEquals("accepted", scalar("SELECT state FROM peer_booking WHERE id=?", booking));
    }

    @Test
    void consentAndIdempotencySurviveRetriedRequestsAndWithdrawal() throws Exception {
        post(help, "learner", 400, "request", "id", demand, "topic", "travel", "channel", "peer", "consent", 0);
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_request"));
        register("host", demand, "peer", 403);
        var initial = register("learner", demand, "peer", 200);
        assertEquals(demand, initial.get("id").asText());
        assertFalse(initial.has("student"));
        assertEquals(initial, register("learner", demand, "peer", 200));
        String retry = id();
        assertEquals(initial, register("learner", retry, "peer", 200));
        register("learner", id(), "group", 409);
        assertEquals(1L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='study.request'"));
        assertEquals(1, get(help, "learner").get("items").size());
        assertTrue(get(help, "other").get("items").isEmpty());
        post(help, "other", 403, "withdraw", "id", demand);
        post(help, "learner", 200, "withdraw", "id", demand);
        post(help, "learner", 200, "withdraw", "id", demand);
        register("learner", retry, "peer", 409);
        assertTrue(get(help, "learner").get("items").isEmpty());
        assertEquals(1L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='study.withdraw'"));
    }

    @Test
    void mentorCannotApproveAndARevokedSkillCannotBeReopened() throws Exception {
        post(peer, "mentor", 400, "apply", "id", skill, "topic", "unused");
        post(peer, "mentor", 200, "apply", "id", skill, "topic", "travel");
        post(peer, "mentor", 200, "apply", "id", skill, "topic", "travel");
        post(peer, "mentor", 409, "apply", "id", id(), "topic", "travel");
        post(peer, "mentor", 403, "approve", "id", skill);
        offer(slot, start, 1, 403);
        var queue = get(peer, "admin").get("skills");
        assertEquals(1, queue.size());
        assertEquals("pending", queue.get(0).get("state").asText());
        post(peer, "admin", 200, "approve", "id", skill);
        offer(slot, start, 4, 400);
        offer(slot, now, 1, 400);
        offer(slot, start, 1, 200);
        offer(slot, start, 1, 200);
        offer(slot, start, 2, 409);
        offer(id(), start + 899, 1, 409);
        assertTrue(get(peer, "learner").get("slots").isEmpty());
        assertTrue(get(peer, "mentor").at("/slots/0/mine").booleanValue());
        post(peer, "admin", 200, "revoke", "id", skill);
        post(peer, "admin", 409, "approve", "id", skill);
        assertTrue(get(peer, "mentor").get("slots").isEmpty());
        assertEquals(1, scalar("SELECT closed FROM peer_slot WHERE id=?", slot));
    }

    @Test
    void lastSeatAndExpiryAreBoundToTheDemandAndRecheckedBeforeAccept() throws Exception {
        openSlot();
        String competing = id();
        register("other", competing, "peer", 200);
        post(peer, "learner", 409, "hold", "id", booking, "slot", slot, "rid", competing);
        post(peer, "learner", 200, "hold", "id", booking, "slot", slot, "rid", demand);
        var expires = scalar("SELECT expires FROM peer_booking WHERE id=?", booking);
        post(peer, "learner", 200, "hold", "id", booking, "slot", slot);
        assertEquals(expires, scalar("SELECT expires FROM peer_booking WHERE id=?", booking));
        post(peer, "other", 403, "hold", "id", booking, "slot", slot);
        post(peer, "other", 409, "hold", "id", id(), "slot", slot);
        assertEquals(0, get(peer, "other").at("/slots/0/available").intValue());
        int event = event("overlap", start - 1, start + 120);
        update("INSERT INTO tickets(event_id,student,state,expires) VALUES(?,'mentor','offered',?)", event, start);
        post(peer, "learner", 409, "accept", "id", booking);
        assertEquals("held", scalar("SELECT state FROM peer_booking"));
        update("UPDATE tickets SET expires=?", now - 1);
        post(peer, "learner", 200, "accept", "id", booking);
        post(peer, "learner", 200, "accept", "id", booking);
        post(peer, "other", 403, "cancel", "id", booking);
        post(peer, "mentor", 200, "cancel", "id", booking);
        assertEquals("cancelled", scalar("SELECT state FROM peer_booking"));
        assertEquals(1, get(peer, "other").at("/slots/0/available").intValue());
        String after = id();
        post(peer, "other", 200, "hold", "id", after, "slot", slot);
        post(peer, "other", 200, "decline", "id", after);
        post(peer, "other", 409, "accept", "id", after);
        assertEquals("declined", scalar("SELECT state FROM peer_booking WHERE id=?", after));
    }

    @ParameterizedTest
    @ValueSource(strings={"withdraw", "close", "revoke"})
    void revokingAnyParticipantCancelsTheLiveBooking(String action) throws Exception {
        reserve();
        switch (action) {
            case "withdraw" -> post(help, "learner", 200, action, "id", demand);
            case "close" -> post(peer, "mentor", 200, action, "id", slot);
            case "revoke" -> post(peer, "admin", 200, action, "id", skill);
        }
        assertEquals("cancelled", get(peer, "learner").at("/bookings/0/state").textValue());
        post(lab, "learner", 403, "read", "booking", booking);
        post(card, "mentor", 403, "read", "booking", booking);
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_card"));
    }

    @Test
    void openSessionRedactsPeerNamesAndHidesHelpOnIndependentAssessment() throws Exception {
        reserve();
        post(lab, "other", 403, "read", "booking", booking);
        assertEquals("before", post(lab, "learner", 200, "read", "booking", booking).get("window").asText());
        post(lab, "learner", 409, "checkin", "booking", booking);
        update("UPDATE peer_slot SET starts=? WHERE id=?", now - 100, slot);
        var attendance = post(lab, "learner", 200, "checkin", "booking", booking);
        assertTrue(attendance.at("/receipt/present").booleanValue());
        post(lab, "mentor", 403, "checkin", "booking", booking);
        post(lab, "learner", 409, "receipt", "booking", booking, "heard", 1, "self", "clear");
        String line = id();
        post(lab, "mentor", 200, "say", "booking", booking, "id", line, "choice", 0);
        var replay = post(lab, "mentor", 200, "say", "booking", booking, "id", line, "choice", 0);
        assertEquals(1, replay.get("lines").size());
        post(lab, "mentor", 409, "say", "booking", booking, "id", line, "choice", 1);
        var response = post(lab, "learner", 200, "say", "booking", booking, "id", id(), "choice", 1);
        assertEquals("mentor", response.at("/lines/0/side").textValue());
        assertEquals("student", response.at("/lines/1/side").textValue());
        assertFalse(response.get("lines").toString().contains("learner"));
        var receipt = post(lab, "learner", 200, "receipt", "booking", booking, "heard", 1, "self", "clear");
        assertTrue(receipt.at("/receipt/heard").booleanValue());
        var test = post(lab, "learner", 200, "finish", "booking", booking);
        assertEquals("ready", test.at("/test/stage").textValue());
        assertTrue(test.get("lines").isEmpty());
        assertTrue(test.get("options").isEmpty());
        post(lab, "learner", 409, "say", "booking", booking, "id", id(), "choice", 0);
        post(card, "learner", 403, "read", "booking", booking);
        assertEquals(2L, scalar("SELECT COUNT(*) FROM peer_line"));
    }

    private JsonNode share(int expected, JsonNode preview, String version, int consent) throws Exception {
        return post(card, "learner", expected, "share", "booking", booking, "rev", 0,
                "key", preview.get("key").asText(), "version", version, "consent", consent);
    }

    @Test
    void teachingCardRequiresConsentVersionAndReviewBeforeFeedback() throws Exception {
        reserve();
        var preview = post(card, "learner", 200, "read", "booking", booking).at("/previews/0");
        String version = preview.get("version").asText();
        assertEquals("travel", preview.get("key").textValue());
        share(400, preview, version, 0);
        share(409, preview, "outdated", 1);
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_card"));
        assertFalse(share(200, preview, version, 1).has("solution"));
        assertEquals(1, share(200, preview, version, 1).get("rev").intValue());
        post(card, "other", 403, "read", "booking", booking);
        var teacher = post(card, "mentor", 200, "read", "booking", booking);
        String proof = teacher.get("citation").asText();
        String section = teacher.at("/source/section").asText();
        assertFalse(teacher.get("solution").asText().isBlank());
        post(card, "learner", 409, "try", "booking", booking, "rev", 1, "citation", proof, "choice", 2);
        post(card, "mentor", 409, "edit", "booking", booking, "rev", 1, "citation", proof, "section", "bad");
        post(card, "mentor", 200, "edit", "booking", booking, "rev", 1, "citation", proof, "section", section);
        post(card, "mentor", 409, "adopt", "booking", booking, "rev", 1, "citation", proof, "section", section);
        var check = post(card, "learner", 200, "try", "booking", booking, "rev", 1, "citation", proof, "choice", 2);
        assertTrue(check.at("/feedback/correct").booleanValue());
        assertEquals(teacher.get("alternate"), check.get("explanation"));
        assertFalse(check.has("solution"));
        post(card, "mentor", 403, "withdraw", "booking", booking, "rev", 1);
        post(card, "learner", 200, "withdraw", "booking", booking, "rev", 1);
        assertEquals("none", post(card, "mentor", 200, "read", "booking", booking).get("state").textValue());
        assertEquals(1L, scalar("SELECT COUNT(*) FROM study_card WHERE withdrawn_at IS NOT NULL"));
    }
}

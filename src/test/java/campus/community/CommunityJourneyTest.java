package campus.community;

import campus.StudyHelp;
import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import java.util.List;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class CommunityJourneyTest extends CommunityFixture {
    private final Endpoint help = new StudyHelp()::handle;
    private final Endpoint demand = new Demand()::handle;
    private final Endpoint buddies = Buddies::serve;
    private final Endpoint forum = CampusForum::serve;
    private final long start = now + 7200;

    private JsonNode overview(String owner) throws Exception {
        return post(demand, owner, 200, "read").get("items");
    }

    private String groupOfFive() throws Exception {
        schema("study-help");
        var last = id();
        for (var student : List.of("learner", "mentor", "other", "fourth", "fifth")) {
            String requestId = student.equals("fifth") ? last : id();
            post(help, student, 200, "request", "id", requestId, "topic", "travel", "channel", "group", "consent", 1);
            var privateView = post(demand, student, 200, "read", "rid", requestId);
            assertFalse(privateView.get("shared").booleanValue());
            assertTrue(overview("host").isEmpty());
            post(demand, student, 400, "optin", "rid", requestId, "consent", 0);
            var shared = post(demand, student, 200, "optin", "rid", requestId, "consent", 1);
            assertTrue(shared.get("shared").booleanValue());
        }
        return last;
    }

    private JsonNode draft(String snapshot, int count, int status) throws Exception {
        return post(demand, "host", status, "draft", "topic", "travel", "snapshot", snapshot,
                "starts", start, "capacity", count, "place", "Room A");
    }

    @Test
    void cohortNeedsFiveConsentsAndNeverRevealsIndividualRequestersOrExactCount() throws Exception {
        String last = groupOfFive();
        post(demand, "other", 403, "read", "rid", last);
        var group = overview("host").get(0);
        assertEquals("5–9 人", group.get("band").textValue());
        assertEquals("travel", group.get("topic").textValue());
        assertFalse(group.has("total"));
        assertFalse(group.has("count"));
        assertFalse(group.toString().contains(last));
        assertFalse(group.toString().contains("fifth"));
        var snapshot = group.get("snapshot").asText();
        post(demand, "fifth", 200, "optout", "rid", last);
        assertTrue(overview("admin").isEmpty());
        draft(snapshot, 12, 409);
        post(demand, "fifth", 200, "optin", "rid", last, "consent", 1);
        int existing = event("转场时间估算答疑", start, start + 300);
        var refreshed = overview("host").get(0);
        assertNotEquals(snapshot, refreshed.get("snapshot").asText());
        assertEquals(existing, refreshed.at("/events/0/id").intValue());
        assertTrue(refreshed.at("/events/0/reason").asText().contains("转场时间"));
        draft(snapshot, 12, 409);
        draft(refreshed.get("snapshot").asText(), 12, 409);
        var resolved = post(demand, "fifth", 200, "solve", "rid", last);
        assertTrue(resolved.get("solved").booleanValue());
        assertFalse(resolved.get("shared").booleanValue());
        assertTrue(resolved.get("events").isEmpty());
        assertTrue(overview("host").isEmpty());
        post(demand, "fifth", 403, "optin", "rid", last, "consent", 1);
        assertEquals(4L, scalar("SELECT COUNT(*) FROM demand_consent"));
        assertEquals(0L, scalar("SELECT COUNT(*) FROM demand_class"));
    }

    @Test
    void draftSnapshotIsBoundToOrganizerAndOnlyCreatesOneEventAndOutboxEntry() throws Exception {
        groupOfFive();
        var adminView = overview("admin").get(0);
        draft(adminView.get("snapshot").asText(), 12, 409);
        String snapshot = null;
        JsonNode draft = null;
        // Demand binds the snapshot to the Shanghai calendar day. Retry only a
        // real midnight rollover, before any committed draft exists.
        for (int attempt = 0; attempt < 2; attempt++) {
            var day = java.time.LocalDate.now(java.time.ZoneId.of("Asia/Shanghai"));
            snapshot = overview("host").at("/0/snapshot").asText();
            assertNotEquals(adminView.get("snapshot").asText(), snapshot);
            try {
                draft(snapshot, 31, 400);
                draft = draft(snapshot, 12, 200);
                break;
            } catch (org.opentest4j.AssertionFailedError ex) {
                if (attempt > 0 || !Integer.valueOf(409).equals(ex.getActual().getValue())
                        || day.equals(java.time.LocalDate.now(java.time.ZoneId.of("Asia/Shanghai")))) throw ex;
                assertEquals(0L, scalar("SELECT COUNT(*) FROM demand_class"));
                draft(snapshot, 12, 409);
            }
        }
        assertNotNull(draft);
        assertEquals(draft, draft(snapshot, 12, 200));
        draft(snapshot, 11, 409);
        assertEquals("draft", scalar("SELECT phase FROM events"));
        assertEquals(draft.get("event").intValue(), scalar("SELECT event_id FROM demand_class"));
        assertEquals(1L, scalar("SELECT COUNT(*) FROM outbox WHERE action='create'"));
        assertEquals(1L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='demand.draft'"));
        assertTrue(overview("admin").at("/0/blocked").booleanValue());
        assertFalse(overview("admin").get(0).has("draft"));
        assertEquals(draft.get("event"), overview("host").at("/0/draft"));
    }

    private void profile(String who, String alias, String offer, String seek, long opening) throws Exception {
        post(buddies, who, 200, "profile", "alias", alias, "topic", "design", "offer", offer,
                "seek", seek, "starts", opening, "ends", opening + 1800);
    }

    @Test
    void buddyMatchIsPseudonymousAndBlockingClosesAccessForBothSides() throws Exception {
        schema("buddies");
        post(buddies, "host", 403, "disable");
        profile("learner", "A", "sketch", "test", start);
        profile("mentor", "B", "test", "sketch", start + 1);
        profile("other", "C", "test", "sketch", start + 1800);
        var matches = get(buddies, "learner").get("matches");
        assertEquals(1, matches.size());
        var peer = matches.get(0);
        assertEquals("B", peer.get("alias").textValue());
        assertEquals(4, peer.get("reasons").size());
        assertFalse(peer.toString().contains("mentor"));
        String publicId = peer.get("id").textValue();
        post(buddies, "learner", 200, "invite", "peer", publicId);
        post(buddies, "learner", 400, "invite", "peer", publicId);
        var incoming = get(buddies, "mentor").at("/invites/0");
        assertFalse(incoming.get("outgoing").booleanValue());
        assertFalse(incoming.has("tasks"));
        String team = incoming.get("id").textValue();
        post(buddies, "learner", 403, "accept", "team", team);
        post(buddies, "other", 403, "accept", "team", team);
        post(buddies, "mentor", 200, "accept", "team", team);
        post(buddies, "learner", 200, "task", "team", team, "assign", "peer", "body", "check layout");
        var task = get(buddies, "mentor").at("/invites/0/tasks/0");
        assertEquals(1, task.get("mine").intValue());
        var taskId = task.get("id").asText();
        post(buddies, "learner", 403, "finish", "team", team, "task", taskId);
        assertEquals(0, scalar("SELECT done FROM buddy_task"));
        post(buddies, "mentor", 200, "finish", "team", team, "task", taskId);
        assertEquals(1, get(buddies, "learner").at("/invites/0/tasks/0/done").intValue());
        post(buddies, "learner", 200, "block", "peer", publicId);
        post(buddies, "learner", 200, "block", "peer", publicId);
        assertEquals(1L, scalar("SELECT COUNT(*) FROM buddy_block"));
        assertEquals("closed", scalar("SELECT stage FROM buddy_invite"));
        assertTrue(get(buddies, "learner").get("matches").isEmpty());
        assertTrue(get(buddies, "mentor").get("invites").isEmpty());
        post(buddies, "mentor", 403, "task", "team", team, "body", "after block");
        assertEquals(1L, scalar("SELECT COUNT(*) FROM buddy_task"));
    }

    @Test
    void disablingMatchingWithdrawsOutstandingInvitations() throws Exception {
        schema("buddies");
        profile("learner", "A", "paint", "layout", start);
        profile("mentor", "B", "layout", "paint", start);
        var target = get(buddies, "learner").at("/matches/0/id").asText();
        post(buddies, "learner", 200, "invite", "peer", target);
        var team = get(buddies, "mentor").at("/invites/0/id").asText();
        post(buddies, "mentor", 200, "disable");
        assertTrue(get(buddies, "learner").get("matches").isEmpty());
        assertEquals("withdrawn", scalar("SELECT stage FROM buddy_invite"));
        post(buddies, "mentor", 400, "accept", "team", team);
        post(buddies, "learner", 403, "invite", "peer", target);
    }

    private void schedule(int event, String id, int rev, long from, int pad, int status) throws Exception {
        post(forum, "host", status, "schedule", "event", event, "id", id, "revision", rev,
                "starts", from, "ends", from + 600, "place", "Room B", "buffer", pad);
    }

    @Test
    void forumReviewRecusalScheduleBuffersAndPublishedRevisionsUseIndependentAccessChecks() throws Exception {
        schema("forum");
        int event = event("seminar", start, start + 3600);
        post(forum, "other", 403, "open", "event", event);
        post(forum, "host", 200, "open", "event", event, "deadline", start - 100,
                "topic", "design", "requirements", "example");
        String paper = id();
        post(forum, "admin", 403, "submit", "event", event, "id", paper, "revision", 0);
        post(forum, "learner", 200, "draft", "event", event, "id", paper, "revision", 0,
                "title", "work", "abstract", "idea");
        assertTrue(get(forum, "host", "event", event).get("managed").isEmpty());
        post(forum, "other", 403, "submit", "event", event, "id", paper, "revision", 1);
        post(forum, "learner", 200, "submit", "event", event, "id", paper, "revision", 1,
                "title", "work", "abstract", "outline");
        post(forum, "host", 409, "assign", "event", event, "id", paper, "revision", 1, "reviewer", "mentor");
        post(forum, "host", 400, "assign", "event", event, "id", paper, "revision", 2, "reviewer", "learner");
        post(forum, "host", 200, "assign", "event", event, "id", paper, "revision", 2, "reviewer", "mentor");
        var review = get(forum, "mentor", "event", event).at("/reviews/0");
        assertEquals("reviewing", review.get("stage").textValue());
        assertFalse(review.has("author"));
        post(forum, "mentor", 200, "recuse", "event", event, "id", paper, "revision", 3);
        assertNull(scalar("SELECT reviewer FROM forum_paper"));
        post(forum, "host", 200, "assign", "event", event, "id", paper, "revision", 4, "reviewer", "other");
        post(forum, "mentor", 403, "review", "event", event, "id", paper, "revision", 5);
        post(forum, "other", 200, "review", "event", event, "id", paper, "revision", 5,
                "internal", "confidential", "feedback", "good");
        var author = get(forum, "learner", "event", event);
        assertEquals("good", author.at("/mine/0/feedback").textValue());
        assertFalse(author.toString().contains("confidential"));
        post(forum, "host", 200, "accept", "event", event, "id", paper, "revision", 6);
        post(forum, "host", 400, "release", "event", event, "version", 0);
        schedule(event, paper, 7, start, 121, 400);
        schedule(event, paper, 7, start, 1, 200);
        post(forum, "host", 400, "release", "event", event, "version", 0);
        assertEquals(0L, scalar("SELECT COUNT(*) FROM forum_snapshot"));
        schedule(event, paper, 8, start + 60, 1, 200);
        post(forum, "host", 200, "release", "event", event, "version", 0);
        post(forum, "host", 409, "release", "event", event, "version", 0);
        post(forum, "host", 400, "release", "event", event, "version", 1);
        assertEquals(1L, scalar("SELECT COUNT(*) FROM notices WHERE student='learner'"));
        schedule(event, paper, 9, start + 600, 1, 200);
        post(forum, "host", 200, "release", "event", event, "version", 1);
        var history = get(forum, "fifth", "event", event).get("published");
        assertEquals(2, history.size());
        assertEquals(2, history.get(0).get("version_no").intValue());
        var published = HttpSupport.json.readTree(history.get(0).get("payload").asText()).get(0);
        assertFalse(published.has("author"));
        assertFalse(published.has("reviewer"));
        assertEquals(start + 600, published.get("starts").longValue());
        assertEquals(2L, scalar("SELECT COUNT(*) FROM notices WHERE student='learner'"));
        assertEquals(10L, scalar("SELECT COUNT(*) FROM forum_revision WHERE paper_id=?", paper));
    }
}

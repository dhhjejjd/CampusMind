package campus.community;

import campus.StudyHelp;
import campus.StudyLab;
import com.fasterxml.jackson.databind.JsonNode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class StudyAssessmentTest extends CommunityFixture {
    private final Endpoint lab = new StudyLab()::handle;
    private final Endpoint help = new StudyHelp()::handle;

    @BeforeEach
    void studySchema() throws Exception {
        schema("study-help");
    }

    private JsonNode read(String user) throws Exception {
        return post(lab, user, 200, "read", "topic", "travel", "details", 1).get("test");
    }

    private JsonNode answer(String probe, int round, int a, int status) throws Exception {
        return post(lab, "learner", status, "answer", "topic", "travel", "id", probe,
                "round", round, "a", a, "b", 1, "details", 1);
    }

    @Test
    void retestHidesKeysAndLocksEachFirstAttemptUntilDelayedWindow() throws Exception {
        answer(id(), 1, 1, 409);
        var ready = read("learner");
        assertEquals("ready", ready.get("stage").asText());
        assertEquals(2, ready.get("questions").size());
        assertFalse(ready.has("result"));
        assertFalse(ready.get("questions").toString().contains("answer"));
        assertEquals(ready, read("learner"));
        var probe = ready.get("id").asText();
        answer(read("other").get("id").asText(), 1, 0, 403);
        answer(probe, 1, -1, 400);
        answer(probe, 2, 0, 409);
        assertNull(scalar("SELECT first_at FROM study_probe WHERE id=?", probe));
        var first = answer(probe, 1, 0, 200).get("test");
        assertEquals("waiting", first.get("stage").asText());
        assertEquals("[0,1]", first.at("/result/answers").toString());
        assertEquals(first.get("firstScore"), first.at("/result/score"));
        assertTrue(first.get("changes").isEmpty());
        assertEquals(first, answer(probe, 1, 0, 200).get("test"));
        answer(probe, 1, 2, 409);
        answer(probe, 2, 0, 409);
        assertEquals(1L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='study.answer'"));

        update("UPDATE study_probe SET first_at=? WHERE id=?", now - StudyLab.OPEN - 60, probe);
        var next = read("learner");
        assertEquals(2, next.get("round").intValue());
        assertEquals("ready", next.get("stage").textValue());
        assertFalse(next.has("result"));
        var complete = answer(probe, 2, 2, 200).get("test");
        assertEquals("complete", complete.get("stage").textValue());
        assertEquals(first.get("firstScore"), complete.get("firstScore"));
        assertEquals("[2,1]", complete.at("/result/answers").toString());
        assertEquals(2, complete.get("changes").size());
        answer(probe, 2, 0, 409);
        assertEquals(2L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='study.answer'"));
    }

    private JsonNode appeal(String probe, String reason, int status) throws Exception {
        return post(lab, "learner", status, "appeal", "topic", "travel", "id", probe,
                "round", 1, "index", 0, "reason", reason);
    }

    @Test
    void anonymousReviewSeparatesCaseAndAttemptIdsAndCannotRewriteScore() throws Exception {
        String probe = read("learner").get("id").asText();
        appeal(probe, "ambiguous", 409);
        var first = answer(probe, 1, 1, 200).get("test");
        appeal(probe, "free text", 400);
        appeal(probe, "ambiguous", 200);
        appeal(probe, "ambiguous", 200);
        appeal(probe, "wrong", 409);
        post(lab, "learner", 403, "review");
        var cases = post(lab, "admin", 200, "review").get("cases");
        assertEquals(1, cases.size());
        var reported = cases.get(0);
        assertEquals(first.at("/questions/0/prompt"), reported.get("prompt"));
        assertEquals(first.at("/result/correct/0"), reported.get("answer"));
        assertFalse(reported.toString().contains("learner"));
        assertFalse(reported.toString().contains(probe));
        assertFalse(reported.has("answers"));
        var reviewId = reported.get("id").textValue();
        post(lab, "admin", 409, "resolve", "id", probe, "decision", "confirmed");
        var resolved = post(lab, "admin", 200, "resolve", "id", reviewId, "decision", "confirmed");
        assertTrue(resolved.get("cases").isEmpty());
        post(lab, "admin", 409, "resolve", "id", reviewId, "decision", "dismissed");
        var after = read("learner");
        assertEquals("confirmed", after.at("/appeals/0/state").textValue());
        assertEquals(first.get("result"), after.get("result"));
        assertTrue(read("other").get("appeals").isEmpty());
        assertEquals(1L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='study.resolve'"));
    }

    private JsonNode contribute(String key, int choice, int consent, int status) throws Exception {
        return post(lab, "learner", status, "contribute", "topic", "travel", "id", key,
                "choice", choice, "consent", consent);
    }

    @Test
    void onlyConsentingModeratedHintsArePublishedAndRetractionIsImmediate() throws Exception {
        String key = id();
        contribute(key, 0, 0, 400);
        contribute(key, 4, 1, 400);
        var pending = contribute(key, 0, 1, 200);
        assertTrue(pending.get("library").isEmpty());
        assertEquals("pending", pending.at("/mine/0/state").textValue());
        assertEquals(pending, contribute(key, 0, 1, 200));
        contribute(key, 1, 1, 409);
        contribute(id(), 0, 1, 409);
        var row = post(lab, "admin", 200, "review").at("/hints/0");
        var reviewId = row.get("id").asText();
        assertNotEquals(key, reviewId);
        assertFalse(row.toString().contains("learner"));
        assertEquals(pending.at("/choices/0"), row.get("text"));
        post(lab, "admin", 400, "moderate", "id", reviewId, "decision", "approved", "checked", 0);
        post(lab, "admin", 200, "moderate", "id", reviewId, "decision", "approved", "checked", 1);
        post(lab, "admin", 409, "moderate", "id", reviewId, "decision", "rejected", "checked", 1);
        var shown = post(lab, "other", 200, "hints", "topic", "travel");
        assertTrue(shown.get("mine").isEmpty());
        assertEquals(row.get("text"), shown.at("/library/0"));
        post(lab, "other", 403, "retract", "id", key, "topic", "travel");
        post(lab, "learner", 200, "retract", "id", key, "topic", "travel");
        assertTrue(post(lab, "other", 200, "hints", "topic", "travel").get("library").isEmpty());
        contribute(key, 0, 1, 409);
        assertEquals("pending", contribute(id(), 2, 1, 200).at("/mine/0/state").textValue());
    }

    private JsonNode memory(int status, String operation, Object... fields) throws Exception {
        var r = request("learner", "POST", fields);
        r.addHeader("X-Study-Account", "learner");
        r.addParameter("action", operation);
        return call(help, status, r);
    }

    @Test
    void notebookRejectsWrongOwnerAndStaleReplayAfterForgetting() throws Exception {
        post(help, "learner", 403, "memory");
        var wrong = request("learner", "POST", "action", "memory");
        wrong.addHeader("X-Study-Account", "other");
        call(help, 403, wrong);
        assertFalse(post(help, "learner", 200, "variant", "key", "travel").has("revision"));
        var question = memory(200, "variant", "key", "travel");
        assertFalse(question.has("answer"));
        var revision = question.get("revision").asText();
        assertEquals(2, memory(200, "variant", "key", "travel", "choice", 1).get("answer").intValue());
        var saved = memory(200, "remember", "key", "travel", "choice", 2, "revision", revision);
        assertEquals(1, saved.at("/items/0/stage").intValue());
        assertEquals(86400L, saved.at("/items/0/due_at").longValue() - saved.at("/items/0/reviewed").longValue());
        memory(409, "forgetOne", "key", "travel", "revision", revision);
        var current = saved.get("revision").asText();
        var removed = memory(200, "forgetOne", "key", "travel", "revision", current);
        assertTrue(removed.get("items").isEmpty());
        memory(409, "remember", "key", "travel", "choice", 0, "revision", current);
        var after = removed.get("revision").asText();
        var cleared = memory(200, "forget", "revision", after);
        assertNotEquals(after, cleared.get("revision").asText());
        assertTrue(memory(200, "memory").get("items").isEmpty());
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_memory"));
    }

    @Test
    void accountErasureRemovesPracticeAndRequestReplayKeysOnlyForThatStudent() throws Exception {
        var probe = read("learner").get("id").asText();
        answer(probe, 1, 0, 200);
        appeal(probe, "unclear", 200);
        contribute(id(), 1, 1, 200);
        read("other");
        for (var user : new String[]{"learner","other"}) {
            post(help, user, 200, "request", "id", id(), "topic", "travel", "channel", "group", "consent", 1);
        }
        StudyHelp.erase(observer, "learner");
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_appeal"));
        assertEquals(0L, scalar("SELECT COUNT(*) FROM study_hint"));
        assertEquals("other", scalar("SELECT student FROM study_probe"));
        assertEquals("other", scalar("SELECT student FROM study_request"));
        assertEquals(1L, scalar("SELECT COUNT(*) FROM study_replay"));
    }
}

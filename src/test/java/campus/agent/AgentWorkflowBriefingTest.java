package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.web.AgentWorkflowController;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowBriefingTest {
    private static final Identity.User OTHER = new Identity.User("other", "student", "other", "", "");

    private static void todo(AgentWorkflowServiceContractTest.WorkflowDb db, String uid, String task,
                             long due, String stage) throws Exception {
        change(db.observer, "INSERT INTO assistant_todo(owner_uid,task_id,title,due_at,stage,revision) " +
            "VALUES(?,?,?,?,?,1)", uid, task, task + " reminder", due, stage);
    }

    private static JsonNode cards(AgentWorkflowServiceContractTest.WorkflowDb db, long at) throws Exception {
        var result = db.service.dailyBriefing(db.student, at);
        var items = HttpSupport.json.valueToTree(result.get("cards"));
        assertEquals(items.isEmpty(), result.get("empty"));
        assertEquals(items.isEmpty() ? "empty" : "ready", result.get("status"));
        assertEquals(Map.of("from", at, "to", at + 86400), result.get("window"));
        assertTrue(items.isArray() && items.size() <= 3);
        for (var card : items) {
            assertTrue(card.path("priority").isInt());
            assertFalse(card.path("title").asText().isBlank());
            assertFalse(card.path("reason").asText().isBlank());
            assertFalse(card.path("suggestedAction").asText().isBlank());
            assertTrue(card.has("policyRef"));
            assertFalse(card.has("payload") || card.has("owner_uid") || card.has("input"));
        }
        return items;
    }

    @Test void personalStudentOnlyIncludingDelegatedAndGrantHeaderRejection() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            var grant = (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
                new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) ->
                    "getHeader".equals(method.getName()) && "X-Campus-Grant".equals(args[0]) ? "grant" : null);
            assertThrows(SecurityException.class, () -> controller.dailyBriefing(db.student, grant));
            assertThrows(SecurityException.class, () -> controller.dailyBriefing(null, db.request));
            for (var user : List.of(Identity.PUBLIC, new Identity.User("a", "admin", "a", "", ""),
                    new Identity.User("a", "student", "b", "", ""),
                    new Identity.User("a", "student", "a", "delegated", ""))) {
                assertThrows(SecurityException.class, () -> controller.dailyBriefing(user, db.request));
                assertThrows(SecurityException.class, () -> db.service.dailyBriefing(user));
            }
            assertEquals(true, controller.dailyBriefing(db.student, db.request).get("empty"));
        }
    }

    @Test void onlyOpenOwnedTodosWithinHalfOpenWindowOrderedByDueThenIdAndCapped() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            long now = Instant.now().getEpochSecond();
            String uid = db.student.uid();
            todo(db, OTHER.uid(), "foreign", now, "open");
            todo(db, uid, "past", now - 1, "open");
            todo(db, uid, "tomorrow", now + 86400, "open");
            todo(db, uid, "closed", now, "done");
            todo(db, uid, "removed", now, "cancel");
            assertTrue(cards(db, now).isEmpty());
            todo(db, uid, "last", now + 86399, "open");
            assertEquals("last", cards(db, now).path(0).path("id").asText());
            todo(db, uid, "b", now + 15, "open");
            todo(db, uid, "a", now + 15, "open");
            todo(db, uid, "z", now, "open");
            var before = rows(db.observer, "SELECT * FROM assistant_todo ORDER BY owner_uid,task_id");
            var result = cards(db, now);
            assertEquals(3, result.size());
            assertEquals("z", result.path(0).path("id").asText());
            assertEquals("a", result.path(1).path("id").asText());
            assertEquals("b", result.path(2).path("id").asText());
            assertEquals("todo", result.path(0).path("action").path("type").asText());
            assertTrue(result.path(0).path("policyRef").isNull());
            assertEquals(result, cards(db, now));
            assertEquals(before, rows(db.observer, "SELECT * FROM assistant_todo ORDER BY owner_uid,task_id"));
            assertTrue(rows(db.observer, "SELECT * FROM auth_audit").isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow").isEmpty());
        }
    }

    @Test void onlyOneUnexpiredBatchCardEvenAfterPartialConfirmationAndNoCrossOwnerJoins() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var batch = db.service.parse(db.student, "提醒我归还书本并报修3号楼402空调", db.request);
            var foreign = db.service.parse(OTHER, "提醒我提交资料并报修3号楼402空调", db.request);
            String batchId = batch.get("batchId").toString();
            long now = Instant.now().getEpochSecond();
            var pending = cards(db, now);
            assertEquals(1, pending.size());
            assertEquals("batch", pending.path(0).path("action").path("type").asText());
            assertEquals(batchId, pending.path(0).path("action").path("target").asText());
            assertFalse(pending.toString().contains(foreign.get("batchId").toString()));
            String child = HttpSupport.json.valueToTree(batch.get("actions")).path(0).path("id").asText();
            db.service.confirmBatch(db.student, batchId, 1, List.of(child), db.request);
            var partial = cards(db, now);
            assertEquals(1, partial.size());
            assertTrue(partial.path(0).path("reason").asText().contains("部分确认"));
            change(db.observer, "UPDATE agent_workflow SET expires=? WHERE batch_id=? AND state='draft'", now, batchId);
            assertTrue(cards(db, now).isEmpty());
            change(db.observer, "UPDATE agent_workflow SET expires=? WHERE batch_id=?", now + 60, batchId);
            change(db.observer, "UPDATE agent_workflow_batch SET expires=? WHERE batch_id=?", now, batchId);
            assertTrue(cards(db, now).isEmpty());
        }
    }

    @Test void activeLeaveAndUnscheduledRepairFollowOpenTasksAndNeverDuplicateReminders() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            long now = Instant.now().getEpochSecond();
            var repair = db.service.parse(db.student, "报修3号楼402空调漏水", db.request);
            String repairId = HttpSupport.json.valueToTree(repair.get("workflow")).path("id").asText();
            var repairView = db.service.confirm(db.student, repairId, 1, db.request);
            var leave = HttpSupport.json.createObjectNode().put("kind", "leave").put("course", "数学")
                .put("reason", "illness").put("exam", false).put("startsAt", now + 600).put("endsAt", now + 7200);
            var leaveView = db.service.preview(db.student, leave, db.request);
            db.service.confirm(db.student, leaveView.get("id").toString(), 1, db.request);
            todo(db, db.student.uid(), "earlier", now, "open");
            todo(db, OTHER.uid(), repairView.get("taskId").toString(), now, "open");
            var result = cards(db, now);
            assertEquals(3, result.size());
            assertEquals(20, result.path(0).path("priority").asInt());
            assertEquals(30, result.path(1).path("priority").asInt());
            assertEquals(40, result.path(2).path("priority").asInt());
            assertEquals(repairId, result.path(1).path("action").path("target").asText());
            assertEquals(2, cards(db, now + 601).size(), "ongoing leave remains visible after the reminder time");
            assertEquals(1, cards(db, now + 7200).size(), "a finished leave does not remain active");
            var foreign = HttpSupport.json.valueToTree(db.service.dailyBriefing(OTHER, now)).path("cards");
            assertEquals("todo", foreign.path(0).path("action").path("type").asText());
            assertFalse(foreign.toString().contains(repairId));
            change(db.observer, "UPDATE assistant_todo SET stage='done' WHERE owner_uid=?", db.student.uid());
            assertTrue(cards(db, now).isEmpty());
        }
    }

    @Test void anOlderActiveItemCanBeOpenedOnlyByItsOwnerWithoutChangingIt() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            var repair = db.service.parse(db.student, "报修3号楼402空调漏水", db.request);
            String id = HttpSupport.json.valueToTree(repair.get("workflow")).path("id").asText();
            var confirmed = db.service.confirm(db.student, id, 1, db.request);
            change(db.observer, "UPDATE agent_workflow SET updated_at=1 WHERE id=?", id);
            for (int i = 0; i < 30; i++) {
                db.service.preview(db.student, HttpSupport.json.createObjectNode().put("kind", "todo")
                    .put("title", "提醒 " + i), db.request);
            }
            assertTrue(db.service.list(db.student).stream().noneMatch(row -> id.equals(row.get("id"))));
            assertEquals(id, cards(db, Instant.now().getEpochSecond()).path(0).path("action").path("target").asText());
            var result = controller.item(id, db.student, db.request);
            assertEquals(confirmed.get("revision"), result.get("revision"));
            assertEquals(confirmed.get("title"), result.get("title"));
            assertEquals("submitted", result.get("state"));
            assertThrows(SecurityException.class, () -> controller.item(id, null, db.request));
            assertEquals(404, assertThrows(AgentWorkflowService.Conflict.class,
                () -> controller.item(id, OTHER, db.request)).status);
        }
    }

    @Test void confirmedSpaceOffersOnlyTheSavedPlannerRoute() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var draft = db.preview("找空闲教室");
            db.confirm(draft);
            var item = cards(db, db.start - 3600).path(0);
            assertEquals("map", item.path("action").path("type").asText());
            assertEquals(HttpSupport.json.valueToTree(draft.get("result")).path("selected").path("mapPath"),
                item.path("action").path("target"));
            db.undo(draft);
            assertTrue(cards(db, db.start - 3600).isEmpty());
        }
    }
}

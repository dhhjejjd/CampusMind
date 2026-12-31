package campus.agent;

import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.TimeUnit;
import campus.access.Identity;
import campus.infra.HttpSupport;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowCompositeTest {
    @Test void deterministicParserSplitsTwoDistinctOperationsButKeepsPolicyQuestionSingle() throws Exception {
        var user = new campus.access.Identity.User("composite", "student", "composite", "", "");
        var client = new AgentWorkflowAiClient(null, "policy", java.time.Duration.ofSeconds(2),
            AgentWorkflowAiClient.LlmConfig.disabled());
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var batch = client.parseUtteranceBatch(user,
                "明天上午8点到10点高数课发烧请病假并报修南教楼空调", System.currentTimeMillis() / 1000, db.request);
            assertEquals(2, batch.actions().size());
            assertEquals("leave", batch.actions().get(0).kind());
            assertEquals("repair", batch.actions().get(1).kind());
            var question = client.parseUtteranceBatch(user, "请问请假和报修流程是什么？",
                System.currentTimeMillis() / 1000, db.request);
            assertEquals(1, question.actions().size());
            assertNull(question.actions().get(0).candidate());
            assertEquals("non_workflow", db.service.parse(db.student,
                "请问请假和报修流程是什么？", db.request).get("status"));
            assertTrue(db.service.list(db.student).isEmpty());
        }
    }

    @Test void batchConfirmationIsAtomicAndCreatesOneReminderPerSelectedChild() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var parsed = db.service.parse(db.student,
                "明天上午8点到10点高数课发烧请病假并报修南教楼空调", db.request);
            assertEquals("draft", parsed.get("status"));
            String batchId = parsed.get("batchId").toString();
            var actions = (List<?>) parsed.get("actions");
            assertEquals(2, actions.size());
            var ids = actions.stream().map(item -> ((Map<?, ?>) item).get("id").toString()).toList();
            var result = db.service.confirmBatch(db.student, batchId, 1, ids, db.request);
            assertEquals("submitted", result.get("state"));
            assertEquals(2, ((List<?>) result.get("actions")).stream()
                .filter(item -> "submitted".equals(((Map<?, ?>) item).get("state"))).count());
            assertEquals(2, campus.infra.Jdbc.rows(db.observer,
                "SELECT * FROM assistant_todo WHERE owner_uid=?", db.student.uid()).size());
        }
    }

    @Test void concurrentBatchConfirmReturnsOneSuccessAndOneConflict() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var parsed = db.service.parse(db.student,
                "明天上午8点到10点高数课发烧请病假并报修南教楼空调", db.request);
            String batchId = parsed.get("batchId").toString();
            var barrier = new CyclicBarrier(2);
            var first = CompletableFuture.supplyAsync(() -> callConfirm(db, batchId, barrier));
            var second = CompletableFuture.supplyAsync(() -> callConfirm(db, batchId, barrier));
            Object a = first.join(), b = second.join();
            assertEquals(1, (isSuccess(a) ? 1 : 0) + (isSuccess(b) ? 1 : 0));
            Object conflict = isSuccess(a) ? b : a;
            assertEquals(2, rows(db.observer, "SELECT * FROM assistant_todo").size());
            assertEquals(2, rows(db.observer, "SELECT * FROM auth_audit WHERE action='agent-workflow.confirm'").size());
            assertEquals(1, rows(db.observer, "SELECT * FROM auth_audit WHERE action='agent-workflow.batch-confirm'").size());
            assertInstanceOf(AgentWorkflowService.Conflict.class, conflict);
            assertEquals(409, ((AgentWorkflowService.Conflict) conflict).status);
        }
    }

    @Test void childConflictRollsBackEverySelectedChildAndLeavesBatchDraft() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            String text = "提醒我提交材料并明天上午8点到10点高数课发烧请病假";
            var parsed = db.service.parse(db.student, text, db.request);
            String batchId = parsed.get("batchId").toString();
            var actions = (List<?>) parsed.get("actions");
            assertEquals("todo", ((Map<?,?>) actions.get(0)).get("kind"));
            var leave = (Map<?,?>) actions.get(1);
            assertEquals("leave", leave.get("kind"));
            long start = ((Number) leave.get("startsAt")).longValue();
            long end = ((Number) leave.get("endsAt")).longValue();
            var beforeAudit = rows(db.observer, "SELECT * FROM auth_audit ORDER BY seq");
            change(db.observer, "INSERT INTO events(title,place,capacity,phase,starts,ends,deadline) VALUES(?,?,?,?,?,?,?)",
                "占用演示", "南教楼", 10, "live", start, end, start - 60);
            long eventId = ((Number) rows(db.observer, "SELECT MAX(id) AS id FROM events").get(0).get("id")).longValue();
            change(db.observer, "INSERT INTO tickets(event_id,student,state,expires,token) VALUES(?,?,?,?,RANDOM_UUID())",
                eventId, db.student.uid(), "booked", end + 3600);
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirmBatch(db.student, batchId, 1, null, db.request)).status);
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo WHERE owner_uid=?", db.student.uid()).isEmpty());
            assertEquals(2, rows(db.observer, "SELECT * FROM agent_workflow WHERE batch_id=? AND state='draft'", batchId).size());
            assertEquals(Map.of("state", "draft", "revision", 1), rows(db.observer,
                "SELECT state,revision FROM agent_workflow_batch WHERE batch_id=?", batchId).get(0));
            assertEquals(beforeAudit, rows(db.observer, "SELECT * FROM auth_audit ORDER BY seq"));
            // A new preview must also see the conflict rather than planning with an empty context.
            var repeated = db.service.parse(db.student, text, db.request);
            var blocked = (Map<?,?>) ((List<?>) repeated.get("actions")).get(1);
            assertEquals(true, ((Map<?,?>) blocked.get("result")).get("confirmationBlocked"));
        }
    }

    @Test void selectionAndHistoryAreBoundToTheirOwnerBatchAndRevision() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            String text = "明天上午8点到10点高数课发烧请病假并提醒我提交材料并报修3号楼402空调";
            var draft = db.service.parse(db.student, text, db.request);
            var other = db.service.parse(db.student, text, db.request);
            String batch = draft.get("batchId").toString();
            var ids = ids(draft);
            assertEquals(3, ids.size());
            var stranger = new Identity.User("elsewhere", "student", "elsewhere", "", "");
            assertEquals(404, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.batch(stranger, batch)).status);
            assertEquals(404, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirmBatch(stranger, batch, 1, ids, db.request)).status);
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirmBatch(db.student, batch, 1, List.of(ids.get(0), ids(other).get(1)), db.request)).status);
            assertThrows(IllegalArgumentException.class,
                () -> db.service.confirmBatch(db.student, batch, 1, List.of(ids.get(0), ids.get(0)), db.request));
            assertThrows(IllegalArgumentException.class,
                () -> db.service.confirmBatch(db.student, batch, 1, List.of(), db.request));
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirm(db.student, ids.get(0), 1, db.request)).status);
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());

            var partial = db.service.confirmBatch(db.student, batch, 1, List.of(ids.get(1)), db.request);
            assertEquals("partially_submitted", partial.get("state"));
            assertEquals(2, partial.get("revision"));
            assertEquals(ids, ids(db.service.batch(db.student, batch)));
            assertEquals(1, rows(db.observer, "SELECT * FROM assistant_todo").size());
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirmBatch(db.student, batch, 1, List.of(ids.get(2)), db.request)).status);
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class,
                () -> db.service.confirmBatch(db.student, batch, 2, ids, db.request)).status);
            var remaining = List.of(ids.get(2), ids.get(0));
            var confirmed = db.service.confirmBatch(db.student, batch, 2, remaining, db.request);
            assertEquals("submitted", confirmed.get("state"));
            assertEquals(false, confirmed.get("confirmationRequired"));
            assertEquals(3, rows(db.observer, "SELECT * FROM assistant_todo").size());
            db.service.undo(db.student, ids.get(1), 2, db.request);
            var afterUndo = db.service.batch(db.student, batch);
            assertEquals("partially_withdrawn", afterUndo.get("state"));
            assertEquals(4, afterUndo.get("revision"));
            assertEquals("withdrawn", ((Map<?,?>) ((List<?>) afterUndo.get("actions")).get(1)).get("state"));
            assertEquals(2, rows(db.observer, "SELECT * FROM assistant_todo WHERE stage='open'").size());
        }
    }

    @Test void expiredChildStopsTheWholeTransactionEvenWithValidBatchExpiry() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var draft = db.service.parse(db.student, "提醒我提交材料并报修3号楼402空调", db.request);
            var ids = ids(draft);
            change(db.observer, "UPDATE agent_workflow SET expires=1 WHERE id=?", ids.get(1));
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class, () -> db.service.confirmBatch(
                db.student, draft.get("batchId").toString(), 1, ids, db.request)).status);
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
        }
    }

    @Test void incompleteCompoundRequestCreatesNoDraftAndSingleUntimedTaskCanStillConfirm() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var question = db.service.parse(db.student, "提醒我提交材料并报修空调", db.request);
            assertEquals("needs_clarification", question.get("status"));
            assertTrue(db.service.list(db.student).isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow_batch").isEmpty());
            var todo = db.service.parse(db.student, "提醒我提交材料", db.request);
            var one = (Map<?,?>) todo.get("workflow");
            assertFalse(one.containsKey("batchId"));
            assertEquals("submitted", db.service.confirm(db.student, one.get("id").toString(), 1, db.request).get("state"));
            var repair = HttpSupport.json.createObjectNode().put("kind", "repair").put("location", "宿舍")
                .put("description", "空调故障");
            var draft = db.service.preview(db.student, repair, db.request);
            assertEquals("submitted", db.service.confirm(db.student, draft.get("id").toString(), 1, db.request).get("state"));
            assertEquals(2, rows(db.observer, "SELECT * FROM assistant_todo").size());
        }
    }

    @Test void localUpgradeKeepsLegacyRowsAndHandlesTheLongPartialStateTwice() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var original = db.preview("找空闲教室");
            change(db.observer, "DROP INDEX ix_agent_workflow_batch");
            change(db.observer, "ALTER TABLE agent_workflow DROP COLUMN batch_id");
            change(db.observer, "ALTER TABLE agent_workflow DROP COLUMN batch_index");
            change(db.observer, "ALTER TABLE agent_workflow_batch ALTER COLUMN state VARCHAR(16) NOT NULL");
            AgentWorkflowService.ensureLocalSchema(db.observer);
            AgentWorkflowService.ensureLocalSchema(db.observer);
            assertEquals(original.get("id"), db.service.list(db.student).get(0).get("id"));
            var draft = db.service.parse(db.student, "提醒我提交材料并报修3号楼402空调", db.request);
            var partial = db.service.confirmBatch(db.student, draft.get("batchId").toString(),
                1, List.of(ids(draft).get(0)), db.request);
            assertEquals("partially_submitted", partial.get("state"));
        }
    }

    private static List<String> ids(Map<String,Object> draft) {
        return ((List<?>) draft.get("actions")).stream().map(item -> ((Map<?,?>) item).get("id").toString()).toList();
    }

    private static Object callConfirm(AgentWorkflowServiceContractTest.WorkflowDb db, String batchId,
                                      CyclicBarrier barrier) {
        try {
            barrier.await(5, TimeUnit.SECONDS);
            return db.service.confirmBatch(db.student, batchId, 1, null, db.request);
        } catch (Exception error) {
            return error;
        }
    }

    private static boolean isSuccess(Object value) { return value instanceof Map<?, ?>; }
}

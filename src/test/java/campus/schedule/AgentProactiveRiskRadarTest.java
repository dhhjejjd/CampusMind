package campus.schedule;

import campus.access.Identity;
import campus.agent.AgentWorkflowService;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.web.AgentWorkflowController;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentProactiveRiskRadarTest {
    private static final Identity.User STUDENT = new Identity.User("s_radar", "student", "s_radar", "", "");
    private static final Identity.User OTHER = new Identity.User("s_other", "student", "s_other", "", "");
    private static final long BASE = 1_800_000_000L;

    private static final class RadarDb implements AutoCloseable {
        final Connection observer;
        final Jdbc jdbc;
        final AgentProactiveRiskRadar radar;

        RadarDb() throws Exception {
            String url = "jdbc:h2:mem:radar_" + UUID.randomUUID().toString().replace("-", "")
                + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1";
            this.observer = DriverManager.getConnection(url, "sa", "");
            change(observer, "CREATE TABLE events(id INT PRIMARY KEY,title VARCHAR(160) NOT NULL,"
                + "place VARCHAR(120) NOT NULL,phase VARCHAR(16) NOT NULL,starts BIGINT NOT NULL,ends BIGINT NOT NULL)");
            change(observer, "CREATE TABLE tickets(id BIGINT PRIMARY KEY AUTO_INCREMENT,event_id INT NOT NULL,"
                + "student VARCHAR(64) NOT NULL,state VARCHAR(16) NOT NULL,expires BIGINT NOT NULL DEFAULT 0)");
            change(observer, "CREATE TABLE assistant_todo(owner_uid VARCHAR(64) NOT NULL,task_id VARCHAR(36) NOT NULL,"
                + "title VARCHAR(160) NOT NULL,due_at BIGINT NOT NULL,stage VARCHAR(16) NOT NULL,revision INT NOT NULL)");
            change(observer, "CREATE TABLE agent_workflow(id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,"
                + "kind VARCHAR(16) NOT NULL,state VARCHAR(16) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,"
                + "payload TEXT NOT NULL,venue VARCHAR(120),resource_key VARCHAR(120),starts_at BIGINT NOT NULL DEFAULT 0,"
                + "ends_at BIGINT NOT NULL DEFAULT 0,expires BIGINT NOT NULL,task_id VARCHAR(36),batch_id VARCHAR(36),"
                + "batch_index INT NOT NULL DEFAULT 0,created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
            change(observer, "CREATE TABLE agent_workflow_batch(batch_id VARCHAR(36) PRIMARY KEY,"
                + "owner_uid VARCHAR(64) NOT NULL,state VARCHAR(32) NOT NULL,revision INT NOT NULL,"
                + "expires BIGINT NOT NULL,created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
            change(observer, "CREATE TABLE auth_audit(id INT PRIMARY KEY AUTO_INCREMENT,event VARCHAR(64))");
            var ds = new DriverManagerDataSource(url, "sa", "");
            var routing = new DynamicRoutingDataSource(List.of());
            routing.addDataSource("primary", ds);
            this.jdbc = new Jdbc(routing);
            this.radar = new AgentProactiveRiskRadar(jdbc);
        }

        void eventAndTicket(int id, String uid, String title, String place, long starts, long ends,
                            String state, long expires) throws Exception {
            change(observer, "INSERT INTO events(id,title,place,phase,starts,ends) VALUES(?,?,?,'live',?,?)",
                id, title, place, starts, ends);
            change(observer, "INSERT INTO tickets(event_id,student,state,expires) VALUES(?,?,?,?)",
                id, uid, state, expires);
        }

        void workflow(String id, String uid, String kind, String state, String title, String payload,
                      String venue, long starts, long ends, long expires, String taskId, String batchId) throws Exception {
            change(observer, "INSERT INTO agent_workflow(id,owner_uid,kind,state,revision,title,payload,venue,"
                + "resource_key,starts_at,ends_at,expires,task_id,batch_id,batch_index,created_at,updated_at) "
                + "VALUES(?,?,?,?,1,?,?,?,'res',?,?,?,?,?,0,?,?)",
                id, uid, kind, state, title, payload, venue, starts, ends, expires, taskId, batchId, BASE, BASE);
        }

        void todo(String uid, String taskId, String title, long dueAt, String stage) throws Exception {
            change(observer, "INSERT INTO assistant_todo(owner_uid,task_id,title,due_at,stage,revision) VALUES(?,?,?,?,?,1)",
                uid, taskId, title, dueAt, stage);
        }

        @Override public void close() throws Exception { observer.close(); }
    }

    @SuppressWarnings("unchecked")
    private static List<Map<String, Object>> riskList(Map<String, Object> result) {
        return (List<Map<String, Object>>) result.get("risks");
    }

    @Test void detectsScheduleOverlapTightCrossVenueTransitAndTodoCollision() throws Exception {
        try (var db = new RadarDb()) {
            db.eventAndTicket(1, STUDENT.uid(), "科普讲座", "图书馆总馆", BASE + 3600, BASE + 7200, "booked", 0);
            db.eventAndTicket(2, STUDENT.uid(), "实验分享", "体育馆", BASE + 5400, BASE + 9000, "booked", 0);
            db.eventAndTicket(3, STUDENT.uid(), "社团例会", "图书馆东馆", BASE + 9600, BASE + 12000, "booked", 0);
            db.eventAndTicket(4, STUDENT.uid(), "晚间自习", "田径场", BASE + 13200, BASE + 16000, "booked", 0);
            db.todo(STUDENT.uid(), "t-clash", "提交实验报告", BASE + 4000, "open");

            var risks = riskList(db.radar.inspect(STUDENT, BASE));
            assertTrue(risks.stream().anyMatch(r ->
                "schedule_conflict".equals(r.get("category"))
                    && "high".equals(r.get("severity"))
                    && r.get("title").toString().contains("时间冲突")
                    && "open_workflow".equals(r.get("actionType"))
                    && r.get("actionTarget").toString().startsWith("prefill:")));
            assertTrue(risks.stream().anyMatch(r ->
                "schedule_conflict".equals(r.get("category"))
                    && "medium".equals(r.get("severity"))
                    && r.get("title").toString().contains("跨楼栋紧邻切换")
                    && "open_3d_route".equals(r.get("actionType"))
                    && r.get("actionTarget").toString().contains("view=3d&avoid=1")));
            assertFalse(risks.stream().anyMatch(r ->
                r.get("title").toString().contains("跨楼栋紧邻切换")
                    && r.get("title").toString().contains("田径场")),
                "gap > 15 min must not trigger tight transit warning");
            assertTrue(risks.stream().anyMatch(r ->
                "schedule_conflict".equals(r.get("category"))
                    && "medium".equals(r.get("severity"))
                    && r.get("title").toString().contains("待办截止撞车")
                    && "open_workflow".equals(r.get("actionType"))));
        }
    }

    @Test void detectsPolicyRedlineMissingProofBlockedDraftAndExpiringDraft() throws Exception {
        try (var db = new RadarDb()) {
            String idProof = "11111111-1111-4111-8111-111111111111";
            String idBlocked = "22222222-2222-4222-8222-222222222222";
            String idExpiring = "33333333-3333-4333-8333-333333333333";
            String idSubmittedProof = "44444444-4444-4444-8444-444444444444";
            String batchId = "99999999-9999-4999-8999-999999999999";

            String proofPayload = HttpSupport.json.writeValueAsString(Map.of("result", Map.of(
                "confirmationBlocked", false,
                "policyGuard", Map.of("status", "matched", "needsProof", true,
                    "proofReason", "病假须附医院诊断证明。",
                    "clauses", List.of(Map.of("clauseId", "B247-002", "title", "学生请假管理办法", "article", "二")))
            )));
            String blockedPayload = HttpSupport.json.writeValueAsString(Map.of("result", Map.of(
                "confirmationBlocked", true,
                "policyGuard", Map.of("status", "no_match", "needsProof", false, "clauses", List.of())
            )));
            String simplePayload = HttpSupport.json.writeValueAsString(Map.of("result", Map.of(
                "confirmationBlocked", false,
                "policyGuard", Map.of("status", "unavailable", "needsProof", false, "clauses", List.of())
            )));

            db.workflow(idProof, STUDENT.uid(), "leave", "draft", "高数病假草稿", proofPayload, "",
                BASE + 3600, BASE + 7200, BASE + 1500, "task-1", batchId);
            db.workflow(idBlocked, STUDENT.uid(), "space", "draft", "预约冲突草稿", blockedPayload, "体育馆",
                BASE + 3600, BASE + 7200, BASE + 1500, "task-2", null);
            db.workflow(idExpiring, STUDENT.uid(), "repair", "draft", "灯光报修草稿", simplePayload, "",
                0, 0, BASE + 600, "task-3", null);
            db.workflow(idSubmittedProof, STUDENT.uid(), "leave", "submitted", "物理病假申请", proofPayload, "",
                BASE + 10000, BASE + 13600, BASE + 1000, "task-4", null);

            var risks = riskList(db.radar.inspect(STUDENT, BASE));
            assertTrue(risks.stream().anyMatch(r ->
                ("proof-draft:" + idProof).equals(r.get("id"))
                    && "high".equals(r.get("severity"))
                    && "policy_redline".equals(r.get("category"))
                    && r.get("evidenceRef").toString().contains("B247-002")
                    && ("batch:" + batchId).equals(r.get("actionTarget"))));
            assertTrue(risks.stream().anyMatch(r ->
                ("blocked-draft:" + idBlocked).equals(r.get("id"))
                    && "high".equals(r.get("severity"))
                    && ("workflow:" + idBlocked).equals(r.get("actionTarget"))));
            assertTrue(risks.stream().anyMatch(r ->
                ("confirm-draft:" + idExpiring).equals(r.get("id"))
                    && "high".equals(r.get("severity"))));
            assertTrue(risks.stream().anyMatch(r ->
                ("proof-followup:" + idSubmittedProof).equals(r.get("id"))
                    && "medium".equals(r.get("severity"))));
        }
    }

    @Test void providesAccessibleRouteHandoffAndRespectsOwnerAndAuthBoundaries() throws Exception {
        try (var db = new RadarDb()) {
            String spaceId = "55555555-5555-4555-8555-555555555555";
            String spacePayload = HttpSupport.json.writeValueAsString(Map.of("result", Map.of(
                "confirmationBlocked", false,
                "selected", Map.of("venue", "图书馆东馆", "route", Map.of("from", "图书馆总馆"),
                    "mapPath", "/map?view=3d&from=%E5%9B%BE%E4%B9%A6%E9%A6%86%E6%80%BB%E9%A6%86&dest=%E5%9B%BE%E4%B9%A6%E9%A6%86%E4%B8%9C%E9%A6%86")
            )));
            db.workflow(spaceId, STUDENT.uid(), "space", "submitted", "研讨室预约", spacePayload, "图书馆东馆",
                BASE + 3600, BASE + 7200, BASE + 500, "task-space", null);
            db.eventAndTicket(10, OTHER.uid(), "他人日程", "体育馆", BASE + 1800, BASE + 3600, "booked", 0);
            db.eventAndTicket(11, STUDENT.uid(), "三天后讲座", "体育馆", BASE + 200_000, BASE + 205_000, "booked", 0);

            var risks = riskList(db.radar.inspect(STUDENT, BASE));
            assertEquals(1, risks.size());
            var item = risks.get(0);
            assertEquals("accessible_handoff", item.get("category"));
            assertEquals("medium", item.get("severity"));
            assertEquals("open_3d_route", item.get("actionType"));
            assertTrue(item.get("actionTarget").toString().contains("view=3d&avoid=1"));

            assertThrows(SecurityException.class, () -> db.radar.inspect(null, BASE));
            assertThrows(SecurityException.class, () -> db.radar.inspect(Identity.PUBLIC, BASE));
            assertThrows(SecurityException.class,
                () -> db.radar.inspect(new Identity.User("a", "admin", "a", "", ""), BASE));
            assertThrows(SecurityException.class,
                () -> db.radar.inspect(new Identity.User("a", "student", "b", "", ""), BASE));
            assertThrows(SecurityException.class,
                () -> db.radar.inspect(new Identity.User("a", "student", "a", "delegated", ""), BASE));
        }
    }

    @Test void emptyStateAndConcurrentReadOnlySafety() throws Exception {
        try (var db = new RadarDb()) {
            var empty = db.radar.inspect(STUDENT, BASE);
            assertTrue(riskList(empty).isEmpty());
            assertEquals(Map.of("from", BASE, "to", BASE + AgentProactiveRiskRadar.WINDOW_SECONDS),
                empty.get("riskWindow"));

            db.eventAndTicket(20, STUDENT.uid(), "摄影分享", "图书馆总馆", BASE + 18_000, BASE + 21_600, "booked", 0);
            var baseline = db.radar.inspect(STUDENT, BASE);
            assertEquals(1, riskList(baseline).size());
            assertEquals("info", riskList(baseline).get(0).get("severity"));

            var pool = Executors.newFixedThreadPool(8);
            try {
                List<Callable<Map<String, Object>>> tasks = java.util.Collections.nCopies(8,
                    () -> db.radar.inspect(STUDENT, BASE));
                for (Future<Map<String, Object>> f : pool.invokeAll(tasks)) {
                    assertEquals(baseline, f.get());
                }
            } finally {
                pool.shutdownNow();
            }
            assertTrue(rows(db.observer, "SELECT * FROM auth_audit").isEmpty());
            assertEquals(1, rows(db.observer, "SELECT * FROM events").size());
            assertEquals(1, rows(db.observer, "SELECT * FROM tickets").size());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow").isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
        }
    }

    @Test void controllerMergesRisksWithoutBreakingDailyBriefingContract() throws Exception {
        try (var db = new RadarDb()) {
            db.eventAndTicket(30, STUDENT.uid(), "校园分享", "体育馆",
                System.currentTimeMillis() / 1000L + 3600, System.currentTimeMillis() / 1000L + 7200, "booked", 0);
            var service = new AgentWorkflowService(db.jdbc, null);
            var controller = new AgentWorkflowController(service, db.radar);
            var req = (HttpServletRequest) Proxy.newProxyInstance(
                HttpServletRequest.class.getClassLoader(),
                new Class<?>[]{HttpServletRequest.class},
                (proxy, method, args) -> null
            );
            var response = controller.dailyBriefing(STUDENT, req);
            assertEquals(true, response.get("empty"));
            assertEquals("empty", response.get("status"));
            assertNotNull(response.get("cards"));
            assertNotNull(response.get("window"));
            assertNotNull(response.get("riskWindow"));
            assertEquals(1, riskList(response).size());
        }
    }
}

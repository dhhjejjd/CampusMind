package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.time.Duration;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowCompositeParseTest {
    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 31);
    private static final long NOW = TODAY.atTime(19, 0).atZone(ZONE).toEpochSecond();
    private static final String LEAVE = "明天上午8点到10点高数课发烧请病假";
    private static final String TODO = "提醒我提交材料";
    private static final String REPAIR = "报修3号楼402空调";
    private static final List<String> QUESTIONS = List.of("请问请假和报修流程是什么？", "帮我查一下请假规定",
        "图书馆几点关门，宿舍报修有什么规定", "请教怎样申请国家奖学金", "待办和报修有什么区别",
        "请假和报修如何办理", "报修南教楼空调需要什么材料", "帮我 查 请 假 政 策",
        "南教楼报修归谁管", "查一下宿舍报修的费用", "查一下我的报修记录", "报修南教楼空调截止日期");

    private static List<AgentWorkflowAiClient.ParsedUtterance> local(String text) {
        return AgentWorkflowAiClient.parseLocal(text, NOW).actions();
    }

    private static long tomorrow(int hour, int minute) {
        return TODAY.plusDays(1).atTime(hour, minute).atZone(ZONE).toEpochSecond();
    }

    private static ObjectNode action(String kind, Map<String, Object> slots) {
        return HttpSupport.json.valueToTree(Map.of("kind", kind, "slots", slots, "confidence", 0.9,
            "missingFields", List.of()));
    }

    private static ObjectNode batch(ObjectNode... actions) {
        return HttpSupport.json.valueToTree(Map.of("actions", List.of(actions)));
    }

    @Test void oneTwoAndThreeActionsKeepTheirOwnSlotsAndOriginalOrder() {
        var single = local("帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线");
        assertEquals(1, single.size());
        assertEquals("space", single.get(0).kind());
        assertEquals(tomorrow(8, 0), single.get(0).candidate().get("startsAt").asLong());
        assertEquals(1, local(LEAVE + "并核对冲突").size());
        var pair = local(TODO + "并" + LEAVE);
        assertEquals(2, pair.size());
        assertEquals("提交材料", pair.get(0).candidate().get("title").asText());
        assertFalse(pair.get(0).candidate().has("startsAt"));
        assertEquals("高数", pair.get(1).candidate().get("course").asText());

        var three = local(LEAVE + "，然后" + TODO + "；再帮我" + REPAIR);
        assertEquals(List.of("leave", "todo", "repair"), three.stream().map(a -> a.kind()).toList());
        assertTrue(three.stream().allMatch(a -> "ready".equals(a.status())));
        assertEquals(tomorrow(10, 0), three.get(0).candidate().get("endsAt").asLong());
        for (var action : three.subList(1, 3)) {
            assertFalse(action.extractedSlots().has("startsAt"));
            assertFalse(action.candidate().has("endsAt"));
        }
        assertEquals("3号楼402", three.get(2).candidate().get("location").asText());
        assertEquals("空调", three.get(2).candidate().get("description").asText());
    }

    @Test void repeatedActionsAndQuotedTopicsDoNotChangeTheRequestedKind() {
        var parsed = local("提醒我提交请假材料，再提醒我去图书馆，另外提醒我跟进报修");
        assertEquals(3, parsed.size());
        assertTrue(parsed.stream().allMatch(a -> "todo".equals(a.kind())));
        assertEquals(List.of("提交请假材料", "去图书馆", "跟进报修"),
            parsed.stream().map(a -> a.candidate().get("title").asText()).toList());
        for (String text : List.of(TODO + "并" + REPAIR + "并" + LEAVE + "并帮我找空闲教室",
                "提醒我甲；提醒我乙；提醒我丙；提醒我丁；提醒我戊")) {
            var blocked = local(text);
            assertEquals(1, blocked.size());
            assertEquals("blocked", blocked.get(0).status());
            assertTrue(blocked.get(0).clarification().contains("3"));
            assertNull(blocked.get(0).candidate());
        }
    }

    @Test void preciseTimesOverridePeriodsAndInvalidWindowsNeverBecomeInventedDates() {
        var events = local("明天下午两点半到四点半高数课请病假，同时明天18:15至19:45提醒我交作业");
        assertEquals(2, events.size());
        assertEquals(tomorrow(14, 30), events.get(0).candidate().get("startsAt").asLong());
        assertEquals(tomorrow(16, 30), events.get(0).candidate().get("endsAt").asLong());
        assertEquals(tomorrow(18, 15), events.get(1).candidate().get("startsAt").asLong());
        assertEquals(tomorrow(19, 45), events.get(1).candidate().get("endsAt").asLong());
        var iso = local("帮我找2027-01-01上午8：30到10：15的空闲教室").get(0);
        assertEquals(tomorrow(8, 30), iso.candidate().get("startsAt").asLong());
        assertEquals(tomorrow(10, 15), iso.candidate().get("endsAt").asLong());
        var explicitYear = local("2027年1月1日8点半到10点半高数课请病假").get(0);
        assertEquals(tomorrow(8, 30), explicitYear.candidate().get("startsAt").asLong());
        assertEquals(tomorrow(10, 30), explicitYear.candidate().get("endsAt").asLong());
        for (String text : List.of("明天上午八点找空闲教室", "明天上午8:70到10:00找空闲教室",
                "明天上午25点到26点高数课请病假", "明天8点到7点提醒我交作业",
                "明天或后天8点到10点高数课请病假", "明天8点到10点或11点高数课请病假",
                "2026年1月1日8点到10点高数课请病假",
                "明天上午9点报修宿舍空调")) {
            var item = local(text).get(0);
            assertNull(item.candidate(), text);
            assertFalse(item.missingFields().isEmpty(), text);
        }
    }

    @Test void missingDetailsAreShownPerActionAndNoPartialDraftIsStored() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var parsed = db.service.parse(db.student, "请病假并提醒我并报修南教楼", db.request);
            assertEquals("needs_clarification", parsed.get("status"));
            assertFalse(parsed.containsKey("batchId"));
            var items = (List<?>) parsed.get("actions");
            assertEquals(3, items.size());
            for (int i = 0; i < items.size(); i++) {
                var item = (Map<?, ?>) items.get(i);
                assertEquals("needs_clarification", item.get("status"));
                assertTrue(item.get("clarification").toString().contains(List.of("课程", "标题", "故障").get(i)));
            }
            var pair = db.service.parse(db.student, TODO + "并报修空调", db.request);
            assertEquals("needs_clarification", pair.get("status"));
            assertEquals(2, ((List<?>) pair.get("actions")).size());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow").isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow_batch").isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
        }
    }

    @Test void negationIsScopedToTheQualificationItDescribes() {
        String prefix = "大二（高数3学分92分），培养方案要求3学分，专业排名8%，综测排名9%，帮我核对国奖资格，";
        for (String statement : List.of("不符合基本条件，不具备突出表现", "不满足基本条件，没有突出表现证明",
                "不 符合基本条件，不 具备突出表现证明")) {
            var check = local(prefix + statement).get(0);
            assertEquals("ready", check.status());
            assertFalse(check.candidate().path("basicConditions").asBoolean(true));
            assertFalse(check.candidate().path("exceptionalEvidence").asBoolean(true));
        }
        var positive = local(prefix + "符合基本条件，具备突出表现证明").get(0);
        assertTrue(positive.candidate().path("basicConditions").asBoolean());
        assertTrue(positive.candidate().path("exceptionalEvidence").asBoolean());
        var unrelated = local("我没有迟到，已有成绩单，综测排名9%，帮我核对国奖资格").get(0);
        assertFalse(unrelated.extractedSlots().has("rankPercent"));
        assertFalse(unrelated.extractedSlots().has("exceptionalEvidence"));
        assertNull(unrelated.candidate());
    }

    @Test void modelTimeIsComputedOnlyFromTheCorrespondingClause() {
        var leave = action("leave", Map.of("course", "高数", "reason", "illness", "exam", true,
            "startsAt", tomorrow(15, 0), "endsAt", tomorrow(17, 0)));
        var todo = action("todo", Map.of("title", "提交材料", "startsAt", tomorrow(8, 0), "endsAt", tomorrow(10, 0)));
        var result = AgentWorkflowUtteranceParser.normalizeLiveBatch(batch(leave, todo), NOW, LEAVE + "并" + TODO);
        assertTrue(result.stream().allMatch(a -> "live-llm".equals(a.parseMode()) && a.body() != null));
        assertEquals(tomorrow(8, 0), result.get(0).body().get("startsAt").asLong());
        assertEquals(tomorrow(10, 0), result.get(0).body().get("endsAt").asLong());
        assertFalse(result.get(0).body().get("exam").asBoolean(true));
        assertFalse(result.get(1).body().has("startsAt"));
        assertFalse(result.get(1).body().has("endsAt"));
        var missing = AgentWorkflowUtteranceParser.normalizeLiveBatch(batch(leave, todo), NOW,
            "高数课请病假并" + TODO);
        assertNull(missing.get(0).body());
        assertEquals(List.of("startsAt", "endsAt"), missing.get(0).missingFields());
    }

    @Test void extraFieldsInventedDetailsAndUnsupportedActionsInvalidateTheEntireResponse() {
        var todo = action("todo", Map.of("title", "提交材料"));
        var repair = action("repair", Map.of("location", "宿舍", "description", "空调"));
        var injected = repair.deepCopy();
        ((ObjectNode) injected.get("slots")).put("owner", "other");
        for (var bad : List.of(batch(todo, repair).put("owner", "other"),
            batch(todo, repair.deepCopy().put("state", "submitted")), batch(todo, injected),
            batch(action("todo", Map.of("title", "提交材料", "startsAt", "tomorrow")), repair),
            batch(todo, action("repair", Map.of("description", "空调", "location", "体育馆"))),
            batch(action("todo", Map.of("title", "报修宿舍空调")), repair),
            batch(repair, todo), batch(todo), todo, batch(todo, repair, todo), batch(todo, repair, todo, repair))) {
            assertThrows(IllegalArgumentException.class, () ->
                AgentWorkflowUtteranceParser.normalizeLiveBatch(bad, NOW, TODO + "并" + REPAIR));
        }
        var fakeCourse = action("eligibility", Map.of("courses",
            List.of(Map.of("credits", 3, "score", 92, "owner", "other"))));
        assertThrows(IllegalArgumentException.class, () -> AgentWorkflowUtteranceParser.normalizeLiveBatch(
            fakeCourse, NOW, "大二（高数3学分92分），帮我核对国奖资格"));
        assertThrows(IllegalArgumentException.class, () -> AgentWorkflowUtteranceParser.normalizeLiveBatch(
            action("leave", Map.of("reason", "illness", "course", "数学")), NOW, "明天上午8点到10点请假"));
    }

    @Test void localMockHonorsModelChatDecisionsAndRejectsInvalidOutputsWithoutDatabaseWrites() throws Exception {
        var hits = new AtomicInteger();
        var todo = action("todo", Map.of("title", "提交材料"));
        var repair = action("repair", Map.of("location", "宿舍", "description", "空调"));
        var content = new AtomicReference<>(batch(todo, repair).toString());
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            try (exchange) {
                hits.incrementAndGet();
                exchange.getRequestBody().readAllBytes();
                byte[] reply = HttpSupport.json.writeValueAsBytes(Map.of("choices",
                    List.of(Map.of("message", Map.of("content", content.get())))));
                exchange.sendResponseHeaders(200, reply.length);
                exchange.getResponseBody().write(reply);
            }
        });
        server.start();
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var config = AgentWorkflowAiClient.LlmConfig.direct(
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()), "local-test", "mock", "chat",
                Duration.ofSeconds(2));
            var client = new AgentWorkflowAiClient(null, "policy", Duration.ofSeconds(2), config);
            var service = new AgentWorkflowService(db.jdbcForTest(), client);
            content.set("{\"decision\":\"chat\",\"actions\":[]}");
            for (String question : QUESTIONS) {
                var result = service.parse(db.student, question, db.request);
                assertEquals("non_workflow", result.get("status"), question);
                assertFalse(result.containsKey("workflow"));
                assertFalse(result.containsKey("batchId"));
            }
            assertEquals(QUESTIONS.size(), hits.get());
            List<String> chatOnly = List.of("你好", "不要报修宿舍空调", "提醒我甲并提醒我乙并提醒我丙并提醒我丁",
                "先别提交报修", "我不报修宿舍空调", "取消提醒我交作业的待办", "查看待办", "明天上午南教楼空调坏了",
                "我的待办", "明天上午在南教楼", "提前十分钟提醒我出发", "活动开始前提醒我");
            for (String blocked : chatOnly) {
                var result = client.parseUtteranceBatch(db.student, blocked, NOW, db.request);
                assertEquals(1, result.actions().size());
                assertNull(result.actions().get(0).candidate());
            }
            assertEquals(QUESTIONS.size() + chatOnly.size(), hits.get());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow").isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow_batch").isEmpty());
            content.set(batch(todo, repair).toString());
            String text = TODO + "并" + REPAIR;
            assertEquals("live-llm", client.parseUtteranceBatch(db.student, text, NOW, db.request).parseMode());
            for (String invalid : List.of(batch(todo, repair).put("role", "staff").toString(),
                batch(todo, repair).toString().replace("\"title\":", "\"title\":\"other\",\"title\":"),
                batch(todo, repair, todo, todo).toString())) {
                content.set(invalid);
                var result = client.parseUtteranceBatch(db.student, text, NOW, db.request);
                assertEquals("deterministic-parser", result.parseMode());
                assertEquals(2, result.actions().size());
                assertEquals("todo", result.actions().get(0).kind());
                assertEquals("repair", result.actions().get(1).kind());
                assertFalse(result.toString().contains("other"));
            }
            assertEquals(QUESTIONS.size() + chatOnly.size() + 4, hits.get());
        } finally {
            server.stop(0);
        }
    }
}

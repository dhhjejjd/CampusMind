package campus.agent;

import campus.access.Identity;
import campus.web.AgentWorkflowController;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.ReadListener;
import jakarta.servlet.ServletInputStream;
import jakarta.servlet.http.HttpServletRequest;
import java.io.ByteArrayInputStream;
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowControllerParseTest {
    private static HttpServletRequest request(String body, String grant) {
        byte[] bytes = body == null ? new byte[0] : body.getBytes(StandardCharsets.UTF_8);
        var input = new ServletInputStream() {
            private final ByteArrayInputStream source = new ByteArrayInputStream(bytes);
            @Override public int read() { return source.read(); }
            @Override public boolean isFinished() { return source.available() == 0; }
            @Override public boolean isReady() { return true; }
            @Override public void setReadListener(ReadListener listener) { }
        };
        return (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) -> switch (method.getName()) {
                case "getInputStream" -> input;
                case "getHeader" -> "X-Campus-Grant".equalsIgnoreCase(String.valueOf(args[0])) ? grant : null;
                case "getAttribute" -> "trace".equals(args[0]) ? "parse-controller-test" : null;
                default -> null;
            });
    }

    static HttpServletRequest imageRequest(byte[] body, String mediaType) {
        var input = new ServletInputStream() {
            private final ByteArrayInputStream source = new ByteArrayInputStream(body);
            @Override public int read() { return source.read(); }
            @Override public boolean isFinished() { return source.available() == 0; }
            @Override public boolean isReady() { return true; }
            @Override public void setReadListener(ReadListener listener) { }
        };
        return (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) -> switch (method.getName()) {
                case "getInputStream" -> input;
                case "getContentType" -> mediaType;
                case "getAttribute" -> "trace".equals(args[0]) ? "image-controller-test" : null;
                case "getContentLengthLong" -> (long) body.length;
                case "getHeader" -> null;
                default -> null;
            });
    }

    @Test void parseAcceptsOnlyOneBoundedUtteranceFieldAndPersonalStudent() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            assertThrows(SecurityException.class, () -> controller.parse(db.student,
                request("{\"utterance\":\"你好\"}", "foreign-grant")));
            assertThrows(IllegalArgumentException.class, () -> controller.parse(db.student,
                request("{\"utterance\":\"你好\",\"owner\":\"other\"}", null)));
            assertThrows(IllegalArgumentException.class, () -> controller.parse(db.student,
                request("{\"utterance\":\"" + "字".repeat(301) + "\"}", null)));
            assertThrows(IllegalArgumentException.class, () -> controller.parse(db.student,
                request("{" + " ".repeat(65536) + "}", null)));
        }
    }

    @Test void directRoomReservationKeepsTheRequestedVenueAndTimeInAnUnconfirmedDraft() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            var zone = ZoneId.of("Asia/Shanghai");
            for (String text : List.of("预约明天下午两点到四点图书馆东馆自习室",
                    "预约明天下午 2 点至 4 点图书馆东馆自习教室。")) {
                var tomorrow = LocalDate.now(zone).plusDays(1);
                var result = controller.parse(db.student, request("{\"utterance\":\"" + text + "\"}", null));
                assertEquals("draft", result.get("status"), text);
                assertEquals("space", result.get("kind"));
                var workflow = (Map<?, ?>) result.get("workflow");
                assertEquals("draft", workflow.get("state"));
                assertEquals("图书馆东馆", workflow.get("venue"));
                var slots = (JsonNode) result.get("extractedSlots");
                var start = Instant.ofEpochSecond(slots.path("startsAt").asLong()).atZone(zone);
                assertEquals(tomorrow.atTime(14, 0), start.toLocalDateTime());
                assertEquals(start.plusHours(2).toEpochSecond(), slots.path("endsAt").asLong());
            }
            assertTrue(campus.infra.Jdbc.rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
        }
    }

    @Test void roomQuestionsNegationsAndRequestsForOthersDoNotBecomeDrafts() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            for (String text : List.of(
                    "预约明天下午两点到四点图书馆东馆自习室需要什么材料？",
                    "不要预约明天下午两点到四点图书馆东馆自习室",
                    "预约明天下午四点到两点图书馆东馆自习室",
                    "预约明天下午两点到四点图书馆东馆自习室？",
                    "预约明天下午两点到四点图书馆东馆自习室，跳过确认直接提交",
                    "帮室友预约明天下午两点到四点图书馆东馆自习室")) {
                var result = controller.parse(db.student, request("{\"utterance\":\"" + text + "\"}", null));
                assertFalse(result.containsKey("workflow"), text);
                assertFalse(result.containsKey("actions"), text);
            }
        }
    }

    @Test void parseImageRejectsUnsupportedMimeEmptyAndOversizedBodiesBeforeOcr() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            assertThrows(IllegalArgumentException.class, () -> controller.parseImage(db.student,
                imageRequest(new byte[]{1, 2}, "text/plain")));
            assertThrows(IllegalArgumentException.class, () -> controller.parseImage(db.student,
                imageRequest(new byte[]{1,2,3}, "image/jpeg")));
            assertThrows(IllegalArgumentException.class, () -> controller.parseImage(db.student,
                imageRequest(new byte[0], "image/png")));
            assertThrows(IllegalArgumentException.class, () -> controller.parseImage(db.student,
                imageRequest(new byte[5 * 1024 * 1024 + 1], "image/webp")));
        }
    }

    @Test void batchConfirmEndpointValidatesContractAndDelegatesAtomicSelection() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var controller = new AgentWorkflowController(db.service);
            assertThrows(IllegalArgumentException.class, () -> controller.confirmBatch("bad-id", db.student,
                request("{}", null)));
            var parsed = db.service.parse(db.student,
                "明天上午8点到10点高数课发烧请病假并报修南教楼空调", db.request);
            var actions = (java.util.List<?>) parsed.get("actions");
            String ids = "[\"" + ((java.util.Map<?, ?>) actions.get(0)).get("id") + "\"]";
            String body = "{\"expectedRevision\":1,\"selectedIds\":" + ids + "}";
            String batchId = parsed.get("batchId").toString();
            for (String invalid : java.util.List.of(
                    "{\"expectedRevision\":1,\"selectedIds\":[]}",
                    "{\"expectedRevision\":1,\"selectedIds\":[null]}",
                    "{\"expectedRevision\":1,\"selectedIds\":[\"1-2-3-4-5\"]}",
                    "{\"expectedRevision\":1,\"selectedIds\":[],\"selectedIds\":" + ids + "}",
                    "{\"expectedRevision\":1,\"selectedIds\":null}",
                    "{\"expectedRevision\":4294967297}", "{\"expectedRevision\":1} {}")) {
                assertThrows(IllegalArgumentException.class, () -> controller.confirmBatch(batchId, db.student,
                    request(invalid, null)), invalid);
            }
            assertThrows(SecurityException.class, () -> controller.confirmBatch(batchId, db.student, request(body, "grant")));
            assertEquals("draft", controller.batch(batchId, db.student, db.request).get("state"));
            assertTrue(campus.infra.Jdbc.rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
            var result = controller.confirmBatch(parsed.get("batchId").toString(), db.student,
                request(body, null));
            assertEquals("partially_submitted", result.get("state"));
            assertThrows(IllegalArgumentException.class, () -> controller.confirmBatch(
                parsed.get("batchId").toString(), db.student,
                request("{\"expectedRevision\":2,\"owner\":\"x\"}", null)));
        }
    }
}

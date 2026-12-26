package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.net.http.HttpTimeoutException;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.jupiter.api.Test;
import org.springframework.http.ResponseEntity;
import static org.junit.jupiter.api.Assertions.*;

class NoticeDraftTest {
    private static final Identity.User CLUB = new Identity.User("organizer", "club", "organizer", "", "session");
    private static final String FORM = "application/x-www-form-urlencoded; charset=UTF-8";
    private static final String NOTICE = """
        周五 14:00—16:00 在讲堂群举办「科学写作」。
        周四中午报名截止，最多36人，每组3人。需8台电脑和2名助教。
        """;
    private static final String JSON = """
        {"title":"科学写作","place":"讲堂群","date":"周五","start":"14:00","end":"16:00",
         "deadline":"周四中午","capacity":"36人","team":"每组3人","devices":"8台电脑","assistants":"2名助教"}
        """;
    private static final NoticeDraftController.Model FORBIDDEN = text -> fail("不应调用云端");
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private static Map<String, String[]> form(String text) {
        return Map.of("text", new String[]{text}, "consent", new String[]{"1"});
    }

    private static HttpServletRequest request(Map<String, String[]> body, String type, String grant, String query) {
        return (HttpServletRequest) Proxy.newProxyInstance(NoticeDraftTest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) -> switch (method.getName()) {
                case "getParameterMap" -> body;
                case "getContentType" -> type;
                case "getContentLengthLong" -> -1L;
                case "getQueryString" -> query;
                case "getHeader" -> "X-Campus-Grant".equals(args[0]) ? grant : null;
                case "setCharacterEncoding" -> null;
                default -> throw new AssertionError(method);
            });
    }

    private static HttpServletRequest request(String text) {
        return request(form(text), FORM, null, null);
    }

    private static ResponseEntity<?> send(String text, NoticeDraftController.Model model) {
        return NoticeDraftController.handle(CLUB, request(text), model);
    }

    private static void rejected(int status, ResponseEntity<?> result) {
        assertEquals(status, result.getStatusCode().value());
        assertEquals("no-store", result.getHeaders().getCacheControl());
        var body = MAPPER.valueToTree(result.getBody());
        assertEquals(1, body.size());
        assertTrue(body.path("error").isTextual());
        assertFalse(body.toString().contains("科学写作"));
    }

    @Test void contactLabelsStayLocal() {
        for (String text : java.util.List.of("姓名：测试同学", "联系 人：测试同学"))
            rejected(400, send(text, input -> { throw new AssertionError("unexpected cloud call"); }));
    }

    @Test void exactExcerptsAndOneNoticeOnly() throws Exception {
        var verified = new AtomicBoolean();
        var result = send(NOTICE, text -> {
            assertEquals(NOTICE, text);
            var payload = MAPPER.valueToTree(NoticeDraftController.payload(text));
            assertEquals(2, payload.path("messages").size());
            assertEquals(NOTICE, payload.at("/messages/1/content").asText());
            assertEquals("user", payload.at("/messages/1/role").asText());
            assertFalse(payload.has("tools"));
            assertFalse(payload.toString().contains(CLUB.session()));
            assertFalse(payload.toString().contains(CLUB.uid()));
            assertEquals(10, payload.at("/response_format/json_schema/schema/required").size());
            return new NoticeDraftController.Reply(JSON, () -> verified.set(true));
        });
        assertEquals(200, result.getStatusCode().value());
        assertEquals("no-store", result.getHeaders().getCacheControl());
        assertTrue(verified.get());
        assertEquals(MAPPER.readTree("{\"fields\":" + JSON + "}"), MAPPER.valueToTree(result.getBody()));
    }

    @Test void noLoginOrOtherRolesOrDelegatedActingNotAllowed() {
        var req = request(NOTICE);
        rejected(401, NoticeDraftController.handle(null, req, FORBIDDEN));
        rejected(401, NoticeDraftController.handle(Identity.PUBLIC, req, FORBIDDEN));
        rejected(401, NoticeDraftController.handle(new Identity.User("a", "club", "a", "", ""), req, FORBIDDEN));
        for (String role : List.of("student", "gate", "admin", "reviewer", "operations", "auditor")) {
            var other = new Identity.User("a", role, "a", "", "s");
            rejected(403, NoticeDraftController.handle(other, req, FORBIDDEN));
        }
        for (String grant : List.of("", "invalid", "as-club"))
            rejected(403, NoticeDraftController.handle(CLUB, request(form(NOTICE), FORM, grant, null), FORBIDDEN));
        rejected(403, NoticeDraftController.handle(new Identity.User("a", "club", "b", "", "s"), req, FORBIDDEN));
        rejected(403, NoticeDraftController.handle(new Identity.User("a", "club", "a", "a", "s"), req, FORBIDDEN));
    }

    @Test void explicitConsentAndBodyOnly() {
        for (String[] invalid : List.of(new String[]{}, new String[]{"0"}, new String[]{"true"}, new String[]{"1","1"}))
            rejected(403, NoticeDraftController.handle(CLUB, request(Map.of("text", new String[]{NOTICE}, "consent", invalid),
                FORM, null, null), FORBIDDEN));
        rejected(403, NoticeDraftController.handle(CLUB, request(Map.of("text", new String[]{NOTICE}), FORM, null, null), FORBIDDEN));
        rejected(400, NoticeDraftController.handle(CLUB, request(form(NOTICE), FORM, null, "consent=1"), FORBIDDEN));
        rejected(400, NoticeDraftController.handle(CLUB, request(Map.of("text", new String[]{NOTICE, NOTICE}, "consent",
            new String[]{"1"}), FORM, null, null), FORBIDDEN));
        rejected(400, NoticeDraftController.handle(CLUB, request(Map.of("text", new String[]{NOTICE}, "consent",
            new String[]{"1"}, "uid", new String[]{"other"}), FORM, null, null), FORBIDDEN));
        rejected(415, NoticeDraftController.handle(CLUB, request(form(NOTICE), "application/json", null, null), FORBIDDEN));
    }

    @Test void sensitiveDataNeverSentToProvider() {
        for (String privateText : List.of("联系 １３８ ００００ ００００", "138-0000-0000", "密\u200b钥",
            "https://example.invalid/", "学生@示例", "Bearer example", "票码", "a".repeat(43), "abc.def.ghi",
            "ｓｋ－示例", "\u202e", "a\u0000b")) rejected(400, send(NOTICE + privateText, FORBIDDEN));
        rejected(400, send(" \r\n", FORBIDDEN));
        rejected(400, send("甲".repeat(801), FORBIDDEN));
        var empty = JSON.replaceAll(":\"[^\"]+\"", ":\"\"");
        assertEquals(200, send("甲".repeat(800), t -> new NoticeDraftController.Reply(empty, () -> {})).getStatusCode().value());
    }

    @Test void inventedOrMalformedReplyRejectedWithoutVerification() {
        for (String invalid : List.of(JSON.replace("科学写作", "科学写作讲座"), JSON.replace("周五", "星期五"),
            JSON.replace("36人", "6人"), JSON.replace("讲堂群", "讲堂群周五"), JSON.replace("\"36人\"", "36"),
            JSON.replace("\"36人\"", "null"), JSON.replace("title", "action"),
            JSON.replace("{", "{\"title\":\"科学写作\","), JSON.replace("{", "\"bad\""),
            JSON.replace("{", "{\"action\":\"publish\","), JSON + "{}", "{}", "[]", "")) {
            rejected(502, send(NOTICE, t -> new NoticeDraftController.Reply(invalid, () -> fail("不能标记为已验证"))));
        }
    }

    @Test void volunteersAndGenericEquipmentAreNotTeachingResources() {
        for (String[] unrelated : List.of(new String[]{"8台投影仪", "2名志愿者"}, new String[]{"8台设备", "2名工作人员"},
            new String[]{"每组1台电脑", "2名助教和1名志愿者"}, new String[]{"8", "2"})) {
            var text = NOTICE.replace("8台电脑", unrelated[0]).replace("2名助教", unrelated[1]);
            var reply = JSON.replace("8台电脑", unrelated[0]).replace("2名助教", unrelated[1]);
            var result = send(text, t -> new NoticeDraftController.Reply(reply, () -> {}));
            assertEquals(200, result.getStatusCode().value());
            var fields = MAPPER.valueToTree(result.getBody()).path("fields");
            assertEquals("", fields.get("devices").asText());
            assertEquals("", fields.get("assistants").asText());
            assertEquals("科学写作", fields.get("title").asText());
        }
    }

    @Test void upstreamFailuresNeverEchoSource() {
        rejected(504, send(NOTICE, t -> { throw new HttpTimeoutException(t); }));
        rejected(503, send(NOTICE, t -> { throw new IOException(t); }));
        rejected(403, send(NOTICE, t -> { throw new SecurityException(t); }));
    }
}

package campus.agent;

import campus.access.Identity;
import campus.web.AgentWorkflowController;
import jakarta.servlet.ReadListener;
import jakarta.servlet.ServletInputStream;
import jakarta.servlet.http.HttpServletRequest;
import java.io.ByteArrayInputStream;
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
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
}

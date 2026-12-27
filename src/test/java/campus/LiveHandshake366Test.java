package campus;

import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.util.Map;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class LiveHandshake366Test {
    private static HttpServletRequest request(String method, String uri, Map<String,String> headers) {
        return (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, name, args) -> switch (name.getName()) {
                case "getMethod" -> method;
                case "getRequestURI" -> uri;
                case "getContextPath" -> "";
                case "getHeader" -> headers.get(args[0]);
                default -> null;
            });
    }

    @Test void onlyWellFormedAnonymousWebSocketUpgradesReceiveAPermitCheck() {
        assertTrue(ApiFilter.isLiveUpgrade(request("GET", "/live", Map.of(
            "Upgrade", "WebSocket", "Connection", "keep-alive, Upgrade", "Sec-WebSocket-Key", "nonce"))));
        assertFalse(ApiFilter.isLiveUpgrade(request("GET", "/live", Map.of(
            "Upgrade", "websocket", "Connection", "keep-alive"))));
        assertFalse(ApiFilter.isLiveUpgrade(request("POST", "/live", Map.of(
            "Upgrade", "websocket", "Connection", "Upgrade", "Sec-WebSocket-Key", "nonce"))));
        assertFalse(ApiFilter.isLiveUpgrade(request("GET", "/api/board", Map.of(
            "Upgrade", "websocket", "Connection", "Upgrade", "Sec-WebSocket-Key", "nonce"))));
    }
}

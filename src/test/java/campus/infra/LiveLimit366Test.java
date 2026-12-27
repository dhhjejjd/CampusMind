package campus.infra;

import jakarta.websocket.Session;
import jakarta.websocket.HandshakeResponse;
import jakarta.websocket.RemoteEndpoint;
import jakarta.websocket.server.HandshakeRequest;
import jakarta.websocket.server.ServerEndpointConfig;
import java.lang.reflect.Proxy;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class LiveLimit366Test {
    private static Session session() {
        return (Session) Proxy.newProxyInstance(Session.class.getClassLoader(), new Class<?>[]{Session.class},
            (proxy, method, args) -> switch (method.getName()) {
                case "hashCode" -> System.identityHashCode(proxy);
                case "equals" -> proxy == args[0];
                default -> null;
            });
    }

    @Test void oneAddressCannotFillGlobalCapacityAndOtherAddressesStillConnect() {
        long now = 1_800_000_000_000L;
        assertTrue(Live.reserveHandshake("198.51.100.10", "h-a", now, 2));
        assertTrue(Live.reserveHandshake("198.51.100.10", "h-b", now, 2));
        assertFalse(Live.reserveHandshake("198.51.100.10", "h-c", now, 2));
        assertTrue(Live.reserveHandshake("198.51.100.11", "h-d", now, 2));
    }

    @Test void closingOneReservedConnectionReleasesOnlyThatAddressQuota() {
        long now = 1_800_000_000_100L;
        Session first = session(), second = session(), next = session();
        Live endpoint = new Live();
        try {
            assertTrue(Live.reserveHandshake("198.51.100.20", "r-a", now, 2));
            assertTrue(Live.reserveHandshake("198.51.100.20", "r-b", now, 2));
            assertTrue(Live.registerReserved(first, 16, "r-a", now));
            assertTrue(Live.registerReserved(second, 16, "r-b", now));
            assertFalse(Live.reserveHandshake("198.51.100.20", "r-c", now, 2));
            endpoint.close(first);
            assertTrue(Live.reserveHandshake("198.51.100.20", "r-c", now, 2));
            assertTrue(Live.registerReserved(next, 16, "r-c", now));
            assertFalse(Live.peers.containsKey(first));
            assertTrue(Live.peers.containsKey(next));
        } finally {
            endpoint.close(first);
            endpoint.close(second);
            endpoint.close(next);
        }
    }

    @Test void abandonedOrExpiredHandshakeDoesNotOpenWithoutAPermit() {
        long now = 1_800_000_000_200L;
        Session abandoned = session(), forged = session();
        assertTrue(Live.reserveHandshake("198.51.100.30", "old", now, 1));
        assertFalse(Live.registerReserved(abandoned, 16, "old", now + 15_001L));
        assertFalse(Live.registerReserved(forged, 16, "never-reserved", now));
        assertTrue(Live.reserveHandshake("198.51.100.30", "fresh", now + 15_001L, 1));
    }

    @Test void productionOpenFailsClosedWhenTheHandshakePermitIsMissing() {
        List<Integer> closes = new java.util.ArrayList<>();
        RemoteEndpoint.Async remote = (RemoteEndpoint.Async) Proxy.newProxyInstance(
            RemoteEndpoint.Async.class.getClassLoader(), new Class<?>[]{RemoteEndpoint.Async.class},
            (proxy, method, args) -> null);
        Session session = (Session) Proxy.newProxyInstance(Session.class.getClassLoader(),
            new Class<?>[]{Session.class}, (proxy, method, args) -> switch (method.getName()) {
                case "getAsyncRemote" -> remote;
                case "getUserProperties" -> Map.of();
                case "close" -> {
                    closes.add(((jakarta.websocket.CloseReason) args[0]).getCloseCode().getCode());
                    yield null;
                }
                case "hashCode" -> System.identityHashCode(proxy);
                case "equals" -> proxy == args[0];
                default -> null;
            });
        new Live().open(session);
        assertFalse(Live.peers.containsKey(session));
        assertEquals(List.of(1013), closes);
    }

    @Test void handshakeNonceIsCapturedAndLimitsHaveSafeBounds() {
        Map<String, Object> properties = new HashMap<>();
        ServerEndpointConfig config = (ServerEndpointConfig) Proxy.newProxyInstance(
            ServerEndpointConfig.class.getClassLoader(), new Class<?>[]{ServerEndpointConfig.class},
            (proxy, method, args) -> method.getName().equals("getUserProperties") ? properties : null);
        HandshakeRequest request = (HandshakeRequest) Proxy.newProxyInstance(
            HandshakeRequest.class.getClassLoader(), new Class<?>[]{HandshakeRequest.class},
            (proxy, method, args) -> method.getName().equals("getHeaders")
                ? Map.of("Sec-WebSocket-Key", List.of("nonce-123")) : null);
        HandshakeResponse response = (HandshakeResponse) Proxy.newProxyInstance(
            HandshakeResponse.class.getClassLoader(), new Class<?>[]{HandshakeResponse.class}, (proxy, method, args) -> null);
        new Live.HandshakeConfigurator().modifyHandshake(config, request, response);
        assertEquals("nonce-123", properties.get(Live.HANDSHAKE_KEY));
        assertEquals(8, Live.parsePerIpLimit(null));
        assertEquals(8, Live.parsePerIpLimit("0"));
        assertEquals(8, Live.parsePerIpLimit("65"));
        assertEquals(1, Live.parsePerIpLimit("1"));
        assertEquals(64, Live.parsePerIpLimit("64"));
    }
}

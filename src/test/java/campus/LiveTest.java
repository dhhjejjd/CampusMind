package campus;

import campus.infra.Live;
import jakarta.websocket.CloseReason;
import jakarta.websocket.RemoteEndpoint;
import jakarta.websocket.SendHandler;
import jakarta.websocket.SendResult;
import jakarta.websocket.Session;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class LiveTest {
    private final Live endpoint = new Live();

    private static <T> T stub(Class<T> type, java.lang.reflect.InvocationHandler handler) {
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[]{type}, handler));
    }

    private static int limit(String raw) throws ReflectiveOperationException {
        var method = Live.class.getDeclaredMethod("parseLimit", String.class);
        method.setAccessible(true);
        return (int) method.invoke(null, raw);
    }

    private static boolean register(Session session, int limit) throws ReflectiveOperationException {
        var method = Live.class.getDeclaredMethod("register", Session.class, int.class);
        method.setAccessible(true);
        return (boolean) method.invoke(null, session, limit);
    }

    private static final class Client {
        final List<String> messages = new ArrayList<>();
        final ArrayDeque<SendHandler> pending = new ArrayDeque<>();
        final List<Integer> closes = new ArrayList<>();
        final Map<String,Object> properties = new ConcurrentHashMap<>();
        boolean failSend, failClose;
        final RemoteEndpoint.Async remote = stub(RemoteEndpoint.Async.class, (obj, method, args) -> {
            if (method.getName().equals("sendText")) {
                if (failSend) throw new IllegalStateException("closed");
                messages.add((String) args[0]);
                pending.add((SendHandler) args[1]);
            }
            return null;
        });
        final Session session = stub(Session.class, (obj, method, args) -> switch (method.getName()) {
            case "getAsyncRemote" -> remote;
            case "getUserProperties" -> properties;
            case "hashCode" -> System.identityHashCode(obj);
            case "equals" -> obj == args[0];
            case "close" -> {
                closes.add(((CloseReason) args[0]).getCloseCode().getCode());
                if (failClose) throw new IOException("connection lost");
                yield null;
            }
            default -> null;
        });
    }

    private void openWithPermit(Client client, String handshake) {
        assertTrue(Live.reserveHandshake("198.51.100.40", handshake, System.currentTimeMillis()));
        client.properties.put("campus.live.handshake", handshake);
        endpoint.open(client.session);
    }

    @Test void coalescesWhileBusyAndClosesOnDeliveryFailure() {
        Client c = new Client();
        openWithPermit(c, "coalesces");
        try {
            endpoint.heartbeat(c.session, "refresh");
            assertTrue(c.messages.isEmpty());
            Live.changed();
            var original = Live.peers.get(c.session);
            endpoint.open(c.session);
            assertSame(original, Live.peers.get(c.session));
            for (int i = 0; i < 100; i++) Live.changed();
            endpoint.heartbeat(c.session, "ping");
            assertEquals(List.of("refresh"), c.messages);
            c.pending.remove().onResult(new SendResult());
            assertEquals(List.of("refresh", "pong"), c.messages);
            c.pending.remove().onResult(new SendResult());
            assertEquals(List.of("refresh", "pong", "refresh"), c.messages);
            c.pending.remove().onResult(new SendResult(new IOException()));
            assertFalse(Live.peers.containsKey(c.session));
            endpoint.failed(c.session, new IOException());
            assertEquals(List.of(1011), c.closes);
            Live.changed();
            assertEquals(3, c.messages.size());
        } finally {
            endpoint.close(c.session);
        }
    }

    @Test void sustainedHeartbeatsCannotStarveRefresh() {
        Client c = new Client();
        openWithPermit(c, "heartbeats");
        try {
            Live.changed();
            for (int i = 1; i <= 100; i++) {
                Live.changed();
                endpoint.heartbeat(c.session, "ping");
                assertEquals(1, c.pending.size());
                c.pending.remove().onResult(new SendResult());
                assertEquals(i % 2 == 1 ? "pong" : "refresh", c.messages.get(i));
            }
            endpoint.close(c.session);
            c.pending.remove().onResult(new SendResult());
            assertTrue(c.pending.isEmpty());
        } finally {
            endpoint.close(c.session);
        }
    }

    @Test void rejectsConnectionsAfterConfiguredLimit() throws Exception {
        Client first = new Client(), second = new Client();
        try {
            assertTrue(register(first.session, 1));
            assertTrue(register(first.session, 1), "same session retains its slot at capacity");
            assertFalse(register(second.session, 1));
            assertEquals(1, Live.peers.size());
            endpoint.close(first.session);
            assertTrue(register(second.session, 1));
            endpoint.close(first.session);
            assertTrue(Live.peers.containsKey(second.session));
        } finally {
            endpoint.close(first.session);
            endpoint.close(second.session);
        }
    }

    @Test void sendAndCloseExceptionsReleaseOnlyTheFailingSlot() throws Exception {
        Client bad = new Client(), good = new Client(), next = new Client();
        bad.failSend = bad.failClose = true;
        try {
            assertTrue(register(bad.session, 2));
            assertTrue(register(good.session, 2));
            Live.changed();
            assertEquals(List.of(1011), bad.closes);
            assertFalse(Live.peers.containsKey(bad.session));
            assertEquals(List.of("refresh"), good.messages);
            assertTrue(register(next.session, 2));
            endpoint.failed(good.session, new IOException());
            good.pending.remove().onResult(new SendResult(new IOException()));
            assertEquals(List.of(1011), good.closes);
            assertEquals(1, Live.peers.size());
            assertTrue(Live.peers.containsKey(next.session));
        } finally {
            endpoint.close(bad.session);
            endpoint.close(good.session);
            endpoint.close(next.session);
        }
    }

    @Test void invalidConnectionLimitsFallBackToSafeDefault() throws Exception {
        assertEquals(256, limit(null));
        for (var input : List.of("", "  ", "oops", "-1", "0", "15", "4097", "999999999999999999999999"))
            assertEquals(256, limit(input), input);
        for (int n : List.of(16, 17, 4095, 4096))
            assertEquals(n, limit(" " + n + " "));
    }

    @Test void concurrentRegistrationNeverExceedsLimit() throws Exception {
        int limit = 16, attempts = 64;
        var sessions = new ArrayList<Session>();
        for (int i = 0; i < attempts; i++) sessions.add(new Client().session);
        var pool = Executors.newFixedThreadPool(attempts);
        var ready = new CountDownLatch(attempts);
        var start = new CountDownLatch(1);
        var peak = new AtomicInteger();
        var results = new ArrayList<Future<Boolean>>();
        try {
            for (var session : sessions) {
                results.add(pool.submit(() -> {
                    ready.countDown();
                    start.await();
                    boolean accepted = register(session, limit);
                    peak.accumulateAndGet(Live.peers.size(), Math::max);
                    return accepted;
                }));
            }
            assertTrue(ready.await(10, TimeUnit.SECONDS));
            start.countDown();
            int accepted = 0, rejected = 0;
            for (int i = 0; i < attempts; i++) {
                boolean admitted = results.get(i).get(10, TimeUnit.SECONDS);
                assertEquals(admitted, Live.peers.containsKey(sessions.get(i)));
                if (admitted) accepted++;
                else rejected++;
            }
            assertEquals(limit, accepted);
            assertEquals(attempts - limit, rejected);
            assertEquals(limit, peak.get());
            assertEquals(limit, Live.peers.size());
        } finally {
            start.countDown();
            pool.shutdownNow();
            assertTrue(pool.awaitTermination(10, TimeUnit.SECONDS));
            sessions.forEach(endpoint::close);
        }
        assertTrue(Live.peers.isEmpty());
    }
}

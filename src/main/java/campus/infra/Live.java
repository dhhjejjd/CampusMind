package campus.infra;

import jakarta.websocket.CloseReason;
import jakarta.websocket.OnClose;
import jakarta.websocket.OnError;
import jakarta.websocket.OnMessage;
import jakarta.websocket.OnOpen;
import jakarta.websocket.SendResult;
import jakarta.websocket.Session;
import jakarta.websocket.server.ServerEndpoint;
import java.io.IOException;
import java.util.Collections;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** Anonymous invalidation hints only. Data and permissions are resolved by HTTP. */
@ServerEndpoint("/live")
public class Live {
    private static final System.Logger LOG = System.getLogger(Live.class.getName());
    private static final ConcurrentHashMap<Session, Peer> connections = new ConcurrentHashMap<>();
    public static final Map<Session, Peer> peers = Collections.unmodifiableMap(connections);
    private static final int DEFAULT_MAX_CONNECTIONS = 256;
    private static final int MAX_CONNECTIONS = parseLimit(System.getenv("CAMPUS_LIVE_MAX_CONNECTIONS"));

    static int parseLimit(String raw) {
        if (raw == null || raw.isBlank()) return DEFAULT_MAX_CONNECTIONS;
        try {
            int value = Integer.parseInt(raw.trim());
            return value < 16 || value > 4096 ? DEFAULT_MAX_CONNECTIONS : value;
        } catch (NumberFormatException invalid) {
            return DEFAULT_MAX_CONNECTIONS;
        }
    }

    static boolean register(Session session, int limit) {
        synchronized (connections) {
            // Never replace the queue or reject its owner on a repeated open.
            if (connections.containsKey(session)) return true;
            if (connections.size() >= limit) return false;
            connections.put(session, new Peer(session));
            return true;
        }
    }

    private static void closeSocket(Session session, CloseReason.CloseCodes code, String reason) {
        try {
            session.close(new CloseReason(code, reason));
        } catch (IOException | IllegalStateException failure) {
            LOG.log(System.Logger.Level.DEBUG, "Live close failed, code={0}, cause={1}",
                    code.getCode(), failure.getClass().getSimpleName());
        }
    }

    @OnOpen
    public void open(Session session) {
        session.getAsyncRemote().setSendTimeout(5000);
        if (!register(session, MAX_CONNECTIONS)) {
            closeSocket(session, CloseReason.CloseCodes.TRY_AGAIN_LATER, "Live connection limit");
        } else if ("initial=refresh".equals(session.getQueryString())) {
            // Opt-in acknowledgement for screens. No initial frame for legacy subscribers.
            Peer peer = connections.get(session);
            if (peer != null) peer.enqueue(false);
        }
    }

    @OnMessage(maxMessageSize = 16)
    public void heartbeat(Session session, String message) {
        Peer peer = connections.get(session);
        if (peer != null && "ping".equals(message)) peer.enqueue(true);
    }

    @OnClose
    public void close(Session session) {
        synchronized (connections) {
            connections.remove(session);
        }
    }

    @OnError
    public void failed(Session session, Throwable cause) {
        Peer peer = connections.get(session);
        if (peer != null) peer.disconnect();
    }

    public static void changed() {
        connections.values().forEach(peer -> peer.enqueue(false));
    }

    // One in-flight frame per peer. A burst of commits needs only one further snapshot.
    public static final class Peer {
        private final Session session;
        private boolean sending, refresh, pong, lastPong;

        private Peer(Session session) {
            this.session = session;
        }

        private synchronized void enqueue(boolean heartbeat) {
            if (heartbeat) pong = true;
            else refresh = true;
            drain();
        }

        private void drain() {
            if (sending || (!pong && !refresh) || connections.get(session) != this) return;
            // Alternate when both are pending, even if pings never stop.
            lastPong = pong && (!refresh || !lastPong);
            String text = lastPong ? "pong" : "refresh";
            if (lastPong) pong = false;
            else refresh = false;
            sending = true;
            try {
                session.getAsyncRemote().sendText(text, this::sent);
            } catch (RuntimeException failure) {
                disconnect();
            }
        }

        private synchronized void sent(SendResult result) {
            sending = false;
            if (result.isOK()) drain();
            else disconnect();
        }

        private void disconnect() {
            synchronized (connections) {
                if (!connections.remove(session, this)) return;
            }
            closeSocket(session, CloseReason.CloseCodes.UNEXPECTED_CONDITION, "Reconnect");
        }
    }
}

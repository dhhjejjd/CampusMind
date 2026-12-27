package campus.infra;

import jakarta.websocket.CloseReason;
import jakarta.websocket.HandshakeResponse;
import jakarta.websocket.OnClose;
import jakarta.websocket.OnError;
import jakarta.websocket.OnMessage;
import jakarta.websocket.OnOpen;
import jakarta.websocket.SendResult;
import jakarta.websocket.Session;
import jakarta.websocket.server.ServerEndpoint;
import jakarta.websocket.server.HandshakeRequest;
import jakarta.websocket.server.ServerEndpointConfig;
import java.io.IOException;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** Anonymous invalidation hints only. Data and permissions are resolved by HTTP. */
@ServerEndpoint(value="/live",configurator=Live.HandshakeConfigurator.class)
public class Live {
    private static final System.Logger LOG = System.getLogger(Live.class.getName());
    private static final ConcurrentHashMap<Session, Peer> connections = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<String, Reservation> reservations = new ConcurrentHashMap<>();
    public static final Map<Session, Peer> peers = Collections.unmodifiableMap(connections);
    private static final int DEFAULT_MAX_CONNECTIONS = 256;
    private static final int MAX_CONNECTIONS = parseLimit(System.getenv("CAMPUS_LIVE_MAX_CONNECTIONS"));
    private static final int DEFAULT_PER_IP = 8;
    private static final int PER_IP = parsePerIpLimit(System.getenv("CAMPUS_LIVE_MAX_CONNECTIONS_PER_IP"));
    private static final long RESERVATION_TTL_MS = 15_000L;
    static final String HANDSHAKE_KEY = "campus.live.handshake";
    private record Reservation(String client, long expiresAt) {}

    static int parseLimit(String raw) {
        if (raw == null || raw.isBlank()) return DEFAULT_MAX_CONNECTIONS;
        try {
            int value = Integer.parseInt(raw.trim());
            return value < 16 || value > 4096 ? DEFAULT_MAX_CONNECTIONS : value;
        } catch (NumberFormatException invalid) {
            return DEFAULT_MAX_CONNECTIONS;
        }
    }

    static int parsePerIpLimit(String raw) {
        if (raw == null || raw.isBlank()) return DEFAULT_PER_IP;
        try {
            int value = Integer.parseInt(raw.trim());
            return value < 1 || value > 64 ? DEFAULT_PER_IP : value;
        } catch (NumberFormatException invalid) {
            return DEFAULT_PER_IP;
        }
    }

    /** Reserve a short-lived handshake permit for one client address. */
    public static boolean reserveHandshake(String client, String handshake, long nowMillis) {
        return reserveHandshake(client, handshake, nowMillis, PER_IP);
    }

    static boolean reserveHandshake(String client, String handshake, long nowMillis, int perIpLimit) {
        if (client == null || client.isBlank() || client.length() > 128
                || handshake == null || handshake.isBlank() || handshake.length() > 128) return false;
        synchronized (connections) {
            purgeExpired(nowMillis);
            String key = handshakeKey(handshake);
            if (reservations.containsKey(key)) return false;
            int count = 0;
            for (Peer peer : connections.values()) if (client.equals(peer.clientKey)) count++;
            for (Reservation reservation : reservations.values()) {
                if (reservation.expiresAt > nowMillis && client.equals(reservation.client)) count++;
            }
            if (count >= perIpLimit) return false;
            reservations.put(key, new Reservation(client, nowMillis + RESERVATION_TTL_MS));
            return true;
        }
    }

    private static String handshakeKey(String handshake) {
        return "handshake:" + handshake;
    }

    private static void purgeExpired(long nowMillis) {
        reservations.entrySet().removeIf(entry -> entry.getValue().expiresAt <= nowMillis);
    }

    static boolean register(Session session, int limit) {
        synchronized (connections) {
            // Never replace the queue or reject its owner on a repeated open.
            if (connections.containsKey(session)) return true;
            if (connections.size() >= limit) return false;
            connections.put(session, new Peer(session, null));
            return true;
        }
    }

    /** Claim a permit reserved by the HTTP filter; production fails closed without one. */
    static boolean registerReserved(Session session, int limit, String handshake, long nowMillis) {
        synchronized (connections) {
            // Repeated lifecycle callbacks retain the already admitted slot.
            if (connections.containsKey(session)) return true;
            if (handshake == null || handshake.isBlank()) return false;
            purgeExpired(nowMillis);
            String key = handshakeKey(handshake);
            Reservation reservation = reservations.get(key);
            if (reservation == null) return false;
            if (connections.size() >= limit) {
                reservations.remove(key);
                return false;
            }
            reservations.remove(key);
            connections.put(session, new Peer(session, reservation.client));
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
        Object handshake = null;
        try {
            Map<String, Object> properties = session.getUserProperties();
            if (properties != null) handshake = properties.get(HANDSHAKE_KEY);
        } catch (RuntimeException unavailable) {
            LOG.log(System.Logger.Level.DEBUG, "Live handshake properties unavailable: {0}",
                    unavailable.getClass().getSimpleName());
        }
        boolean accepted = registerReserved(session, MAX_CONNECTIONS,
                handshake instanceof String key ? key : null, System.currentTimeMillis());
        if (!accepted) {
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
        private final String clientKey;
        private boolean sending, refresh, pong, lastPong;

        private Peer(Session session, String clientKey) {
            this.session = session;
            this.clientKey = clientKey;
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

    /** Captures the per-handshake nonce before the endpoint is opened. */
    public static final class HandshakeConfigurator extends ServerEndpointConfig.Configurator {
        @Override public void modifyHandshake(ServerEndpointConfig config, HandshakeRequest request, HandshakeResponse response) {
            if (request == null || request.getHeaders() == null) return;
            for (Map.Entry<String, List<String>> header : request.getHeaders().entrySet()) {
                if (!"Sec-WebSocket-Key".equalsIgnoreCase(header.getKey()) || header.getValue() == null) continue;
                for (String value : header.getValue()) {
                    if (value != null && !value.isBlank() && value.length() <= 128) {
                        config.getUserProperties().put(HANDSHAKE_KEY, value.trim());
                        return;
                    }
                }
            }
        }
    }
}

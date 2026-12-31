package campus;

import java.io.IOException;
import java.util.List;
import jakarta.servlet.ServletException;
import org.junit.jupiter.api.Test;
import org.redisson.api.RedissonClient;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import static org.junit.jupiter.api.Assertions.*;

class CampusSecurityEdgeTest {
    private static MockHttpServletRequest client(String peer, String forwarded, String real) {
        var request = new MockHttpServletRequest("GET", "/api/state");
        request.setRemoteAddr(peer);
        if (forwarded != null) request.addHeader("X-Forwarded-For", forwarded);
        if (real != null) request.addHeader("X-Real-IP", real);
        return request;
    }

    @Test void proxyWalkStopsAtFirstUntrustedOrMalformedHop() {
        String proxy = "127.0.0.1", peer = "192.0.2.45", fake = "203.0.113.3";
        assertEquals(peer, CampusSecurity.clientIp(client(peer, fake, fake)));
        assertEquals(peer, CampusSecurity.clientIp(client("0:0:0:0:0:0:0:1", peer, null)));
        assertEquals("unknown", CampusSecurity.clientIp(client(null, fake, fake)));
        assertEquals(peer, CampusSecurity.clientIp(client(proxy, peer, null)));
        assertEquals(peer, CampusSecurity.clientIp(client(proxy, fake + ", " + peer + ", ::1", fake)));
        assertEquals("2001:db8::4", CampusSecurity.clientIp(client(proxy, fake + ", 2001:db8::4", fake)));
        assertEquals(proxy, CampusSecurity.clientIp(client(proxy, "", "::1")));
        assertEquals(peer, CampusSecurity.clientIp(client(proxy, null, peer)));
        assertEquals(proxy, CampusSecurity.clientIp(client(proxy, fake + ", ::1, dead", null)));
        assertEquals(peer, CampusSecurity.clientIp(client(proxy, "::ffff:" + peer, null)));
        assertEquals("2001:db8::4", CampusSecurity.clientIp(client(proxy, "2001:0DB8:0:0:0:0:0:4", null)));
        String longest = "2001:0db8:1234:1234:1234:1234:192.168.100.200";
        assertEquals(45, longest.length());
        assertEquals("2001:db8:1234:1234:1234:1234:c0a8:64c8",
                CampusSecurity.clientIp(client(proxy, null, longest)));
        assertEquals(proxy, CampusSecurity.clientIp(client(proxy, longest + "0", null)));
        for (String bad : List.of("dead", "999.20.0.1", "127.0.1", "a::b::c", "fe80::1%lo",
                "192.0.2.1:80", "a".repeat(65), "bad-host", "")) {
            assertEquals(proxy, CampusSecurity.clientIp(client(proxy, fake + "," + bad, bad)), bad);
        }
    }

    @Test void splitForwardedChainAndAmbiguousRealIpAreHandledConservatively() {
        var chain = client("127.0.0.1", "203.0.113.3", null);
        chain.addHeader("X-Forwarded-For", "192.0.2.45, ::1");
        assertEquals("192.0.2.45", CampusSecurity.clientIp(chain));
        chain.addHeader("X-Forwarded-For", "invalid");
        assertEquals("127.0.0.1", CampusSecurity.clientIp(chain));

        var ambiguous = client("127.0.0.1", null, "192.0.2.45");
        ambiguous.addHeader("X-Real-IP", "203.0.113.3");
        assertEquals("127.0.0.1", CampusSecurity.clientIp(ambiguous));
    }

    @Test void cidrPrefixExtremesInvalidOctetsAndEmptyRules() {
        assertFalse(ApiFilter.isTrustedProxyIp(null, ""));
        assertFalse(ApiFilter.isTrustedProxyIp(" ", " "));
        assertTrue(ApiFilter.isTrustedProxyIp("192.0.2.255", ", 192.0.2.0/24"));
        assertTrue(ApiFilter.isTrustedProxyIp("198.51.100.4", "192.0.2.0/0"));
        assertTrue(ApiFilter.isTrustedProxyIp("198.51.100.4", "198.51.100.4/32"));
        assertFalse(ApiFilter.isTrustedProxyIp("198.51.100.4", "198.51.100.5/32"));
        for (String mask : List.of("-1", "24/extra", "33", "bad", ""))
            assertFalse(ApiFilter.isTrustedProxyIp("192.0.2.1", "192.0.2.0/" + mask));
        for (String addr : List.of("1.2.3", "1234.1.1.1", "1..1.1", "1.x.1.1", "1.2.3.256")) {
            assertFalse(ApiFilter.isTrustedProxyIp(addr, "0.0.0.0/0"));
            assertFalse(ApiFilter.isTrustedProxyIp("192.0.2.1", addr + "/0"));
        }
    }

    @Test void malformedLiveHandshakeNeverReservesAConnection() {
        assertFalse(ApiFilter.isLiveUpgrade(null));
        var request = new MockHttpServletRequest("GET", "/live");
        for (String key : List.of("", " ", "x".repeat(129), "usable")) {
            request.removeHeader("Sec-WebSocket-Key");
            request.addHeader("Sec-WebSocket-Key", key);
            request.removeHeader("Upgrade");
            request.addHeader("Upgrade", "websocket");
            assertFalse(ApiFilter.isLiveUpgrade(request));
        }
        request.addHeader("Connection", "keep-alive, close");
        assertFalse(ApiFilter.isLiveUpgrade(request));
        request.removeHeader("Upgrade");
        request.addHeader("Upgrade", "h2c");
        assertFalse(ApiFilter.isLiveUpgrade(request));
    }

    @Test void localBucketCannotBeBypassedByDistributedSuccessAndBoardHasItsOwnBudget() throws Exception {
        var provider = new DefaultListableBeanFactory().getBeanProvider(RedissonClient.class);
        assertNull(new ApiFilter(provider).tryConsumeDistributed("absent", false));
        var filter = new ApiFilter(provider) {
            @Override Boolean tryConsumeDistributed(String key, boolean board) { return true; }
        };
        var client = client("192.0.2.2", null, null);
        var served = new java.util.concurrent.atomic.AtomicInteger();
        boolean throttled = false;
        for (int i = 0; i < 250; i++) {
            var response = new MockHttpServletResponse();
            filter.doFilter(client, response, (r, s) -> served.incrementAndGet());
            if (response.getStatus() == 429) {
                assertTrue(i >= 180);
                assertEquals(i, served.get());
                assertEquals("1", response.getHeader("Retry-After"));
                throttled = true;
                break;
            }
            assertEquals(200, response.getStatus());
        }
        assertTrue(throttled);
        client.setRequestURI("/api/board");
        var res = new MockHttpServletResponse();
        filter.doFilter(client, res, (r, s) -> res.setStatus(204));
        assertEquals(204, res.getStatus());
        assertThrows(ServletException.class, () -> filter.doFilter(client, new MockHttpServletResponse(),
                (r, s) -> { s.flushBuffer(); throw new IOException("closed transport"); }));
    }

    @Test void distributedLimiterFailureDegradesToBoundedLocalBucketInsteadOf503() throws Exception {
        var provider = new DefaultListableBeanFactory().getBeanProvider(RedissonClient.class);
        var filter = new ApiFilter(provider) {
            @Override Boolean tryConsumeDistributed(String key, boolean board) { return null; }
        };
        long before = campus.infra.RequestMetrics.rateLimitFallbackCount();
        int ok = 0, limited = 0, unavailable = 0;
        for (int i = 0; i < 70; i++) {
            var req = client("198.51.100.77", null, null);
            req.setRequestURI("/api/state");
            var res = new MockHttpServletResponse();
            filter.doFilter(req, res, (r, s) -> res.setStatus(200));
            if (res.getStatus() == 200) ok++;
            else if (res.getStatus() == 429) {
                assertEquals("1", res.getHeader("Retry-After"));
                limited++;
            } else if (res.getStatus() == 503) {
                unavailable++;
            }
        }
        assertEquals(0, unavailable);
        assertEquals(60, ok);
        assertEquals(10, limited);
        long after = campus.infra.RequestMetrics.rateLimitFallbackCount();
        assertEquals(70, after - before);
        assertEquals(after, campus.infra.RequestMetrics.snapshot().get("rateLimitFallback"));
    }

}

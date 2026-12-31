package campus;

import campus.access.Identity;
import campus.community.StudentResume;
import campus.infra.CampusTokens;
import campus.infra.Jdbc;
import campus.infra.SessionRegistry;
import campus.web.EventController;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import jakarta.servlet.Filter;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.sql.SQLException;
import java.time.Duration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.jupiter.api.*;
import org.redisson.api.*;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.AbstractDataSource;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.mock.web.*;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.context.support.AnnotationConfigWebApplicationContext;
import org.springframework.web.servlet.config.annotation.EnableWebMvc;

import static campus.infra.Values.now;
import static org.junit.jupiter.api.Assertions.*;

/** Exercise the production filter chain with a real session store and controllable Redis boundary. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class CampusSecurityChainTest {
    @Configuration(proxyBeanMethods = false)
    @EnableWebSecurity
    @EnableWebMvc
    static class TestWeb {
        @Bean RedisBoundary store() { return new RedisBoundary(); }
        @Bean RedissonClient redis(RedisBoundary store) { return store.client(); }
        @Bean SessionRegistry sessions(ObjectProvider<RedissonClient> redis) { return new SessionRegistry(redis); }
        @Bean SecurityFilterChain security(HttpSecurity http, ObjectProvider<RedissonClient> redis) throws Exception {
            return new CampusSecurity().security(http, redis);
        }
    }

    static class RedisBoundary {
        Long permit = 1L;
        boolean offline, busy, locked, interrupt;
        String key;
        int unlocks;
        final Map<String, String> sessions = new HashMap<>();

        private <T> T stub(Class<T> type, java.lang.reflect.InvocationHandler handler) {
            return type.cast(Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[]{type}, handler));
        }

        RedissonClient client() {
            return stub(RedissonClient.class, (p, method, args) -> switch (method.getName()) {
                case "getScript" -> stub(RScript.class, (s, m, a) -> {
                    assertEquals("eval", m.getName());
                    if (offline) throw new IllegalStateException("unreachable");
                    return permit;
                });
                case "getLock" -> {
                    key = (String) args[0];
                    yield stub(RLock.class, (l, m, a) -> switch (m.getName()) {
                        case "tryLock" -> {
                            if (interrupt) throw new InterruptedException();
                            yield locked = !busy;
                        }
                        case "isHeldByCurrentThread" -> locked;
                        case "unlock" -> { locked = false; unlocks++; yield null; }
                        default -> throw new AssertionError(m);
                    });
                }
                case "getBucket" -> {
                    String name = args[0].toString();
                    yield stub(RBucket.class, (b, m, a) -> switch (m.getName()) {
                        case "set" -> {
                            assertEquals(Duration.ofHours(8), a[1]);
                            sessions.put(name, (String) a[0]);
                            yield null;
                        }
                        case "get" -> sessions.get(name);
                        case "delete" -> sessions.remove(name) != null;
                        default -> throw new AssertionError(m);
                    });
                }
                case "shutdown" -> null;
                case "toString" -> "isolated-redis";
                case "equals" -> p == args[0];
                case "hashCode" -> System.identityHashCode(p);
                default -> throw new AssertionError(method);
            });
        }
    }

    private final MockServletContext servlet = new MockServletContext();
    private final AnnotationConfigWebApplicationContext app = new AnnotationConfigWebApplicationContext();
    private final DynamicRoutingDataSource pools = new DynamicRoutingDataSource(List.of());
    private final DriverManagerDataSource primary = new DriverManagerDataSource(
        "jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1", "sa", "");
    private final JdbcTemplate db = new JdbcTemplate(primary);
    private final String token = Identity.secret();
    private RedisBoundary redis;
    private Filter security;
    private CampusTokens tokens;
    private boolean replicaOffline;
    private int replicaReads;

    @BeforeAll void configure() {
        pools.addDataSource("primary", primary);
        pools.addDataSource("slave", new AbstractDataSource() {
            @Override public java.sql.Connection getConnection() throws SQLException {
                replicaReads++;
                if (replicaOffline) throw new SQLException("read store unavailable");
                return primary.getConnection();
            }
            @Override public java.sql.Connection getConnection(String user, String password) throws SQLException {
                return getConnection();
            }
        });
        app.setServletContext(servlet);
        app.register(TestWeb.class);
        app.refresh();
        servlet.setAttribute(WebApplicationContext.ROOT_WEB_APPLICATION_CONTEXT_ATTRIBUTE, app);
        var jdbc = new Jdbc(pools);
        app.getBeanFactory().registerSingleton("jdbc", jdbc);
        tokens = new CampusTokens(jdbc);
        byte[] ephemeralKey = new byte[32];
        Identity.RANDOM.nextBytes(ephemeralKey);
        ReflectionTestUtils.setField(tokens, "signingKey", ephemeralKey);
        app.getBeanFactory().registerSingleton("tokens", tokens);
        security = app.getBean("springSecurityFilterChain", Filter.class);
        redis = app.getBean(RedisBoundary.class);
        db.execute("create table identities(uid varchar primary key,base_role varchar,status varchar)");
        db.execute("create table login_sessions(digest varchar primary key,uid varchar,expires bigint)");
        db.execute("create table role_grants(uid varchar,gid varchar,role_name varchar,scope_id varchar,expires bigint)");
        db.execute("create table auth_audit(at_time bigint, actor varchar, role_name varchar, action varchar,"
            + "resource_id varchar, result varchar, request_id varchar, node varchar, summary varchar)");
    }

    @BeforeEach void seed() throws Exception {
        redis.permit = 1L;
        redis.locked = redis.busy = redis.interrupt = redis.offline = replicaOffline = false;
        redis.key = null;
        redis.unlocks = replicaReads = 0;
        redis.sessions.clear();
        for (String table : List.of("identities", "login_sessions", "auth_audit", "role_grants"))
            db.update("delete from " + table);
        db.update("insert into identities values ('sam','student','active')");
        db.update("insert into login_sessions values (?, 'sam', ?)", Identity.sha(token), now() + 600);
    }

    @AfterEach void noLeak() {
        assertNull(SecurityContextHolder.getContext().getAuthentication());
        assertNull(Identity.active.get());
        assertFalse(redis.locked);
    }
    @AfterAll void close() throws Exception {
        app.close();
        db.execute("shutdown");
        pools.destroy();
    }

    private MockHttpServletRequest req(String method, String path, String bearer) {
        var r = new MockHttpServletRequest(servlet, method, path);
        r.setServletPath(path);
        if (bearer != null) r.addHeader("Authorization", "Bearer " + bearer);
        return r;
    }

    private MockHttpServletResponse dispatch(MockHttpServletRequest request, int expected, FilterChain chain)
            throws Exception {
        var response = new MockHttpServletResponse();
        var reached = new AtomicBoolean();
        security.doFilter(request, response, (r, s) -> {
            reached.set(true);
            if (chain != null) chain.doFilter(r, s);
        });
        assertEquals(expected, response.getStatus(), request.getMethod() + " " + request.getRequestURI());
        assertEquals(chain != null || expected == 200, reached.get(), request.getRequestURI());
        assertNull(response.getHeader("Set-Cookie"));
        assertNull(request.getSession(false));
        return response;
    }

    @Test void publicProjectionAndLoginAreMethodScoped() throws Exception {
        for (String path : List.of("/api/maps/config", "/api/board", "/api/state", "/api/detail",
                "/api/venueDirectory", "/compat/room", "/compat/room-minutes", "/actuator/health")) {
            dispatch(req("GET", path, null), 200, null);
            dispatch(req("POST", path, null), 401, null);
        }
        for (String path : List.of("/api/auth/login", "/api/auth/register", "/api/auth/recover",
                "/api/face/login", "/api/face/prepare", "/api/passkeys/start", "/api/passkeys/assertion")) {
            dispatch(req("POST", path, null), 200, null);
            dispatch(req("GET", path, null), 401, null);
        }
        dispatch(req("GET", "/assets/map.webp", null), 200, null);
        dispatch(req("GET", "/live", null), 401, null);
        for (String path : List.of("/api/new", "/compat/future", "/private", "/actuator/prometheus"))
            assertTrue(dispatch(req("GET", path, null), 401, null).getContentAsString().contains("请先登录"));
        for (String path : List.of("/compat/study-lab", "/compat/demand"))
            assertTrue(dispatch(req("GET", path, null), 403, null).getContentAsString().contains("查看权限"));
    }

    @Test void csrfCookieAndInternalHeaderCannotStandInForBearer() throws Exception {
        var post = req("POST", "/api/confirm", null);
        post.setCookies(new Cookie("JSESSIONID", token), new Cookie("campusChat", token));
        post.addHeader("X-Internal-Token", Identity.secret());
        post.addHeader("X-CSRF-TOKEN", token);
        post.addHeader("Origin", "https://example.invalid");
        dispatch(post, 401, null);
        assertNull(redis.key);
        for (String auth : List.of("", "Basic a", "Bearer ", "Bearer not-a-jwt", "Bearer " + "x".repeat(2049))) {
            var malformed = req("GET", "/api/history", null);
            malformed.addHeader("Authorization", auth);
            var res = dispatch(malformed, 403, null);
            assertFalse(res.getContentAsString().contains("Bearer"));
        }
        int beforeJoined = replicaReads;
        for (String header : List.of("Authorization", "X-Campus-Grant")) {
            var repeated = req("POST", "/api/join", token);
            if (!header.equals("Authorization")) repeated.addHeader(header, "grant");
            repeated.addHeader(header, "different");
            dispatch(repeated, 403, null);
            var joined = req("GET", "/api/history", token);
            joined.removeHeader(header);
            joined.addHeader(header, header.equals("Authorization") ? "Bearer " + token + ", other" : "a,b");
            dispatch(joined, 403, null);
        }
        assertEquals(beforeJoined, replicaReads, "Reject ambiguous credentials before opening a connection");
        assertNull(redis.key);
    }

    @Test void readReplicaFailureFallsBackButInvalidIdentityNeverRetries() throws Exception {
        var get = req("GET", "/api/history", token);
        replicaOffline = true;
        var res = dispatch(get, 200, (r, s) -> {
            var auth = SecurityContextHolder.getContext().getAuthentication();
            assertEquals("sam", ((Identity.User) auth.getPrincipal()).uid());
            assertEquals("[ROLE_student]", auth.getAuthorities().toString());
        });
        assertEquals(1, replicaReads);
        assertEquals(get.getAttribute("trace"), res.getHeader("X-Request-ID"));
        assertEquals("no-store", res.getHeader("Cache-Control"));
        replicaOffline = false;
        db.update("update login_sessions set expires=?", now() - 1);
        dispatch(req("HEAD", "/api/history", token), 403, null);
        assertEquals(2, replicaReads);
        db.update("update login_sessions set expires=?", now() + 40);
        db.update("update identities set status='closed'");
        dispatch(req("GET", "/api/history", token), 403, null);
    }

    @Test void jwtRequiresMatchingLiveRegistryAndSqlSession() throws Exception {
        var registry = app.getBean(SessionRegistry.class);
        String jwt = tokens.issue("sam");
        String digest = Identity.sha(jwt);
        var path = "/compat/personal-plan";
        registry.issue(digest, "sam");
        dispatch(req("GET", path, jwt), 403, null);
        db.update("insert into login_sessions values (?,'sam',?)", digest, now() + 600);
        dispatch(req("GET", path, jwt), 200, null);
        registry.issue(digest, "other");
        dispatch(req("GET", path, jwt), 403, null);
        registry.revoke(digest);
        dispatch(req("GET", path, jwt), 403, null);
        String expired = tokens.issue("sam", now() - 90000);
        assertThrows(SecurityException.class, () -> CampusTokens.verifiedSubject(req("GET", path, null), expired));
    }

    @Test void roleGateRejectsStudentAndAuditsDeniedWriteWithoutDelegatedIdentityLeak() throws Exception {
        var request = req("POST", "/api/syncGraph", token);
        request.addParameter("id", "untrusted-name");
        var controller = new EventController(null, null, null);
        dispatch(request, 403, (r, s) -> {
            var auth = (Identity.User) SecurityContextHolder.getContext().getAuthentication().getPrincipal();
            controller.bind(auth, request, (HttpServletResponse) s);
            try {
                controller.syncGraph((HttpServletResponse) s);
                fail("Student reached the graph synchronization operation");
            } catch (SecurityException denied) {
                throw denied;
            } catch (Exception other) {
                throw new ServletException(other);
            }
        });
        var row = db.queryForMap("select * from auth_audit");
        assertEquals("sam", row.get("actor"));
        assertEquals("denied", row.get("result"));
        assertEquals("", row.get("resource_id"));
        assertEquals(request.getAttribute("trace"), row.get("request_id"));
        var grant = req("POST", "/api/join", token);
        grant.addHeader("X-Campus-Grant", "missing");
        dispatch(grant, 403, null);
    }

    @Test void bookingLockContentionInterruptAndFailureRelease() throws Exception {
        var invalid = req("POST", "/api/join", token);
        invalid.addParameter("id", "-5");
        dispatch(invalid, 400, null);
        assertNull(redis.key);
        redis.busy = true;
        dispatch(req("POST", "/api/cancel", token), 409, null);
        assertEquals(0, redis.unlocks);
        redis.busy = false;
        redis.interrupt = true;
        try {
            dispatch(req("POST", "/api/confirm", token), 503, null);
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
        redis.interrupt = false;
        var join = req("POST", "/api/join", token);
        join.addParameter("id", "42");
        dispatch(join, 503, (r, s) -> {
            assertTrue(redis.locked);
            throw new IOException("private error");
        });
        assertEquals("campus:booking:42", redis.key);
        assertEquals(1, redis.unlocks);
        dispatch(req("POST", "/api/chatJoin", token), 200, (r, s) -> assertTrue(redis.locked));
        assertEquals(2, redis.unlocks);
        assertEquals(0, replicaReads);
    }

    @Test void rateLimiterDeniesOnTimeoutAndResumesAfterRecovery() throws Exception {
        long fallbackBefore = campus.infra.RequestMetrics.rateLimitFallbackCount();
        redis.offline = true;
        dispatch(req("GET", "/api/board", null), 200, null);
        assertEquals(fallbackBefore + 1, campus.infra.RequestMetrics.rateLimitFallbackCount());
        redis.offline = false;
        redis.permit = null;
        dispatch(req("GET", "/api/board", null), 200, null);
        assertEquals(fallbackBefore + 2, campus.infra.RequestMetrics.rateLimitFallbackCount());
        redis.permit = 0L;
        assertEquals("1", dispatch(req("GET", "/api/board", null), 429, null).getHeader("Retry-After"));
        redis.permit = 1L;
        dispatch(req("GET", "/api/board", null), 200, null);
        assertEquals(fallbackBefore + 2, campus.infra.RequestMetrics.rateLimitFallbackCount());
        var upgraded = req("GET", "/live", null);
        upgraded.addHeader("Upgrade", "websocket");
        upgraded.addHeader("Connection", "keep-alive, Upgrade");
        upgraded.addHeader("Sec-WebSocket-Key", UUID.randomUUID().toString());
        dispatch(upgraded, 200, null);
        assertEquals("3", dispatch(upgraded, 429, null).getHeader("Retry-After"));
    }

    @Test void resumeCookieRequiresStudentAndMatchingTabAndStaysScoped() throws Exception {
        String path = "/compat/student-resume";
        String tab = UUID.randomUUID().toString();
        var save = req("POST", path, token);
        save.setSecure(true);
        save.addHeader("X-Campus-Tab", tab);
        var res = new MockHttpServletResponse();
        StudentResume.serve(save, res);
        assertEquals(200, res.getStatus());
        assertFalse(res.getContentAsString().contains(token));
        var cookie = res.getCookie("campusChat" + tab.replace("-", ""));
        assertNotNull(cookie);
        assertTrue(cookie.isHttpOnly());
        assertTrue(cookie.getSecure());
        assertEquals("Strict", cookie.getAttribute("SameSite"));
        assertEquals(path, cookie.getPath());
        assertEquals(-1, cookie.getMaxAge());
        var anonymous = req("POST", path, null);
        anonymous.setCookies(cookie);
        anonymous.addHeader("X-Campus-Tab", tab);
        assertFalse(dispatch(anonymous, 401, null).getContentAsString().contains(token));
        // Below, isolate the service's tab binding from the chain's Bearer requirement.
        for (String nonce : List.of("bad", UUID.randomUUID().toString(), tab)) {
            var read = req("POST", path, null);
            read.setCookies(cookie);
            read.addHeader("X-Campus-Tab", nonce);
            var answer = new MockHttpServletResponse();
            StudentResume.serve(read, answer);
            assertEquals(nonce.equals(tab) ? 200 : 403, answer.getStatus());
            assertEquals(nonce.equals(tab), answer.getContentAsString().contains(token));
        }
        db.update("delete from login_sessions");
        var revoked = req("POST", path, null);
        revoked.addHeader("X-Campus-Tab", tab);
        revoked.setCookies(cookie);
        var denied = new MockHttpServletResponse();
        StudentResume.serve(revoked, denied);
        assertEquals(403, denied.getStatus());
    }
}

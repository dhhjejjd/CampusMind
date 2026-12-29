package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import javax.sql.DataSource;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.redisson.api.RScript;
import org.redisson.api.RedissonClient;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;
import static org.junit.jupiter.api.Assertions.*;

class ArchitectureHardening344Test {
    private static final Map<String, Object> FACT = Map.of(
        "id", 42, "title", "晚间摄影交流", "place", "图书馆东馆", "reason", "与你的摄影兴趣匹配"
    );

    private static HttpServletRequest fakeRequest(String remoteAddr, Map<String, String> headers, Map<String, Object> attrs) {
        // Keep the supplied header map live so tests can model a client switching
        // grant/token on the same request and verify cache invalidation.
        Map<String, String> headerSource = headers == null ? new HashMap<>() : headers;
        Map<String, Object> attrMap = attrs == null ? new HashMap<>() : attrs;
        return (HttpServletRequest) Proxy.newProxyInstance(
            ArchitectureHardening344Test.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class},
            (p, m, args) -> switch (m.getName()) {
                case "getRemoteAddr" -> remoteAddr;
                case "getHeaders" -> java.util.Collections.enumeration(headerSource.entrySet().stream()
                    .filter(e -> e.getKey().equalsIgnoreCase(String.valueOf(args[0])))
                    .map(Map.Entry::getValue).toList());
                case "getHeader" -> headerSource.entrySet().stream()
                    .filter(e -> e.getKey().equalsIgnoreCase(String.valueOf(args[0])))
                    .map(Map.Entry::getValue).findFirst().orElse(null);
                case "getAttribute" -> attrMap.get(String.valueOf(args[0]));
                case "setAttribute" -> {
                    attrMap.put(String.valueOf(args[0]), args[1]);
                    yield null;
                }
                case "removeAttribute" -> {
                    attrMap.remove(String.valueOf(args[0]));
                    yield null;
                }
                default -> throw new AssertionError("Unexpected HttpServletRequest call: " + m.getName());
            }
        );
    }

    private static Connection fakeAuthConnection(AtomicInteger queryCount, Map<String, Map<String, Object>> sessionsByDigest) {
        return (Connection) Proxy.newProxyInstance(
            ArchitectureHardening344Test.class.getClassLoader(),
            new Class<?>[]{Connection.class},
            (p, m, args) -> switch (m.getName()) {
                case "prepareStatement" -> {
                    queryCount.incrementAndGet();
                    String sql = String.valueOf(args[0]);
                    List<Object> params = new ArrayList<>();
                    yield fakePreparedStatement(sql, params, sessionsByDigest);
                }
                case "close" -> null;
                default -> throw new AssertionError("Unexpected Connection call: " + m.getName());
            }
        );
    }

    private static PreparedStatement fakePreparedStatement(
        String sql,
        List<Object> params,
        Map<String, Map<String, Object>> sessionsByDigest
    ) {
        return (PreparedStatement) Proxy.newProxyInstance(
            ArchitectureHardening344Test.class.getClassLoader(),
            new Class<?>[]{PreparedStatement.class},
            (p, m, args) -> switch (m.getName()) {
                case "setObject" -> {
                    int idx = (Integer) args[0] - 1;
                    while (params.size() <= idx) params.add(null);
                    params.set(idx, args[1]);
                    yield null;
                }
                case "executeQuery" -> {
                    if (sql.contains("FROM login_sessions")) {
                        String digest = String.valueOf(params.get(0));
                        Map<String, Object> row = sessionsByDigest.get(digest);
                        yield fakeResultSet(row == null ? List.of() : List.of(row), List.of("uid", "base_role"));
                    }
                    if (sql.contains("FROM role_grants")) {
                        String gid = String.valueOf(params.get(1));
                        if ("grant-club".equals(gid)) {
                            yield fakeResultSet(
                                List.of(Map.of("role_name", "club", "scope_id", "club_photo")),
                                List.of("role_name", "scope_id")
                            );
                        }
                        yield fakeResultSet(List.of(), List.of("role_name", "scope_id"));
                    }
                    throw new AssertionError("Unexpected SQL: " + sql);
                }
                case "close" -> null;
                default -> throw new AssertionError("Unexpected PreparedStatement call: " + m.getName());
            }
        );
    }

    private static ResultSet fakeResultSet(List<Map<String, Object>> rows, List<String> columns) {
        AtomicInteger cursor = new AtomicInteger(-1);
        ResultSetMetaData meta = (ResultSetMetaData) Proxy.newProxyInstance(
            ArchitectureHardening344Test.class.getClassLoader(),
            new Class<?>[]{ResultSetMetaData.class},
            (p, m, args) -> switch (m.getName()) {
                case "getColumnCount" -> columns.size();
                case "getColumnLabel" -> columns.get((Integer) args[0] - 1);
                default -> throw new AssertionError("Unexpected ResultSetMetaData call: " + m.getName());
            }
        );
        return (ResultSet) Proxy.newProxyInstance(
            ArchitectureHardening344Test.class.getClassLoader(),
            new Class<?>[]{ResultSet.class},
            (p, m, args) -> switch (m.getName()) {
                case "next" -> cursor.incrementAndGet() < rows.size();
                case "getMetaData" -> meta;
                case "getObject" -> rows.get(cursor.get()).get(columns.get((Integer) args[0] - 1));
                case "close" -> null;
                default -> throw new AssertionError("Unexpected ResultSet call: " + m.getName());
            }
        );
    }

    private static JsonNode plan(String jsonText) throws Exception {
        return Api.json.readTree(jsonText);
    }

    @Test void clientIpWalksXffRightToLeftAndIgnoresUntrustedProxy() {
        assertTrue(ApiFilter.isTrustedProxyIp("172.18.0.3", "127.0.0.1,172.16.0.0/12"));
        assertFalse(ApiFilter.isTrustedProxyIp("172.32.0.3", "127.0.0.1,172.16.0.0/12"));
        assertFalse(ApiFilter.isTrustedProxyIp("172.18.999.3", "172.16.0.0/12"));

        var spoofedThroughLocal = fakeRequest(
            "127.0.0.1",
            Map.of("X-Forwarded-For", "1.2.3.4, 198.51.100.7"),
            null
        );
        assertEquals("198.51.100.7", ApiFilter.clientIp(spoofedThroughLocal));

        var multiProxyHop = fakeRequest(
            "::1",
            Map.of("X-Forwarded-For", "1.2.3.4, 198.51.100.9, 127.0.0.1, ::1"),
            null
        );
        assertEquals("198.51.100.9", ApiFilter.clientIp(multiProxyHop));

        var directUntrustedClient = fakeRequest(
            "203.0.113.5",
            Map.of("X-Forwarded-For", "1.2.3.4", "X-Real-IP", "8.8.8.8"),
            null
        );
        assertEquals("203.0.113.5", ApiFilter.clientIp(directUntrustedClient));

        var onlyTrustedAndInvalid = fakeRequest(
            "127.0.0.1",
            Map.of("X-Forwarded-For", "not-an-ip, 127.0.0.1", "X-Real-IP", "198.51.100.42"),
            null
        );
        assertEquals("198.51.100.42", ApiFilter.clientIp(onlyTrustedAndInvalid));
    }

    @Test void redisRateLimiterExecutesSingleAtomicLuaEval() {
        AtomicInteger evalCalls = new AtomicInteger();
        AtomicInteger rateLimiterCalls = new AtomicInteger();
        var nextReturn = new Object[]{1L};

        RScript script = (RScript) Proxy.newProxyInstance(
            getClass().getClassLoader(),
            new Class<?>[]{RScript.class},
            (p, m, args) -> {
                if ("eval".equals(m.getName())) {
                    evalCalls.incrementAndGet();
                    String lua = String.valueOf(args[1]);
                    assertTrue(lua.contains("HMGET") && lua.contains("PEXPIRE"), "Expected continuous token-bucket Lua");
                    Object[] argv = (Object[]) args[4];
                    assertEquals(3, argv.length);
                    assertEquals("60000", String.valueOf(argv[1]));
                    assertTrue(Long.parseLong(String.valueOf(argv[2])) > 1_700_000_000_000L);
                    if (nextReturn[0] instanceof RuntimeException ex) throw ex;
                    return nextReturn[0];
                }
                throw new AssertionError("Unexpected RScript call: " + m.getName());
            }
        );
        RedissonClient client = (RedissonClient) Proxy.newProxyInstance(
            getClass().getClassLoader(),
            new Class<?>[]{RedissonClient.class},
            (p, m, args) -> switch (m.getName()) {
                case "getScript" -> script;
                case "getRateLimiter" -> {
                    rateLimiterCalls.incrementAndGet();
                    throw new AssertionError("Legacy multi-roundtrip RRateLimiter must not be used");
                }
                default -> throw new AssertionError("Unexpected RedissonClient call: " + m.getName());
            }
        );
        @SuppressWarnings("unchecked")
        ObjectProvider<RedissonClient> provider = (ObjectProvider<RedissonClient>) Proxy.newProxyInstance(
            getClass().getClassLoader(),
            new Class<?>[]{ObjectProvider.class},
            (p, m, args) -> switch (m.getName()) {
                case "getIfAvailable", "getObject" -> client;
                default -> throw new AssertionError("Unexpected ObjectProvider call: " + m.getName());
            }
        );

        ApiFilter filter = new ApiFilter(provider);
        assertEquals(Boolean.TRUE, filter.tryConsumeDistributed("api:uid:stu1", false));
        nextReturn[0] = 0L;
        assertEquals(Boolean.FALSE, filter.tryConsumeDistributed("api:uid:stu1", false));
        nextReturn[0] = new RuntimeException("redis down");
        assertNull(filter.tryConsumeDistributed("api:uid:stu1", false));

        assertEquals(3, evalCalls.get());
        assertEquals(0, rateLimiterCalls.get());
    }

    @Test void identifyCachesVerifiedUserPerRequestAndInvalidatesOnHeaderChange() throws Exception {
        String tokenA = "a".repeat(43);
        String tokenB = "b".repeat(43);
        Map<String, Map<String, Object>> sessions = Map.of(
            Identity.sha(tokenA), Map.of("uid", "stu-a", "base_role", "student"),
            Identity.sha(tokenB), Map.of("uid", "stu-b", "base_role", "student")
        );
        AtomicInteger queries = new AtomicInteger();
        Connection conn = fakeAuthConnection(queries, sessions);

        Map<String, String> headers = new HashMap<>();
        headers.put("Authorization", "Bearer " + tokenA);
        HttpServletRequest req = fakeRequest("127.0.0.1", headers, new HashMap<>());

        var first = Identity.identify(conn, req);
        assertEquals("stu-a", first.uid());
        assertEquals("student", first.role());
        assertEquals(1, queries.get());

        // Second call on the same request hits cache with zero SQL queries.
        var second = Identity.identify(null, req);
        assertSame(first, second);
        assertEquals(1, queries.get());

        // Changing X-Campus-Grant invalidates the cache.
        headers.put("X-Campus-Grant", "grant-club");
        var delegated = Identity.identify(conn, req);
        assertEquals("club", delegated.role());
        assertEquals("club_photo", delegated.effective());
        assertEquals(3, queries.get());

        // Changing Authorization invalidates the cache again.
        headers.remove("X-Campus-Grant");
        headers.put("Authorization", "Bearer " + tokenB);
        var switched = Identity.identify(conn, req);
        assertEquals("stu-b", switched.uid());
        assertEquals(4, queries.get());
    }

    @Test void bookingServiceChecksEligibilityOutsideTransactionAndNeverOpensTxWhenIneligible() throws Exception {
        AtomicBoolean txActive = new AtomicBoolean(false);
        AtomicInteger txBegins = new AtomicInteger();
        AtomicInteger connOpens = new AtomicInteger();
        AtomicInteger connCloses = new AtomicInteger();
        AtomicInteger mapperCalls = new AtomicInteger();
        AtomicBoolean eligibilitySawNoTx = new AtomicBoolean(false);
        AtomicBoolean eligibilitySawNoOpenConn = new AtomicBoolean(false);

        String token = "c".repeat(43);
        Map<String, Map<String, Object>> sessions = Map.of(
            Identity.sha(token), Map.of("uid", "stu-1", "base_role", "student")
        );
        AtomicInteger authQueries = new AtomicInteger();

        DataSource ds = (DataSource) Proxy.newProxyInstance(
            getClass().getClassLoader(),
            new Class<?>[]{DataSource.class},
            (p, m, args) -> {
                if ("getConnection".equals(m.getName())) {
                    connOpens.incrementAndGet();
                    Connection inner = fakeAuthConnection(authQueries, sessions);
                    return Proxy.newProxyInstance(
                        getClass().getClassLoader(),
                        new Class<?>[]{Connection.class},
                        (cp, cm, cargs) -> {
                            if ("close".equals(cm.getName())) {
                                connCloses.incrementAndGet();
                                return null;
                            }
                            return cm.invoke(inner, cargs);
                        }
                    );
                }
                throw new AssertionError("Unexpected DataSource call: " + m.getName());
            }
        );
        BookingMapper mapper = (BookingMapper) Proxy.newProxyInstance(
            getClass().getClassLoader(),
            new Class<?>[]{BookingMapper.class},
            (p, m, args) -> {
                mapperCalls.incrementAndGet();
                throw new AssertionError("BookingMapper must not be called when ineligible");
            }
        );
        PlatformTransactionManager txManager = new PlatformTransactionManager() {
            @Override public TransactionStatus getTransaction(TransactionDefinition def) {
                assertEquals(TransactionDefinition.ISOLATION_READ_COMMITTED, def.getIsolationLevel());
                txBegins.incrementAndGet();
                txActive.set(true);
                return new SimpleTransactionStatus();
            }
            @Override public void commit(TransactionStatus status) { txActive.set(false); }
            @Override public void rollback(TransactionStatus status) { txActive.set(false); }
        };
        var template = new TransactionTemplate(txManager);
        template.setIsolationLevel(TransactionDefinition.ISOLATION_READ_COMMITTED);

        BookingService service = new BookingService(mapper, ds, template, uid -> {
            eligibilitySawNoTx.set(!txActive.get());
            eligibilitySawNoOpenConn.set(connOpens.get() == connCloses.get());
            throw new IllegalArgumentException("报名资格不符");
        });

        // Case 1: direct invocation without ApiFilter cache closes short auth connection before eligibility check.
        HttpServletRequest directReq = fakeRequest(
            "127.0.0.1",
            Map.of("Authorization", "Bearer " + token),
            new HashMap<>()
        );
        assertThrows(IllegalArgumentException.class, () -> service.command(7, "join", directReq));
        assertTrue(eligibilitySawNoTx.get());
        assertTrue(eligibilitySawNoOpenConn.get());
        assertEquals(0, txBegins.get());
        assertEquals(0, mapperCalls.get());
        assertEquals(1, connOpens.get());
        assertEquals(1, connCloses.get());

        // Case 2: cached request from ApiFilter opens zero connections before rejecting ineligible user.
        assertThrows(IllegalArgumentException.class, () -> service.command(7, "join", directReq));
        assertEquals(1, connOpens.get());
        assertEquals(0, txBegins.get());
        assertEquals(0, mapperCalls.get());
    }

    @Test void agentActionCardsHonorStructuredPlanAndSuppressNegations() throws Exception {
        assertTrue(AgentActionCards.build("不要整理笔记", plan("{\"tool\":\"note\"}"), List.of(), false).isEmpty());
        assertTrue(AgentActionCards.build("不用打开隐私库", plan("{\"tool\":\"general\"}"), List.of(), false).isEmpty());
        assertTrue(AgentActionCards.build("不需要核对冲突", plan("{\"tool\":\"conflict\"}"), List.of(), false).isEmpty());
        assertTrue(AgentActionCards.build("不要推荐活动", plan("{\"tool\":\"recommend\"}"), List.of(FACT), true).isEmpty());

        var mixed = AgentActionCards.build(
            "不要整理笔记，帮我推荐适合的活动",
            plan("{\"tool\":\"recommend\"}"),
            List.of(FACT),
            true
        );
        assertTrue(mixed.stream().anyMatch(c -> "recommendation".equals(c.get("kind"))));
        assertTrue(mixed.stream().noneMatch(c -> "noteOrganize".equals(c.get("kind"))));

        var swapPlan = AgentActionCards.build("", plan("{\"tool\":\"swap\"}"), List.of(FACT), false);
        assertTrue(swapPlan.stream().anyMatch(c -> "swapComparison".equals(c.get("kind"))));

        var conflictPlan = AgentActionCards.build("检查安排", plan("{\"tool\":\"conflict\"}"), List.of(), false);
        assertTrue(conflictPlan.stream().anyMatch(c -> "conflictReview".equals(c.get("kind"))));

        var notePlan = AgentActionCards.build("处理一下", plan("{\"tool\":\"note\"}"), List.of(), false);
        assertTrue(notePlan.stream().anyMatch(c -> "noteOrganize".equals(c.get("kind"))));
    }

    @Test void cloudGatewayPrefersCampusMindSecretDirWithLegacyFallback(@TempDir Path home) throws Exception {
        assertEquals(
            home.resolve(".campusmind"),
            CloudGateway.resolveSecretDir("", home.toString())
        );
        Path override = home.resolve("custom-secrets");
        assertEquals(
            override,
            CloudGateway.resolveSecretDir(override.toString(), home.toString())
        );
        Path legacy = Files.createDirectories(home.resolve(".zhixing-campus"));
        assertEquals(
            legacy,
            CloudGateway.resolveSecretDir(null, home.toString())
        );
    }

    @Test void virtualThreadsPropertyAndExplicitDemoBootstrapAreEnforced() throws Exception {
        var props = new Properties();
        try (var in = getClass().getResourceAsStream("/application.properties")) {
            assertNotNull(in);
            props.load(in);
        }
        assertEquals("true", props.getProperty("spring.threads.virtual.enabled"));

        try (var conn = java.sql.DriverManager.getConnection("jdbc:h2:mem:demoboot;MODE=MySQL;DATABASE_TO_LOWER=TRUE")) {
            Jdbc.change(conn, "CREATE TABLE identities(uid VARCHAR(32) PRIMARY KEY, pw VARCHAR(180) NOT NULL, recovery CHAR(64) NOT NULL, base_role VARCHAR(16) NOT NULL, display_name VARCHAR(80) NOT NULL, status VARCHAR(16) NOT NULL, personalized INT NOT NULL DEFAULT 1, eligible INT NOT NULL DEFAULT 1, dataset VARCHAR(36))");
            Jdbc.change(conn, "CREATE TABLE club_gates(club_id VARCHAR(32) PRIMARY KEY, gate_id VARCHAR(32) NOT NULL)");
            Jdbc.change(conn, "CREATE TABLE campus_venues(id VARCHAR(36) PRIMARY KEY, name VARCHAR(120) NOT NULL UNIQUE, seats INT NOT NULL, equipment VARCHAR(250) NOT NULL, availability VARCHAR(16) NOT NULL, directions VARCHAR(250) NOT NULL, version INT NOT NULL)");
            var roster = new LinkedHashMap<String, campus.access.Accounts.Account>();
            roster.put("s001", new campus.access.Accounts.Account("s001", "student", "学生 · 示范账号A", "", true, true));
            roster.put("club", new campus.access.Accounts.Account("club", "club", "社团 · 示范社团A", "gate", false, true));
            roster.put("gate", new campus.access.Accounts.Account("gate", "gate", "核验 · 示范签到台A", "", false, true));

            assertThrows(IllegalStateException.class, () -> campus.access.Accounts.bootstrapDemoAccounts(conn, "", roster));
            assertThrows(IllegalArgumentException.class, () -> campus.access.Accounts.bootstrapDemoAccounts(conn, "short", roster));

            String demoCode = "DemoReview#2026!";
            assertEquals(3, campus.access.Accounts.bootstrapDemoAccounts(conn, demoCode, roster));
            assertEquals(0, campus.access.Accounts.bootstrapDemoAccounts(conn, demoCode, roster));
            var rows = Jdbc.rows(conn, "SELECT pw, eligible FROM identities WHERE uid=?", "s001");
            assertEquals(1, rows.size());
            assertTrue(Identity.matches(demoCode, rows.get(0).get("pw").toString()));
            assertEquals(1, ((Number) rows.get(0).get("eligible")).intValue());
            assertEquals(1, Jdbc.rows(conn, "SELECT gate_id FROM club_gates WHERE club_id='club'").size());
            assertEquals(6, Jdbc.rows(conn, "SELECT id FROM campus_venues").size());
        }
    }
}

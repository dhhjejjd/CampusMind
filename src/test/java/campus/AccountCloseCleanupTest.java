package campus;

import campus.access.Identity;
import com.sun.net.httpserver.HttpServer;
import jakarta.servlet.http.HttpServletRequest;
import java.io.OutputStream;
import java.lang.reflect.Proxy;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.*;
import java.util.concurrent.CopyOnWriteArrayList;
import org.junit.jupiter.api.*;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AccountCloseCleanupTest {
    private static final String PASSWORD = "StrongPassword123!";
    private static String PASSWORD_HASH;

    private Connection c;
    private HttpServer aiServer;
    private final List<String> aiCalls = new CopyOnWriteArrayList<>();

    @BeforeAll static void computeHash() throws Exception {
        PASSWORD_HASH = Identity.hash(PASSWORD);
    }

    @BeforeEach void setup() throws Exception {
        String url = "jdbc:h2:mem:close_" + UUID.randomUUID() + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE;LOCK_TIMEOUT=5000";
        c = DriverManager.getConnection(url);
        c.setAutoCommit(false);
        for (String sql : List.of(
            "CREATE TABLE calendar_lock(id INT PRIMARY KEY)",
            "INSERT INTO calendar_lock VALUES(1)",
            "CREATE TABLE identities(uid VARCHAR(32) PRIMARY KEY, pw VARCHAR(256), recovery VARCHAR(128), base_role VARCHAR(16), display_name VARCHAR(64), status VARCHAR(16), personalized INT DEFAULT 0)",
            "CREATE TABLE campus_time_action(digest VARCHAR(64), kind VARCHAR(32), subject_id VARCHAR(32), event_id INT, revision BIGINT, ticket_id BIGINT, expires BIGINT)",
            "CREATE TABLE tickets(id BIGINT AUTO_INCREMENT PRIMARY KEY, event_id INT, student VARCHAR(32), state VARCHAR(16), token VARCHAR(64))",
            "CREATE TABLE attendance_challenge(issuer VARCHAR(32))",
            "CREATE TABLE attendance_receipt(student VARCHAR(32))",
            "CREATE TABLE attendance_correction(student VARCHAR(32))",
            "CREATE TABLE notices(student VARCHAR(32))",
            "CREATE TABLE change_receipts(student VARCHAR(32))",
            "CREATE TABLE round_member(uid VARCHAR(32))",
            "CREATE TABLE audit_log(actor VARCHAR(32))",
            "CREATE TABLE graph_forget(uid VARCHAR(32) PRIMARY KEY)",
            "CREATE TABLE account_picture(uid VARCHAR(32) PRIMARY KEY)",
            "CREATE TABLE role_grants(gid VARCHAR(36), uid VARCHAR(32), role_name VARCHAR(16), scope_id VARCHAR(64), expires BIGINT)",
            "CREATE TABLE login_sessions(digest VARCHAR(64) PRIMARY KEY, uid VARCHAR(32), expires BIGINT)",
            "CREATE TABLE auth_audit(seq BIGINT PRIMARY KEY AUTO_INCREMENT, at_time BIGINT, actor VARCHAR(64), role_name VARCHAR(16), action VARCHAR(64), resource_id VARCHAR(80), result VARCHAR(16), request_id VARCHAR(64), node VARCHAR(80), summary VARCHAR(250))",
            "CREATE TABLE assistant_todo(owner_uid VARCHAR(64) NOT NULL, task_id VARCHAR(36) NOT NULL, title VARCHAR(160) NOT NULL, due_at BIGINT NOT NULL, stage VARCHAR(16) NOT NULL, revision INT NOT NULL, PRIMARY KEY(owner_uid, task_id))",
            "CREATE TABLE assistant_preference(owner_uid VARCHAR(64) PRIMARY KEY, interest VARCHAR(16) NOT NULL, gap_min INT NOT NULL, paused INT NOT NULL, quiet INT NOT NULL, revision INT NOT NULL)",
            "CREATE TABLE assistant_alert(owner_uid VARCHAR(64) PRIMARY KEY, lead_min INT NOT NULL, topic VARCHAR(16) NOT NULL, week_day INT NOT NULL, at_hour INT NOT NULL, quiet INT NOT NULL, paused INT NOT NULL, revision INT NOT NULL)"
        )) {
            change(c, sql);
        }
        change(c, "INSERT INTO identities VALUES('stu1',?,'rec','student','Student 1','active',1)", PASSWORD_HASH);
        change(c, "INSERT INTO identities VALUES('stu2',?,'rec','student','Student 2','active',1)", PASSWORD_HASH);
        change(c, "INSERT INTO assistant_todo VALUES('stu1','t1','Mine',1000,'open',1),('stu2','t2','Other',1000,'open',1)");
        change(c, "INSERT INTO assistant_preference VALUES('stu1','sport',15,0,0,1),('stu2','art',30,0,0,1)");
        change(c, "INSERT INTO assistant_alert VALUES('stu1',15,'sport',1,9,0,0,1),('stu2',30,'art',2,10,0,0,1)");
        c.commit();
        aiCalls.clear();
    }

    @AfterEach void teardown() throws Exception {
        AccountActions.aiBaseOverride = null;
        if (aiServer != null) aiServer.stop(0);
        if (c != null) c.close();
    }

    private static HttpServletRequest closeRequest(String bearer) {
        return (HttpServletRequest) Proxy.newProxyInstance(
            HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class},
            (p, m, args) -> switch (m.getName()) {
                case "getMethod" -> "POST";
                case "getParameter" -> "current".equals(args[0]) ? PASSWORD : null;
                case "getHeader" -> "Authorization".equals(args[0]) ? bearer : null;
                case "getAttribute" -> "trace".equals(args[0]) ? "trace-close-test" : null;
                default -> null;
            });
    }

    private static void send(com.sun.net.httpserver.HttpExchange ex, int status, String json) throws java.io.IOException {
        byte[] body = json.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().add("Content-Type", "application/json");
        ex.sendResponseHeaders(status, body.length);
        try (OutputStream out = ex.getResponseBody()) {
            out.write(body);
        }
    }

    @Test void closeCleansAssistantTablesAndDeletesAiFaceAndDocumentsIdempotently() throws Exception {
        aiServer = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        aiServer.createContext("/", ex -> {
            String key = ex.getRequestMethod() + " " + ex.getRequestURI().getPath();
            String auth = Objects.toString(ex.getRequestHeaders().getFirst("Authorization"), "");
            aiCalls.add(key + "|" + auth);
            if ("DELETE /users/stu1/face".equals(key)) send(ex, 200, "{\"enrolled\":false}");
            else if ("GET /users/stu1/documents".equals(key)) {
                send(ex, 200, "[{\"id\":\"doc-1\",\"scope\":\"personal\"},{\"id\":\"doc-2\",\"scope\":\"course\"}]");
            } else if ("DELETE /users/stu1/scopes/personal/documents/doc-1".equals(key)) {
                send(ex, 202, "{\"ok\":true}");
            } else if ("DELETE /users/stu1/scopes/course/documents/doc-2".equals(key)) {
                send(ex, 404, "{\"detail\":\"gone\"}");
            } else {
                send(ex, 500, "{}");
            }
        });
        aiServer.start();
        AccountActions.aiBaseOverride = URI.create("http://127.0.0.1:" + aiServer.getAddress().getPort());

        var user = new Identity.User("stu1", "student", "stu1", "", "sess1");
        AccountActions.handle(c, closeRequest("Bearer tok-1"), "close", user);
        c.commit();

        for (String table : List.of("assistant_todo", "assistant_preference", "assistant_alert")) {
            assertTrue(rows(c, "SELECT * FROM " + table + " WHERE owner_uid='stu1'").isEmpty(), table);
            assertEquals(1, rows(c, "SELECT * FROM " + table + " WHERE owner_uid='stu2'").size(), table);
        }
        assertEquals("closed", rows(c, "SELECT status FROM identities WHERE uid='stu1'").get(0).get("status"));
        assertTrue(aiCalls.contains("DELETE /users/stu1/face|Bearer tok-1"));
        assertTrue(aiCalls.contains("GET /users/stu1/documents|Bearer tok-1"));
        assertTrue(aiCalls.contains("DELETE /users/stu1/scopes/personal/documents/doc-1|Bearer tok-1"));
        assertTrue(aiCalls.contains("DELETE /users/stu1/scopes/course/documents/doc-2|Bearer tok-1"));
        var audits = rows(c, "SELECT result, summary FROM auth_audit WHERE action='close_ai_cleanup' AND actor='stu1'");
        assertEquals(1, audits.size());
        assertEquals("ok", audits.get(0).get("result"));
    }

    @Test void closeWritesPendingRetryAuditMarkerWhenAiCleanupFails() throws Exception {
        aiServer = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        aiServer.createContext("/", ex -> {
            String key = ex.getRequestMethod() + " " + ex.getRequestURI().getPath();
            aiCalls.add(key);
            if ("DELETE /users/stu1/face".equals(key)) send(ex, 503, "{}");
            else send(ex, 500, "{}");
        });
        aiServer.start();
        AccountActions.aiBaseOverride = URI.create("http://127.0.0.1:" + aiServer.getAddress().getPort());

        var user = new Identity.User("stu1", "student", "stu1", "", "sess1");
        AccountActions.handle(c, closeRequest("Bearer tok-2"), "close", user);
        c.commit();

        assertEquals("closed", rows(c, "SELECT status FROM identities WHERE uid='stu1'").get(0).get("status"));
        assertTrue(rows(c, "SELECT * FROM assistant_todo WHERE owner_uid='stu1'").isEmpty());
        assertTrue(rows(c, "SELECT * FROM assistant_preference WHERE owner_uid='stu1'").isEmpty());
        assertTrue(rows(c, "SELECT * FROM assistant_alert WHERE owner_uid='stu1'").isEmpty());
        var audits = rows(c, "SELECT result, summary FROM auth_audit WHERE action='close_ai_cleanup' AND actor='stu1'");
        assertEquals(1, audits.size());
        assertEquals("pending_retry", audits.get(0).get("result"));
        String summary = String.valueOf(audits.get(0).get("summary"));
        assertTrue(summary.contains("face:503"), summary);
        assertTrue(summary.contains("documents:500"), summary);
    }
}

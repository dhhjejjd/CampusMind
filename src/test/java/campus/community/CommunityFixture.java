package campus.community;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.Values;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.mock.web.MockServletContext;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.context.support.GenericWebApplicationContext;

import static org.junit.jupiter.api.Assertions.*;

/** Each handler gets a new JDBC connection. The observer only sees committed changes. */
abstract class CommunityFixture {
    @FunctionalInterface
    interface Endpoint {
        void serve(HttpServletRequest request, HttpServletResponse response) throws IOException;
    }

    private final MockServletContext servlet = new MockServletContext();
    private final GenericWebApplicationContext context = new GenericWebApplicationContext(servlet);
    private final DynamicRoutingDataSource pools = new DynamicRoutingDataSource(List.of());
    private final Map<String,String> sessions = new HashMap<>();
    final long now = Values.now();
    Connection observer;

    @BeforeEach
    void prepare() throws Exception {
        var source = new DriverManagerDataSource("jdbc:h2:mem:" + id() + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        pools.addDataSource("primary", source);
        context.getBeanFactory().registerSingleton("jdbc", new Jdbc(pools));
        context.refresh();
        servlet.setAttribute(WebApplicationContext.ROOT_WEB_APPLICATION_CONTEXT_ATTRIBUTE, context);
        observer = source.getConnection();
        runSql("""
            CREATE TABLE calendar_lock(id INT PRIMARY KEY);
            INSERT INTO calendar_lock VALUES(1);
            CREATE TABLE identities(uid VARCHAR PRIMARY KEY, base_role VARCHAR, status VARCHAR,
                display_name VARCHAR, personalized INT DEFAULT 1, eligible INT DEFAULT 1);
            CREATE TABLE login_sessions(digest VARCHAR PRIMARY KEY, uid VARCHAR, expires BIGINT);
            CREATE TABLE auth_audit(at_time BIGINT, actor VARCHAR, role_name VARCHAR, action VARCHAR,
                resource_id VARCHAR, result VARCHAR, request_id VARCHAR, node VARCHAR, summary VARCHAR);
            CREATE TABLE events(id INT AUTO_INCREMENT PRIMARY KEY, owner VARCHAR, phase VARCHAR DEFAULT 'draft',
                title VARCHAR, place VARCHAR, starts BIGINT, ends BIGINT, deadline BIGINT, capacity INT,
                revision INT DEFAULT 1, offer_seconds BIGINT DEFAULT 0, gate_user VARCHAR);
            CREATE TABLE tickets(id INT AUTO_INCREMENT PRIMARY KEY, event_id INT, student VARCHAR,
                state VARCHAR, expires BIGINT DEFAULT 0);
            CREATE TABLE notices(id INT AUTO_INCREMENT PRIMARY KEY, event_id INT, student VARCHAR,
                body VARCHAR, ack INT DEFAULT 0, seen INT DEFAULT 0, is_read INT DEFAULT 0);
            CREATE TABLE event_resource(event_id INT, kind VARCHAR, resource_key VARCHAR, starts BIGINT, ends BIGINT);
            CREATE TABLE event_shift(event_id INT, student VARCHAR, stage VARCHAR, starts BIGINT, ends BIGINT);
            CREATE TABLE campus_venues(name VARCHAR PRIMARY KEY, seats INT, availability VARCHAR, directions VARCHAR);
            INSERT INTO campus_venues VALUES('Room A',40,'open','East'),('Room B',30,'open','West');
            CREATE TABLE club_gates(club_id VARCHAR, gate_id VARCHAR);
            INSERT INTO club_gates VALUES('host','gate');
            CREATE TABLE outbox(event_id INT, action VARCHAR);
            """);
        for (var user : List.of("learner", "mentor", "other", "fourth", "fifth")) addUser(user, "student");
        addUser("host", "club");
        addUser("admin", "admin");
    }

    @AfterEach
    void close() throws Exception {
        Identity.active.remove();
        if (observer != null) observer.close();
        context.close();
        pools.destroy();
    }

    private void addUser(String user, String role) throws Exception {
        var token = Identity.secret();
        sessions.put(user, token);
        update("INSERT INTO identities(uid,base_role,status,display_name) VALUES(?,?,'active',?)", user, role, user);
        update("INSERT INTO login_sessions VALUES(?,?,?)", Identity.sha(token), user, now + 86400);
    }

    void schema(String name) throws Exception {
        runSql(Files.readString(Path.of("src/main/webapp/WEB-INF", name + ".sql")));
    }

    void runSql(String ddl) throws Exception {
        for (var sql : ddl.split(";")) if (!sql.isBlank()) update(sql);
    }

    void update(String sql, Object... params) throws Exception {
        Jdbc.change(observer, sql, params);
    }

    Object scalar(String sql, Object... params) throws Exception {
        var rows = Jdbc.rows(observer, sql, params);
        assertEquals(1, rows.size(), sql);
        assertEquals(1, rows.get(0).size(), sql);
        return rows.get(0).values().iterator().next();
    }

    int event(String title, long starts, long ends) throws Exception {
        update("""
            INSERT INTO events(owner,phase,title,place,starts,ends,deadline,capacity)
            VALUES('host','live',?,'Room A',?,?,?,20)
            """, title, starts, ends, starts);
        return (int) scalar("SELECT id FROM events WHERE title=?", title);
    }

    static String id() { return UUID.randomUUID().toString(); }

    MockHttpServletRequest request(String user, String method, Object... fields) {
        var req = new MockHttpServletRequest(servlet, method, "/");
        if (user != null) req.addHeader("Authorization", "Bearer " + sessions.get(user));
        for (int i = 0; i < fields.length; i += 2)
            req.addParameter((String)fields[i], fields[i + 1].toString());
        return req;
    }

    JsonNode call(Endpoint handler, int status, MockHttpServletRequest req) throws Exception {
        var res = new MockHttpServletResponse();
        handler.serve(req, res);
        assertEquals(status, res.getStatus(), () -> req.getParameter("action") + " " +
                new String(res.getContentAsByteArray(), java.nio.charset.StandardCharsets.UTF_8));
        assertTrue(res.getHeader("Cache-Control").contains("no-store"));
        var body = HttpSupport.json.readTree(res.getContentAsByteArray());
        if (status >= 400 && status != 405) assertFalse(body.path("error").asText().isBlank());
        return body;
    }

    JsonNode post(Endpoint handler, String user, int status, String action, Object... fields) throws Exception {
        var req = request(user, "POST", fields);
        req.addParameter("action", action);
        return call(handler, status, req);
    }

    JsonNode get(Endpoint handler, String user, Object... fields) throws Exception {
        return call(handler, 200, request(user, "GET", fields));
    }
}

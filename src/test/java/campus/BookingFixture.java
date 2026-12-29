package campus;

import static campus.infra.HttpSupport.json;
import static campus.infra.Values.now;
import static org.junit.jupiter.api.Assertions.*;

import campus.access.Identity;
import campus.event.EventCommands;
import campus.event.HotEvents;
import campus.infra.CampusRelay;
import campus.infra.Jdbc;
import campus.web.EventController;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.fasterxml.jackson.databind.JsonNode;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.redisson.api.RedissonClient;
import org.springframework.aop.framework.ProxyFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.mock.web.MockServletContext;
import org.springframework.transaction.annotation.AnnotationTransactionAttributeSource;
import org.springframework.transaction.interceptor.TransactionInterceptor;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.context.support.GenericWebApplicationContext;

/** Real schema and per-request connections, without starting the queue or external caches. */
abstract class BookingFixture {
    private static final Pattern TABLE = Pattern.compile(
            "(?is)CREATE TABLE (?:IF NOT EXISTS )?(events|tickets|outbox|calendar_lock|notices|"
            + "audit_log|campus_venues|club_gates|identities|login_sessions|role_grants|auth_audit|"
            + "auth_throttle|account_picture|entry_history|graph_forget|event_art|event_preparation|"
            + "event_help|event_improvement|room_questions|room_minutes|event_shift|attendance_\\w+|"
            + "campus_time_action|campus_consumed|project_team|project_member|event_resource|event_room|"
            + "round_\\w+|venue_changes|change_receipts|move_answers|move_previews|student_chat_\\w+|"
            + "canvas_object|canvas_history)\\s*\\(.*");
    private final MockServletContext servlet = new MockServletContext();
    private final GenericWebApplicationContext app = new GenericWebApplicationContext(servlet);
    private final DynamicRoutingDataSource pools = new DynamicRoutingDataSource(List.of());
    private final SimpleMeterRegistry meters = new SimpleMeterRegistry();
    private final Map<String,String> sessions = new HashMap<>();
    final long time = now();
    Connection connection;
    JdbcTemplate sql;
    CampusRelay relay;
    EventController controller;

    @BeforeEach
    void startBookingDatabase() throws Exception {
        var ds = new DriverManagerDataSource("jdbc:h2:mem:" + UUID.randomUUID()
                + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        connection = ds.getConnection();
        sql = new JdbcTemplate(ds);
        for (String statement : Files.readString(Path.of("init.sql")).split(";")) {
            var ddl = TABLE.matcher(statement);
            if (ddl.find()) sql.execute(ddl.group().replace(",INDEX(sent,id)", ""));
        }
        pools.addDataSource("primary", ds);
        pools.addDataSource("slave", ds);
        var jdbc = new Jdbc(pools);
        app.getBeanFactory().registerSingleton("jdbc", jdbc);
        app.refresh();
        servlet.setAttribute(WebApplicationContext.ROOT_WEB_APPLICATION_CONTEXT_ATTRIBUTE, app);
        var redis = app.getBeanProvider(RedissonClient.class);
        relay = new CampusRelay(jdbc, new HotEvents(redis, meters), null, redis);
        // Use the same annotation-driven transaction boundary as EventCommands in the web app.
        var transactions = new TransactionInterceptor();
        transactions.setTransactionManager(new DataSourceTransactionManager(ds));
        transactions.setTransactionAttributeSource(new AnnotationTransactionAttributeSource());
        var proxy = new ProxyFactory(new EventCommands(ds));
        proxy.addAdvice(transactions);
        controller = new EventController(new EventQueries(relay, ds), (EventCommands) proxy.getProxy(), relay);

        sql.update("INSERT INTO calendar_lock VALUES(1)");
        sql.update("INSERT INTO campus_venues VALUES('hall','报告厅',40,'投影','open','东门',1)");
        sql.update("INSERT INTO club_gates VALUES('host','gate')");
        sql.update("INSERT INTO events(title,place,capacity,phase,owner,starts,ends,deadline,offer_seconds)"
                + " VALUES('公开讲座','报告厅',1,'live','host',?,?,?,600)",time+7200,time+10800,time+3600);
        addAccount("host", "club");
        addAccount("admin", "admin");
        addAccount("gate", "gate");
        addAccount("a", "student");
        addAccount("b", "student");
        addAccount("c", "student");
    }

    void addAccount(String uid, String role) throws Exception {
        var token = Identity.secret();
        sessions.put(uid, token);
        sql.update("INSERT INTO identities(uid,pw,recovery,base_role,display_name,status)"
                + " VALUES(?,?,?,?,?,'active')",uid,"unused",Identity.sha(Identity.secret()),role,uid);
        sql.update("INSERT INTO login_sessions VALUES(?,?,?)",Identity.sha(token),uid,time+3600);
    }

    @AfterEach
    void stopBookingDatabase() throws Exception {
        Identity.active.remove();
        if (relay != null) relay.destroy();
        meters.close();
        app.close();
        pools.destroy();
        if (connection != null) connection.close();
    }

    MockHttpServletRequest request(String uid, String method, String path, Object... params) throws Exception {
        var req = new MockHttpServletRequest(servlet, method, path);
        req.setAttribute("trace", UUID.randomUUID().toString());
        if (!uid.isEmpty()) req.addHeader("Authorization","Bearer " + sessions.get(uid));
        for (int i=0; i<params.length; i+=2) req.addParameter(params[i].toString(),params[i+1].toString());
        Identity.active.set(Identity.identify(connection, req));
        return req;
    }

    JsonNode authRead(String uid, String action, Object... params) throws Exception {
        var req = request(uid,"GET","/api/auth/" + action,params);
        var res = new MockHttpServletResponse();
        controller.bind(Identity.active.get(),req,res);
        controller.auth(action,req,res);
        assertEquals(200,res.getStatus());
        return json.readTree(res.getContentAsByteArray());
    }

    JsonNode post(String uid, String path, Object... params) throws Exception {
        var req = request(uid, "POST", "/api/" + path, params);
        var res = new MockHttpServletResponse();
        controller.bind(Identity.active.get(), req, res);
        if (path.startsWith("attendance/")) controller.attendance(path.substring(11),req,res);
        else if (path.startsWith("auth/")) controller.auth(path.substring(5),req,res);
        else controller.write(path,req,res);
        assertEquals(200, res.getStatus());
        assertEquals("nosniff",res.getHeader("X-Content-Type-Options"));
        return json.readTree(res.getContentAsByteArray());
    }

    long count(String query, Object... params) {
        return sql.queryForObject("SELECT COUNT(*) FROM " + query, Long.class, params);
    }

    String value(String query, Object... params) {
        return sql.queryForObject("SELECT " + query, String.class, params);
    }

    void ticket(String uid, String state) {
        sql.update("INSERT INTO tickets(event_id,student,state,token) VALUES(1,?,?,?)",
                uid,state,UUID.randomUUID().toString());
    }
}

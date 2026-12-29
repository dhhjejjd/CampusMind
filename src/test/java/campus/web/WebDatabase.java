package campus.web;

import campus.access.Identity;
import campus.infra.Values;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

import static org.junit.jupiter.api.Assertions.assertTrue;

/** Isolated per-test database. Load only production table definitions and seed synthetic records. */
abstract class WebDatabase {
    static final String LIBRARY = "图书馆总馆";
    static final String HALL = "示范教学楼";
    static final Identity.User HOST = user("club", "club");
    static final Identity.User ADMIN = user("admin", "admin");
    static final Identity.User ALICE = user("visitorA", "student");
    static final Identity.User BOB = user("visitorB", "student");
    static final Identity.User BOOKED = user("visitorC", "student");
    static final Identity.User WAITING = user("visitorD", "student");

    final long now = Values.now();
    final DriverManagerDataSource source = new DriverManagerDataSource(
        "jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE", "sa", "");
    final JdbcTemplate db = new JdbcTemplate(source);
    private Connection keeper;
    private String[] schema;

    static Identity.User user(String uid, String role) {
        return new Identity.User(uid, role, uid, "", "");
    }

    @BeforeEach
    void initDatabase() throws Exception {
        keeper = source.getConnection();
        schema = Files.readString(Path.of("init.sql")).split(";");
        tables("events tickets outbox notices calendar_lock campus_venues event_resource event_shift event_room");
        db.update("INSERT INTO calendar_lock VALUES(1)");
        db.update("INSERT INTO campus_venues VALUES('hall',?,20,'投影','open','入口',1)", HALL);
        db.update("INSERT INTO campus_venues VALUES('lib',?,20,'投影','open','入口',1)", LIBRARY);
        db.update("""
            INSERT INTO events(id,title,place,capacity,phase,starts,ends,deadline)
            VALUES (1,'示范讲座',?,12,'live',?,?,?), (2,'筹备活动',?,12,'draft',?,?,?)
            """, LIBRARY, now - 600, now + 3600, now - 900, LIBRARY, now + 7200, now + 9300, now);
        for (var student : List.of(ALICE, BOB, BOOKED, WAITING)) {
            String state = student == WAITING ? "waiting" : student == BOOKED ? "booked" : "in";
            db.update("INSERT INTO tickets(event_id,student,state,token) VALUES(1,?,?,?)",
                student.uid(), state, UUID.randomUUID().toString());
        }
    }

    void tables(String names) {
        var needed = new HashSet<>(Arrays.asList(names.split("\\s+")));
        var table = Pattern.compile("CREATE TABLE (?:IF NOT EXISTS )?(\\w+)\\s*\\(");
        for (String sql : schema) {
            var definition = table.matcher(sql);
            if (definition.find() && needed.remove(definition.group(1))) {
                db.execute(sql.substring(definition.start()).replace(",INDEX(sent,id)", ""));
            }
        }
        assertTrue(needed.isEmpty(), () -> "Missing production schema for " + needed);
    }

    int count(String sql, Object... params) {
        return db.queryForObject(sql, Integer.class, params);
    }

    @AfterEach
    void closeDatabase() throws Exception {
        Identity.active.remove();
        if (keeper != null) keeper.close();
    }
}

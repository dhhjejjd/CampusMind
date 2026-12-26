package campus;

import campus.catalog.PublicCatalog;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import java.sql.*;
import java.util.*;
import org.apache.ibatis.annotations.Select;
import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;

/** Run the production SQL fragments and mapper queries on an isolated, in-memory catalog. */
class PublicCatalogTest {
    private static final String QA = "QA-0847256ff568454490a0a9aee56858f4";
    private Connection db;

    @BeforeEach void create() throws Exception {
        db = DriverManager.getConnection("jdbc:h2:mem:;MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        try (Statement s = db.createStatement()) {
            s.execute("CREATE TABLE events(id INT PRIMARY KEY,title VARCHAR(160),place VARCHAR(64) DEFAULT '报告厅',"
                    + "capacity INT DEFAULT 20,phase VARCHAR(16),starts BIGINT DEFAULT 200,ends BIGINT DEFAULT 300,deadline BIGINT DEFAULT 180)");
            s.execute("CREATE TABLE tickets(id INT PRIMARY KEY,event_id INT,student VARCHAR(32),state VARCHAR(16))");
            s.execute("CREATE TABLE entry_history(ticket_id INT,event_id INT,venue_name VARCHAR(64))");
            s.execute("CREATE TABLE attendance_rule(event_id INT,register_at BIGINT)");
        }
    }

    @AfterEach void close() throws Exception { db.close(); }

    private void event(int id, String title, String phase) throws Exception {
        try (var insert = db.prepareStatement("INSERT INTO events(id,title,phase) VALUES(?,?,?)")) {
            insert.setInt(1, id);
            insert.setString(2, title);
            insert.setString(3, phase);
            insert.executeUpdate();
        }
    }

    private List<Integer> ids(String sql, Object... args) throws Exception {
        var result = new ArrayList<Integer>();
        try (var p = db.prepareStatement(sql)) {
            for (int i = 0; i < args.length; i++) p.setObject(i + 1, args[i]);
            try (var rows = p.executeQuery()) {
                while (rows.next()) result.add(rows.getInt(1));
            }
        }
        return result;
    }

    @Test void exactReservedShapesOnly() throws Exception {
        int id = 0;
        for (String name : List.of(QA, QA + "-新生活动", QA.toUpperCase(Locale.ROOT),
                "摄影训练营 · 学期验证 9e3a1", "摄影工作坊 · 学生共创 00abc",
                "个人计划验证 · 编程工作坊：传感器入门", "个人计划验证 · 替代场次：数据阅读分享",
                "个人计划验证 · 摄影岗位：作品整理")) event(++id, name, "live");
        var keep = new ArrayList<Integer>();
        for (String name : List.of("QA-公开课", QA.substring(0, QA.length()-1), QA + "0", "技术交流 " + QA + "-问答",
                "摄影训练营", "摄影训练营 · 学期验证", "摄影训练营 · 学期验证 2026", "摄影训练营 · 学期验证 9e3a10",
                "摄影训练营 · 学期验证 9e3a1 展览", "摄影训练营 · 学期验证 9e3az", "绘画训练营 · 学期验证 9e3a1",
                "摄影工作坊 · 学生共创", "个人计划验证 · 正式说明会")) {
            event(++id, name, "live");
            keep.add(id);
        }
        assertEquals(keep, ids("SELECT id FROM events e WHERE " + PublicCatalog.PUBLISHED + " ORDER BY id"));
        assertEquals(List.of(id), ids("SELECT COUNT(*) FROM events"));
    }

    @Test void historyBoardAndSearchAgreeWithoutCollapsingRealDuplicates() throws Exception {
        event(1, "摄影训练营 · 学期验证", "live");
        event(2, "摄影训练营 · 学期验证 9e3a1", "live");
        event(3, "摄影训练营 · 学期验证", "live");
        event(4, QA, "live");
        event(5, QA + "-摄影训练营", "live");
        event(6, "摄影训练营", "ended");
        event(7, "摄影训练营", "pending");
        var expected = List.of(1, 3);
        String history = CatalogMapper.class.getMethod("published").getAnnotation(Select.class).value()[0];
        assertEquals(expected, ids(history));
        String metrics = BoardMetricsMapper.class.getMethod("series", long.class, long.class, String.class, String.class)
            .getAnnotation(Select.class).value()[0].replaceAll("#\\{[a-z]+}", "?");
        assertEquals(expected, ids(metrics, 100, 400, "", "", "arrived"));
        assertEquals(expected, ids("SELECT e.id FROM events e WHERE " + PublicCatalog.PUBLISHED
            + " AND (LOCATE(?,e.title)>0 OR LOCATE(?,e.place)>0) ORDER BY e.id", "摄影", "摄影"));
        assertEquals(List.of(1,0,1,0,0,1,1), ids("SELECT CASE WHEN " + PublicCatalog.VISIBLE
            + " THEN 1 ELSE 0 END public_catalog FROM events e ORDER BY e.id"));
    }

    @Test void attendanceCountsKeepEndedRealEventsAndExcludeSyntheticHistory() throws Exception {
        event(1, "摄影训练营", "ended");
        event(2, "摄影训练营 · 学期验证 9e3a1", "ended");
        event(3, QA, "live");
        event(4, "摄影训练营", "live");
        try (var s = db.createStatement()) {
            s.execute("INSERT INTO tickets SELECT id,id,'student','in' FROM events");
            s.execute("INSERT INTO entry_history SELECT id,id,'报告厅' FROM events");
            s.execute("INSERT INTO entry_history VALUES(3,4,'报告厅'),(9,1,'报告厅')");
        }
        assertEquals(List.of(1,4), ids("SELECT h.event_id" + PublicCatalog.VALID_ENTRIES + " ORDER BY h.event_id"));
    }

    @Test void graphCandidatesAreRecheckedAgainstCurrentPublicCatalog() throws Exception {
        event(1, "摄影训练营", "live");
        event(2, QA, "live");
        event(3, "摄影训练营 · 学期验证 9e3a1", "live");
        event(4, "摄影训练营", "ended");
        event(5, "摄影训练营", "live");
        event(6, "摄影训练营", "live");
        try (var s = db.createStatement()) {
            s.execute("INSERT INTO tickets VALUES(1,5,'student','booked')");
            s.execute("INSERT INTO attendance_rule VALUES(6,120)");
        }
        assertEquals(List.of(1), ids(PublicCatalog.RECOMMENDABLE, 1, 100, 100, "student"));
        for (int id = 2; id <= 6; id++)
            assertEquals(List.of(), ids(PublicCatalog.RECOMMENDABLE, id, 100, 100, "student"));
        assertEquals(List.of(6), ids(PublicCatalog.RECOMMENDABLE, 6, 120, 120, "student"));
        assertEquals(List.of(), ids(PublicCatalog.RECOMMENDABLE, 1, 180, 180, "student"));
    }
}

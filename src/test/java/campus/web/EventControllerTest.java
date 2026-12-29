package campus.web;

import campus.EventQueries;
import campus.access.Identity;
import campus.community.PersonalCard;
import campus.event.EventCommands;
import campus.event.HotEvents;
import campus.infra.CampusRelay;
import campus.venue.RehearsalSnapshot;
import campus.venue.VenueImpact;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Map;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.redisson.api.RedissonClient;
import org.springframework.aop.framework.ProxyFactory;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.annotation.AnnotationTransactionAttributeSource;
import org.springframework.transaction.interceptor.TransactionInterceptor;

import static org.junit.jupiter.api.Assertions.*;

class EventControllerTest extends WebSession {
    private EventController api;
    private CampusRelay relay;

    @BeforeEach
    void createController() {
        var clients = application.getBeanProvider(RedissonClient.class);
        relay = new CampusRelay(jdbc, new HotEvents(clients, new SimpleMeterRegistry()), null, clients);
        var tx = new TransactionInterceptor();
        tx.setTransactionManager(new DataSourceTransactionManager(source));
        tx.setTransactionAttributeSource(new AnnotationTransactionAttributeSource());
        var commands = new ProxyFactory(new EventCommands(source));
        commands.addAdvice(tx);
        api = new EventController(new EventQueries(relay, source), (EventCommands) commands.getProxy(), relay);
    }

    @AfterEach
    void closeRelay() {
        if (relay != null) relay.destroy();
    }

    private void bind(Identity.User user, String method, String path, String... params) throws Exception {
        start(user, method, "/api/" + path, params);
        try (var connection = source.getConnection()) {
            api.bind(user == null ? null : Identity.identify(connection, request), request, response);
        }
    }

    @Test
    void anonymousStateUsesPublicBoardAndCountsOnlyValidEntries() throws Exception {
        db.update("""
            INSERT INTO entry_history(ticket_id,event_id,venue_name,venue_id,at_time)
            SELECT id,event_id,?,'lib',? FROM tickets
            """, LIBRARY, now - 10);
        bind(null, "GET", "state");
        assertSame(Identity.PUBLIC, Identity.active.get());
        assertEquals(true, request.getAttribute("eventApi"));
        assertEquals("UTF-8", request.getCharacterEncoding());
        assertEquals("nosniff", response.getHeader("X-Content-Type-Options"));
        api.state(request, response);
        var board = body();
        assertEquals(1, board.get("events").size());
        assertEquals("示范讲座", board.at("/events/0/title").textValue());
        assertEquals(3, board.at("/events/0/booked").intValue());
        assertEquals(2, board.at("/events/0/arrived").intValue());
        assertEquals(1, board.at("/events/0/waiting").intValue());
        assertEquals(2, board.at("/entries/0/n").intValue());
        assertFalse(board.has("mine"));
        assertFalse(board.toString().contains(ALICE.uid()));
        bind(null, "GET", "board", "id", "abc");
        assertThrows(IllegalArgumentException.class, () -> api.board(request, response));
        bind(null, "GET", "accounts");
        api.accounts(response);
        assertTrue(body().isArray() && body().isEmpty());
    }

    @Test
    void privateStateAndMeDoNotExposeOtherPrincipalsOrSessionData() throws Exception {
        db.update("INSERT INTO notices(event_id,student,body) VALUES(1,?,'甲通知'),(1,?,'乙通知')",
            ALICE.uid(), BOB.uid());
        bind(ALICE, "GET", "state");
        api.state(request, response);
        var state = body();
        assertEquals(1, state.get("mine").size());
        assertEquals("in", state.at("/mine/0/state").textValue());
        assertFalse(state.at("/mine/0/canCancel").booleanValue());
        assertEquals(1, state.get("notices").size());
        assertEquals("甲通知", state.at("/notices/0/body").textValue());
        assertFalse(state.toString().contains(BOB.uid()));
        bind(BOB, "GET", "auth/me");
        api.auth("me", request, response);
        assertEquals(BOB.uid(), body().get("user").textValue());
        assertEquals("student", body().get("role").textValue());
        assertFalse(body().get("profile").has("pw"));
        assertFalse(body().has("session"));
        bind(BOB, "GET", "auth/users");
        assertThrows(SecurityException.class, () -> api.auth("users", request, response));
        assertThrows(SecurityException.class, () -> api.syncGraph(response));
    }

    @Test
    void cachedDetailFallsBackToDatabaseAndPersonalizationConsentIsRequired() throws Exception {
        bind(null, "GET", "detail");
        api.detail(request, response);
        assertEquals("BYPASS", response.getHeader("X-Cache"));
        assertEquals("示范讲座", body().at("/0/title").textValue());
        bind(null, "GET", "detail", "id", "2");
        assertThrows(IllegalArgumentException.class, () -> api.detail(request, response));
        assertThrows(IllegalArgumentException.class, () -> api.detail(request, response));
        bind(ALICE, "GET", "recommend");
        db.update("UPDATE identities SET personalized=0 WHERE uid=?", ALICE.uid());
        api.recommend(request, response);
        assertTrue(body().isArray() && body().isEmpty());
        bind(BOB, "GET", "recommend");
        assertThrows(IllegalStateException.class, () -> api.recommend(request, response));
        bind(ADMIN, "GET", "recommend");
        assertThrows(SecurityException.class, () -> api.recommend(request, response));
    }

    @Test
    void venueViewsEnforceAuthorityAndRequireCurrentInputs() throws Exception {
        bind(ALICE, "GET", "venueDirectory");
        assertThrows(SecurityException.class, () -> api.venueDirectory(request, response));
        assertThrows(SecurityException.class, () -> api.venueCompare(request, response));
        bind(ADMIN, "GET", "venueDirectory");
        api.venueDirectory(request, response);
        assertEquals(2, body().size());
        bind(HOST, "GET", "venueCompare", "needs", "投影");
        api.venueCompare(request, response);
        assertEquals(2, body().size());
        for (var venue : body()) {
            if (venue.get("name").asText().equals(LIBRARY)) {
                assertEquals("当前场馆", venue.at("/reasons/0").asText());
            } else {
                assertTrue(venue.get("reasons").isEmpty());
            }
        }
        bind(HOST, "GET", "venueRoster");
        assertThrows(IllegalArgumentException.class, () -> api.venueRoster(request, response));
        bind(HOST, "GET", "venueImpact");
        assertThrows(IllegalArgumentException.class, () -> api.venueImpact(request, response));
        assertEquals("private, no-store", response.getHeader("Cache-Control"));
        request.addParameter("id", "1");
        assertThrows(IllegalArgumentException.class, () -> api.venueImpact(request, response));
        bind(ADMIN, "POST", "attendance/checkin");
        request.setQueryString("id=1");
        assertThrows(IllegalArgumentException.class, () -> api.attendance("checkin", request, response));
    }

    @Test
    void rehearsalRejectsParameterPollutionAndStaleRoster() throws Exception {
        tables("round_plan round_member");
        String[] params = {"id", "1", "revision", "1", "desks", "3", "extra", "0"};
        bind(HOST, "GET", "rehearsal", params);
        api.rehearsal(request, response);
        assertEquals("primary", response.getHeader("X-Read-Source"));
        assertEquals(3, body().get("booked").intValue());
        assertEquals(2, body().get("arrived").intValue());
        assertFalse(body().toString().contains(ALICE.uid()));
        String snapshot = body().get("snapshot").asText();
        db.update("UPDATE tickets SET state='in' WHERE student=?", BOOKED.uid());
        bind(HOST, "GET", "rehearsal", params);
        request.addParameter("snapshot", snapshot);
        assertThrows(RehearsalSnapshot.Changed.class, () -> api.rehearsal(request, response));
        request.addParameter("desks", "4");
        assertThrows(IllegalArgumentException.class, () -> api.rehearsal(request, response));
        request.setParameter("desks", "10001");
        assertThrows(IllegalArgumentException.class, () -> api.rehearsal(request, response));
        bind(BOB, "GET", "rehearsal", params);
        assertThrows(SecurityException.class, () -> api.rehearsal(request, response));
    }

    @Test
    void noticeWriteIsOwnerScopedAndAuditedOnlyAfterCommit() throws Exception {
        db.update("INSERT INTO notices(id,event_id,student,body) VALUES(55,1,?,'通知')", ALICE.uid());
        bind(BOB, "POST", "read", "notice", "55");
        api.write("read", request, response);
        assertEquals(0, count("SELECT is_read FROM notices WHERE id=55"));
        bind(ALICE, "POST", "read", "notice", "55");
        api.write("read", request, response);
        assertTrue(body().get("ok").booleanValue());
        assertEquals(true, request.getAttribute("audited"));
        assertEquals(1, count("SELECT is_read FROM notices WHERE id=55"));
        assertEquals(1, count("SELECT seen FROM notices WHERE id=55"));
        assertEquals(1, count("SELECT COUNT(*) FROM auth_audit WHERE actor=? AND action='/read'", ALICE.uid()));
        assertEquals(2, count("SELECT COUNT(*) FROM outbox WHERE action='/read'"));
        bind(null, "POST", "read", "notice", "55");
        assertThrows(SecurityException.class, () -> api.write("read", request, response));
        assertNull(request.getAttribute("audited"));
        assertEquals(2, count("SELECT COUNT(*) FROM outbox"));
    }

    @Test
    void approvalChecksRevisionAndRoleBeforePublishing() throws Exception {
        bind(HOST, "POST", "submit", "id", "2", "revision", "1");
        api.write("submit", request, response);
        assertEquals("pending", db.queryForObject("SELECT phase FROM events WHERE id=2", String.class));
        bind(ALICE, "POST", "approve", "id", "2", "revision", "2");
        assertThrows(SecurityException.class, () -> api.write("approve", request, response));
        bind(ADMIN, "POST", "approve", "id", "2", "revision", "1");
        assertThrows(IllegalArgumentException.class, () -> api.write("approve", request, response));
        assertEquals(1, count("SELECT COUNT(*) FROM outbox"));
        bind(ADMIN, "POST", "approve", "id", "2", "revision", "2");
        api.write("approve", request, response);
        assertEquals("live", db.queryForObject("SELECT phase FROM events WHERE id=2", String.class));
        assertEquals(3, count("SELECT revision FROM events WHERE id=2"));
        assertEquals(2, count("SELECT COUNT(*) FROM audit_log WHERE event_id=2"));
        assertEquals(2, count("SELECT COUNT(*) FROM outbox WHERE event_id=2"));
    }

    @Test
    void reviewWorkbookIsAggregatedAndNamedRosterRequiresOwnership() throws Exception {
        bind(HOST, "GET", "export", "purpose", "review");
        api.export(request, response);
        assertEquals("review", request.getAttribute("exportPurpose"));
        assertEquals("attachment; filename=review.xlsx", response.getHeader("Content-Disposition"));
        try (var book = new XSSFWorkbook(new ByteArrayInputStream(response.getContentAsByteArray()))) {
            var sheet = book.getSheetAt(0);
            assertEquals("复盘汇总", sheet.getSheetName());
            assertEquals(3, sheet.getLastRowNum());
            var expected = Map.of("booked", 1, "in", 2, "waiting", 1);
            for (int row = 1; row <= 3; row++) {
                var cells = sheet.getRow(row);
                assertEquals(expected.get(cells.getCell(0).getStringCellValue()).doubleValue(),
                    cells.getCell(1).getNumericCellValue());
            }
        }
        bind(ADMIN, "GET", "export");
        api.export(request, response);
        try (var book = new XSSFWorkbook(new ByteArrayInputStream(response.getContentAsByteArray()))) {
            var sheet = book.getSheetAt(0);
            assertEquals(4, sheet.getLastRowNum());
            assertEquals(ALICE.uid(), sheet.getRow(1).getCell(0).getStringCellValue());
        }
        bind(BOB, "GET", "export");
        assertThrows(SecurityException.class, () -> api.export(request, response));
        bind(HOST, "GET", "export", "purpose", "school-review");
        assertThrows(SecurityException.class, () -> api.export(request, response));
        bind(ADMIN, "GET", "export", "purpose", "other");
        assertThrows(IllegalArgumentException.class, () -> api.export(request, response));
    }

    @Test
    void errorsRespectCommittedResponsesAndDoNotLeakInternalMessages() throws Exception {
        for (Exception conflict : new Exception[]{
            new PersonalCard.Stale(), new VenueImpact.Changed(), RehearsalSnapshot.conflict("快照已更新")}) {
            bind(BOB, "GET", "rehearsal");
            api.error(conflict, request, response);
            assertEquals(409, response.getStatus());
            assertFalse(body().get("error").asText().isBlank());
        }
        bind(null, "GET", "state");
        api.error(new SecurityException(), request, response);
        assertEquals(401, response.getStatus());
        bind(ALICE, "GET", "state");
        api.error(new SecurityException(), request, response);
        assertEquals(403, response.getStatus());
        bind(BOB, "GET", "state");
        api.error(new IllegalArgumentException("无效参数"), request, response);
        assertEquals(400, response.getStatus());
        assertEquals("无效参数", body().get("error").asText());
        bind(BOB, "GET", "state");
        api.error(new IOException("internal-detail"), request, response);
        assertEquals(503, response.getStatus());
        assertEquals("sample-web-request", body().get("trace").asText());
        assertFalse(body().toString().contains("internal-detail"));
        response.flushBuffer();
        assertThrows(IOException.class, () -> api.error(new SecurityException(), request, response));
        assertEquals(503, response.getStatus());
    }
}

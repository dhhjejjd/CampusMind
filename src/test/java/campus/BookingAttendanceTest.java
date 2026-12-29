package campus;

import static org.junit.jupiter.api.Assertions.*;

import campus.booking.Attendance;
import com.fasterxml.jackson.databind.JsonNode;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletResponse;

class BookingAttendanceTest extends BookingFixture {
    private void configure(String mode) throws Exception {
        assertEquals("saved",post("host","attendance/configure","mode",mode,"entrance","东门",
                "show",time-600,"start",time-60,"stop",time+600,"revision",0).path("status").asText());
    }

    private String issue(String uid) throws Exception {
        var result = post(uid,"attendance/issue","entrance","东门");
        assertEquals("active",result.path("status").asText());
        long issued = result.path("validFrom").asLong();
        assertEquals(Attendance.nextRotation(issued,time+600),result.path("validUntil").asLong());
        String code = result.path("code").asText();
        assertEquals(Attendance.digest(code),value("digest FROM attendance_challenge"));
        // Keep the issued row alive across a wall-clock rotation while exercising other checks.
        sql.update("UPDATE attendance_challenge SET valid_until=?",time+300);
        return code;
    }

    private JsonNode verify(String uid, String mode, String code) throws Exception {
        return post(uid,"attendance/verify","entrance","东门","mode",mode,"code",code);
    }

    @Test
    void personalCodeBindsTicketAndReceiptAndRepeatedScansDoNotDuplicateWrites() throws Exception {
        ticket("a","booked");
        assertEquals("waiting",post("a","attendance/issue","entrance","主入口").path("status").asText());
        configure("personal");
        assertThrows(IllegalArgumentException.class, () -> post("b","attendance/issue","entrance","东门"));
        assertThrows(SecurityException.class, () -> post("gate","attendance/issue","entrance","东门"));
        String code = issue("a");
        assertThrows(SecurityException.class, () -> verify("a","personal",code));
        assertThrows(IllegalArgumentException.class, () -> verify("gate","public",code));
        assertEquals("accepted",verify("gate","personal",code).path("status").asText());
        assertEquals("already",verify("gate","personal",code).path("status").asText());
        assertEquals("in",value("state FROM tickets"));
        assertEquals(1,count("entry_history WHERE venue_id='hall'"));
        assertEquals(1,count("attendance_receipt WHERE student='a' AND operator_id='gate'"));
        assertEquals(1,count("outbox WHERE action='/checkin'"));
        assertEquals(1,count("audit_log WHERE action='/checkin'"));
        assertEquals(1,post("a","attendance/status").path("receipt").size());
        assertEquals(0,post("b","attendance/status").path("receipt").size());
        var gate = post("gate","attendance/status");
        assertEquals(1,gate.at("/entries/0/total").asInt());
        assertFalse(gate.has("receipt"));
    }

    @Test
    void revokedDisplayOperatorAndExpiredOrStalePublicCodeCannotAdmitStudent() throws Exception {
        configure("public");
        ticket("a","booked");
        String code = issue("gate");
        sql.update("UPDATE identities SET status='disabled' WHERE uid='gate'");
        assertThrows(IllegalArgumentException.class, () -> verify("a","public",code));
        sql.update("UPDATE identities SET status='active' WHERE uid='gate'");
        sql.update("UPDATE events SET revision=2");
        assertThrows(IllegalArgumentException.class, () -> verify("a","public",code));
        sql.update("UPDATE events SET revision=1");
        sql.update("UPDATE attendance_challenge SET valid_until=?",time);
        assertThrows(IllegalArgumentException.class, () -> verify("a","public",code));
        assertEquals(0,count("attendance_receipt"));
        assertEquals("booked",value("state FROM tickets"));
        String fresh = issue("gate");
        assertNotEquals(code,fresh);
        assertEquals("accepted",verify("a","public",fresh).path("status").asText());
        assertEquals(1,count("attendance_receipt WHERE student='a' AND method_name='public'"));
    }

    @Test
    void correctionRequiresAdminAndExactVersionAndPreservesAuditTrail() throws Exception {
        configure("personal");
        ticket("a","booked");
        issue("a");
        assertThrows(IllegalArgumentException.class, () -> post("gate","attendance/manual",
                "entrance","东门","student","a","reason","人工核实","occurred",time-600));
        var result = post("gate","attendance/manual","entrance","东门","student","a","reason","人工核实");
        var row = post("gate","attendance/lookup","student","a").at("/records/0");
        assertEquals("manual",row.path("method_name").asText());
        assertEquals(result.path("receiptId"),row.path("ticket_id"));
        Object[] fields = {"student","a","processed",row.path("processed").asLong(),
                "ticket",row.path("ticket_id").asLong(),"reason","核验有误","version",0};
        assertThrows(SecurityException.class, () -> post("gate","attendance/correct",fields));
        fields[9] = 1;
        assertThrows(IllegalArgumentException.class, () -> post("admin","attendance/correct",fields));
        assertEquals(1,count("attendance_receipt"));
        fields[9] = 0;
        assertEquals("corrected",post("admin","attendance/correct",fields).path("status").asText());
        assertThrows(IllegalArgumentException.class, () -> post("admin","attendance/correct",fields));
        assertEquals(1,count("tickets WHERE state='booked' AND checked_at=0"));
        assertEquals(0,count("attendance_receipt"));
        assertEquals(0,count("entry_history"));
        assertEquals(0,count("attendance_challenge"));
        assertEquals(1,count("attendance_correction"));
        assertEquals(1,count("outbox WHERE action='attendance.correct'"));
    }

    @Test
    void staleConfigurationAndQueryStringSubmissionLeaveRulesIntact() throws Exception {
        configure("closed");
        assertThrows(IllegalArgumentException.class, () -> configure("personal"));
        assertThrows(IllegalArgumentException.class, () -> post("a","attendance/issue","entrance","东门"));
        assertThrows(SecurityException.class, () -> post("a","attendance/configure"));
        var req = request("gate","POST","/api/attendance/verify");
        req.setQueryString("code=invalid");
        var res = new MockHttpServletResponse();
        var error = assertThrows(IllegalArgumentException.class, () -> controller.attendance("verify",req,res));
        controller.error(error,req,res);
        assertEquals(400,res.getStatus());
        assertTrue(res.getContentAsString().contains("表单正文"));
        assertEquals(1,count("attendance_rule WHERE version_no=1 AND mode_name='closed'"));
        assertEquals(1,count("auth_audit WHERE action='attendance.configure'"));
    }
}

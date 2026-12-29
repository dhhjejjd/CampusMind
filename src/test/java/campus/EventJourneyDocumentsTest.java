package campus;

import static campus.infra.HttpSupport.json;
import static org.junit.jupiter.api.Assertions.*;

import campus.access.Identity;
import campus.event.EventDesk;
import campus.event.EventDocuments;
import campus.event.EventHelp;
import campus.event.EventPreparation;
import campus.event.EventReview;
import com.fasterxml.jackson.databind.JsonNode;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import javax.imageio.ImageIO;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletResponse;

class EventJourneyDocumentsTest extends BookingFixture {
    private static final String PLAN = """
            {"goal":"理解报名规则","agenda":"讨论演练","materials":"讲义","people":3,"tasks":[
             {"name":"核实容量","owner":"负责人","due":"2030-01-01","priority":"常规","done":false}]}
            """;

    private JsonNode plan(String uid, String body, String key, int revision, int status) throws Exception {
        var req = request(uid,body == null ? "GET" : "POST","/compat/preparation","id",1,"revision",revision);
        if (body != null) {
            req.setContent(body.getBytes(StandardCharsets.UTF_8));
            req.addHeader("Idempotency-Key",key);
        }
        var res = new MockHttpServletResponse();
        EventPreparation.serve(req,res);
        assertEquals(status,res.getStatus());
        assertEquals("private,no-store",res.getHeader("Cache-Control"));
        return json.readTree(res.getContentAsByteArray());
    }

    private ByteArrayInputStream download(String uid, String format) throws Exception {
        var req = request(uid,"GET","/api/v2/events/1/exports/" + format);
        var res = new MockHttpServletResponse();
        new EventDocuments().download(1,format,Identity.active.get(),req,res);
        assertEquals("attachment; filename=event-1-" + format,res.getHeader("Content-Disposition"));
        return new ByteArrayInputStream(res.getContentAsByteArray());
    }

    @Test
    void preparationAccessVersionIdempotencyAndLatestWordDocument() throws Exception {
        String key = UUID.randomUUID().toString();
        plan("",null,key,0,401);
        plan("a",null,key,0,403);
        plan("admin",PLAN,key,0,403);
        plan("host",PLAN.replace("2030-01-01","2030-02-30"),key,0,400);
        plan("host","x".repeat(32001),key,0,413);
        assertEquals(0,count("event_preparation"));
        assertEquals(1,plan("host",PLAN,key,0,200).path("revision").asInt());
        assertTrue(plan("host",PLAN,key,0,200).path("replayed").asBoolean());
        String updated = PLAN.replace("理解报名规则","熟悉候补流程");
        plan("host",updated,key,0,409);
        key = UUID.randomUUID().toString();
        plan("host",updated,key,0,409);
        assertEquals(2,plan("host",updated,key,1,200).path("revision").asInt());
        var versions = plan("admin",null,key,0,200);
        assertFalse(versions.path("editable").asBoolean(true));
        assertEquals(2,versions.path("versions").size());
        assertEquals(2,count("auth_audit WHERE action='preparation-save'"));
        assertThrows(SecurityException.class, () -> download("a","plan.docx"));
        try (var doc = new XWPFDocument(download("host","plan.docx"))) {
            var text = doc.getParagraphs().stream().map(p -> p.getText()).toList();
            assertTrue(text.stream().anyMatch(line -> line.contains("熟悉候补流程")));
            assertTrue(text.stream().noneMatch(line -> line.contains("理解报名规则")));
            assertTrue(text.stream().anyMatch(line -> line.contains("核实容量")));
        }
        assertEquals(1,count("auth_audit WHERE action='event-export'"));
    }

    @Test
    void reviewExcelReopensWithCorrectCountsAndSchoolReviewIsAnonymized() throws Exception {
        ticket("a","in");
        ticket("b","waiting");
        try (var workbook = new XSSFWorkbook(download("admin","review.xlsx"))) {
            var attendance = workbook.getSheet("报名签到");
            assertEquals(2,attendance.getLastRowNum());
            assertEquals("b",attendance.getRow(2).getCell(0).getStringCellValue());
            var summary = workbook.getSheet("复盘统计");
            assertEquals(2,summary.getRow(1).getCell(1).getNumericCellValue());
            assertEquals(1,summary.getRow(3).getCell(1).getNumericCellValue());
        }
        try (var grouped = roster("admin","school-review")) {
            var sheet = grouped.getSheetAt(0);
            assertEquals("报名状态",sheet.getRow(0).getCell(0).getStringCellValue());
            assertEquals("in",sheet.getRow(1).getCell(0).getStringCellValue());
            assertEquals(1,sheet.getRow(1).getCell(1).getNumericCellValue());
        }
    }

    private XSSFWorkbook roster(String uid, String purpose) throws Exception {
        var req = request(uid,"GET","/api/export","purpose",purpose);
        var res = new MockHttpServletResponse();
        controller.export(req,res);
        assertEquals(purpose,req.getAttribute("exportPurpose"));
        return new XSSFWorkbook(new ByteArrayInputStream(res.getContentAsByteArray()));
    }

    private JsonNode help(String uid, String action, int revision, String key, int status) throws Exception {
        var req = request(uid, action.isEmpty() ? "GET" : "POST","/compat/help","event",1,
                "requester","a","action",action,"category","票据","revision",revision,
                "note",action.equals("internal") ? "内部核查" : "确认入场方式");
        req.addHeader("Idempotency-Key",key);
        var res = new MockHttpServletResponse();
        EventHelp.serve(req,res);
        assertEquals(status,res.getStatus());
        return json.readTree(res.getContentAsByteArray());
    }

    @Test
    void supportConversationFiltersInternalNotesAndRejectsCrossUserMutations() throws Exception {
        String key = UUID.randomUUID().toString();
        assertEquals("open",help("a","open",0,key,200).path("stage").asText());
        assertTrue(help("a","open",0,key,200).path("replayed").asBoolean());
        help("a","message",1,key,409);
        help("b","",1,key,403);
        help("a","resolve",1,key,403);
        help("admin","internal",1,UUID.randomUUID().toString(),200);
        var student = help("a","",0,key,200);
        assertFalse(student.toString().contains("内部核查"));
        assertEquals(1,student.path("items").size());
        assertEquals("内部核查",help("admin","",0,key,200).at("/items/1/note").asText());
        help("admin","resolve",1,UUID.randomUUID().toString(),409);
        help("admin","resolve",2,UUID.randomUUID().toString(),200);
        help("a","reopen",3,UUID.randomUUID().toString(),200);
        help("admin","resolve",4,UUID.randomUUID().toString(),200);
        help("admin","close",5,UUID.randomUUID().toString(),200);
        help("a","reopen",6,UUID.randomUUID().toString(),409);
        assertEquals("closed",help("a","",0,key,200).path("stage").asText());
        assertEquals(6,count("event_help"));
    }

    private MockHttpServletResponse desk(String uid, String op, byte[] input, int status, Object... params)
            throws Exception {
        boolean write = input != null;
        var req = request(uid,write ? "POST" : "GET","/compat/event-desk",params);
        req.addParameter("op",op);
        req.addParameter("id","1");
        if (write) req.setContent(input);
        var res = new MockHttpServletResponse();
        EventDesk.handle(req,res);
        assertEquals(status,res.getStatus());
        return res;
    }

    @Test
    void coverIsRecodedToJpegAndRemovalRequiresExactVersion() throws Exception {
        var bytes = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(32,16,BufferedImage.TYPE_INT_ARGB),"png",bytes);
        desk("a","upload",bytes.toByteArray(),403);
        desk("host","upload",new byte[]{1,2,3},400);
        desk("host","upload",new byte[900001],400);
        var saved = desk("host","upload",bytes.toByteArray(),200);
        String version = json.readTree(saved.getContentAsByteArray()).path("version").asText();
        assertFalse(version.isBlank());
        var image = desk("a","image",null,200);
        assertEquals("image/jpeg",image.getContentType());
        assertEquals(32,ImageIO.read(new ByteArrayInputStream(image.getContentAsByteArray())).getWidth());
        desk("host","remove",new byte[0],409,"version","stale");
        assertEquals(1,count("event_art WHERE version=?",version));
        desk("host","remove",new byte[0],200,"version",version);
        desk("a","image",null,404);
        assertEquals(0,count("event_art"));
    }

    @Test
    void reportFiltersAndReviewCountsPreserveSeparateBookedAndWaitingStatuses() throws Exception {
        ticket("a","in");
        ticket("b","waiting");
        ticket("c","booked");
        desk("a","report",null,403);
        desk("admin","report",null,400,"state","invalid");
        var response = desk("host","report",null,200,"student","b","state","waiting","page",50);
        var report = json.readTree(response.getContentAsByteArray());
        assertEquals(1,report.path("total").asInt());
        assertEquals(3,report.path("overall").size());
        assertEquals("b",report.at("/rows/0/student").asText());
        assertEquals(0,report.path("page").asInt(-1));

        review("a","POST",403);
        review("host","POST",200);
        review("host","POST",409);
        var summary = review("admin","GET",200);
        assertEquals(1,summary.path("checked").asInt());
        assertEquals(2,summary.path("confirmed").asInt());
        assertEquals(1,summary.path("waiting").asInt());
        assertEquals(1,summary.path("timeline").size());
        assertEquals("增加引导",summary.at("/history/0/proposal").asText());
    }

    private JsonNode review(String uid, String method, int status) throws Exception {
        var req = request(uid,method,"/compat/event-review","event",1,"revision",0,"proposal","增加引导");
        var res = new MockHttpServletResponse();
        EventReview.serve(req,res);
        assertEquals(status,res.getStatus());
        return json.readTree(res.getContentAsByteArray());
    }
}

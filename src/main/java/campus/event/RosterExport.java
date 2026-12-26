package campus.event;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.servlet.http.HttpServletResponse;
import java.sql.Connection;
import java.util.Map;
import java.util.Set;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;

import static campus.Api.*;
import static campus.Workflow.*;

public final class RosterExport {
    public static void write(Connection c, HttpServletResponse res, String who, int event, String purpose) throws Exception {
        boolean school = Accounts.role(who).equals("admin");
        allow(school || Workflow.club(who) && !rows(c,
            "SELECT id FROM events WHERE id=? AND owner=?",event,who).isEmpty());
        require(Set.of("roster","review","school-review").contains(purpose),"无效导出用途");
        if (purpose.equals("school-review")) allow(school);
        boolean named = purpose.equals("roster");
        var entries = named
            ? rows(c,"SELECT student,state FROM tickets WHERE event_id=? ORDER BY id",event)
            : rows(c,"SELECT state,COUNT(*) n FROM tickets WHERE event_id=? GROUP BY state ORDER BY state",event);
        try (var book = new XSSFWorkbook()) {
            var sheet = book.createSheet(named ? "现场名单" : "复盘汇总");
            var head = sheet.createRow(0);
            head.createCell(0).setCellValue(named ? "学生" : "报名状态");
            head.createCell(1).setCellValue(named ? "状态" : "人数");
            var style = book.createCellStyle();
            var font = book.createFont(); font.setBold(true); style.setFont(font);
            for (var cell : head) cell.setCellStyle(style);
            sheet.createFreezePane(0,1); sheet.setColumnWidth(0,6500); sheet.setColumnWidth(1,4500);
            int lineNumber = 1;
            for (var entry : entries) {
                var line = sheet.createRow(lineNumber++);
                line.createCell(0).setCellValue(entry.get(named ? "student" : "state").toString());
                if (named) line.createCell(1).setCellValue(entry.get("state").toString());
                else line.createCell(1).setCellValue(((Number)entry.get("n")).doubleValue());
            }
            res.setContentType("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
            res.setHeader("Content-Disposition","attachment; filename="+purpose+".xlsx");
            book.write(res.getOutputStream());
        }
    }
}

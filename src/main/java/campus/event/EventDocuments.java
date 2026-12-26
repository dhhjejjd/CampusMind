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

import jakarta.servlet.http.*;
import java.io.*;
import java.util.*;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.apache.poi.ss.usermodel.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
public class EventDocuments {
    @GetMapping("/api/v2/events/{id}/exports/{format:plan.docx|review.xlsx}")
    public void download(@PathVariable int id,@PathVariable String format,@AuthenticationPrincipal Identity.User u,
                         HttpServletRequest request,HttpServletResponse response)throws Exception{
        try(var c=Api.db("primary")){
            c.setTransactionIsolation(java.sql.Connection.TRANSACTION_REPEATABLE_READ);c.setAutoCommit(false);
            var list=Api.rows(c,"SELECT title,owner,place FROM events WHERE id=?",id);
            if(list.isEmpty())throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.NOT_FOUND);
            var event=list.get(0);
            Api.allow(u.role().equals("club")&&u.effective().equals(event.get("owner"))||
                u.role().equals("admin")&&(u.scope().isBlank()||u.scope().equals(""+id)));
            byte[] bytes;String type;
            try(var out=new ByteArrayOutputStream()){
                if(format.equals("plan.docx")){
                    try(var doc=new XWPFDocument()){
                        section(doc,event.get("title").toString(),true);section(doc,"活动场地　"+event.get("place"),false);
                        section(doc,"活动策划",true);
                        var plans=Api.rows(c,"SELECT payload FROM event_preparation WHERE event_id=? ORDER BY revision DESC LIMIT 1",id);
                        if(plans.isEmpty())section(doc,"尚未保存策划方案",false);
                        else{
                            var plan=Api.json.readTree(plans.get(0).get("payload").toString());
                            for(String[] field:List.of(new String[]{"目标","goal"},new String[]{"流程","agenda"},new String[]{"物资","materials"},new String[]{"预计人数","people"}))
                                section(doc,field[0]+"　"+plan.path(field[1]).asText(),false);
                            for(var task:plan.path("tasks"))section(doc,task.path("name").asText()+"　"+task.path("owner").asText()+"　"+task.path("due").asText(),false);
                        }
                        section(doc,"现场纪要",true);
                        var minutes=Api.rows(c,"SELECT body FROM room_minutes WHERE event_id=?",id);
                        section(doc,minutes.isEmpty()?"尚未发布纪要":minutes.get(0).get("body").toString(),false);
                        doc.write(out);
                    }
                    type="application/vnd.openxmlformats-officedocument.wordprocessingml.document";
                }else{
                    try(var book=new XSSFWorkbook()){
                        var rows=Api.rows(c,"SELECT t.student,t.state,r.entrance,r.occurred,r.method_name FROM tickets t LEFT JOIN attendance_receipt r ON r.event_id=t.event_id AND r.student=t.student WHERE t.event_id=? ORDER BY t.id",id);
                        var sheet=book.createSheet("报名签到");var head=sheet.createRow(0);
                        String[] labels={"账号","报名状态","入口","签到时间（Unix 秒）","核验方式"};
                        for(int i=0;i<labels.length;i++){head.createCell(i).setCellValue(labels[i]);sheet.setColumnWidth(i,5500);}
                        heading(book,head);sheet.createFreezePane(0,1);
                        int n=0;
                        for(var data:rows){var row=sheet.createRow(++n);int i=0;
                            for(String key:List.of("student","state","entrance","occurred","method_name")){
                                Object value=data.get(key);var cell=row.createCell(i++);
                                if(value instanceof Number num)cell.setCellValue(num.doubleValue());else cell.setCellValue(Objects.toString(value,""));
                            }
                        }
                        var summary=book.createSheet("复盘统计");var title=summary.createRow(0);
                        title.createCell(0).setCellValue("指标");title.createCell(1).setCellValue("人数");heading(book,title);
                        summary.setColumnWidth(0,7200);summary.setColumnWidth(1,5000);
                        var total=summary.createRow(1);total.createCell(0).setCellValue("票据记录数");
                        total.createCell(1).setCellFormula("COUNTA('报名签到'!A2:A"+Math.max(2,n+1)+")");
                        int index=2;
                        for(String state:List.of("booked","in","offered","waiting","cancelled")){
                            var row=summary.createRow(index++);row.createCell(0).setCellValue(state);
                            row.createCell(1).setCellFormula("COUNTIF('报名签到'!B2:B"+Math.max(2,n+1)+",\""+state+"\")");
                        }
                        book.getCreationHelper().createFormulaEvaluator().evaluateAll();book.write(out);
                    }
                    type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
                }
                bytes=out.toByteArray();
            }
            Identity.audit(c,request,u,"event-export",""+id,"ok",format);c.commit();
            response.setContentType(type);response.setHeader("Content-Disposition","attachment; filename=event-"+id+"-"+format);
            response.getOutputStream().write(bytes);
        }
    }
    private static void section(XWPFDocument doc,String text,boolean heading){
        var r=doc.createParagraph().createRun();r.setBold(heading);r.setFontSize(heading?16:11);r.setText(text);
    }
    private static void heading(Workbook book,Row row){
        var style=book.createCellStyle();var font=book.createFont();font.setBold(true);style.setFont(font);
        style.setFillForegroundColor(IndexedColors.LIGHT_CORNFLOWER_BLUE.getIndex());style.setFillPattern(FillPatternType.SOLID_FOREGROUND);
        row.forEach(c->c.setCellStyle(style));
    }
}
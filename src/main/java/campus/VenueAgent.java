package campus;

import jakarta.servlet.http.HttpServletRequest;
import java.sql.*;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.*;

final class VenueAgent {
    static List<Map<String,Object>> batches(Connection c,String who) throws SQLException {
        allow(club(who) || Accounts.role(who).equals("admin"));
        return rows(c,"SELECT b.*,e.title,p.needs,p.held,p.affected,(SELECT COUNT(*) FROM tickets t WHERE t.event_id=e.id) current_recipients,p.venue_version,(SELECT COUNT(*) FROM change_receipts r WHERE r.batch=b.id) recipients,"+
          "(SELECT COUNT(*) FROM change_receipts r JOIN notices n ON n.id=r.notice_id WHERE r.batch=b.id AND n.ack=1) acknowledged,"+
          "(SELECT COUNT(*) FROM change_receipts r WHERE r.batch=b.id AND r.reminder_id IS NOT NULL) reminded "+
          "FROM venue_changes b LEFT JOIN move_previews p ON p.batch=b.id JOIN events e ON e.id=b.event_id WHERE e.owner=? OR ?='admin' ORDER BY requested_at DESC,b.id",who,Accounts.role(who));
    }
    static long notice(Connection c,int event,String student,String body) throws SQLException {
        try(var p=c.prepareStatement("INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",Statement.RETURN_GENERATED_KEYS)){
            p.setInt(1,event);p.setString(2,student);p.setString(3,body);p.executeUpdate();
            try(var keys=p.getGeneratedKeys()){keys.next();return keys.getLong(1);}
        }
    }
    static void apply(Connection c,HttpServletRequest req,String path,String who,int id) throws SQLException {
        scheduleLock(c);
        var e=event(c,id);
        boolean owner=who.equals(e.get("owner")),admin=Accounts.role(who).equals("admin");
        require("live".equals(e.get("phase")) && now()<number(e,"ends"),"场次已关闭");
        String current=e.get("place").toString();
        if(path.equals("/venueRequest")){
            allow(owner);String place=field(req,"place",120);
            var venues=rows(c,"SELECT * FROM campus_venues WHERE name=?",place);
            require(!venues.isEmpty() && !VenueDirectory.RETIRED.contains(place),"请选择已登记的场馆");
            var proposal=VenueDirectory.preview(c,id,who,e,venues.get(0),"");
            VenueDirectory.submit(c,who,id,e,proposal.get("preview").toString());
            return;
        }
        allow(path.equals("/venueApprove")?admin:admin||owner);
        String batch=field(req,"batch",36);
        var found=rows(c,"SELECT * FROM venue_changes WHERE id=? AND event_id=? FOR UPDATE",batch,id);
        require(!found.isEmpty(),"未找到对应的换场批次");
        var b=found.get(0);
        if(path.equals("/venueApprove")){
            if("approved".equals(b.get("status")))return;
            require("pending".equals(b.get("status")) && number(b,"revision")==number(e,"revision"),"活动已变更，请重新申请");
            String place=b.get("new_place").toString();
            var previews=rows(c,"SELECT * FROM move_previews WHERE batch=?",batch);
            if(!previews.isEmpty())VenueDirectory.check(c,e,previews.get(0));
            else require(false,"旧申请缺少场馆预览，请重新提交");
            conflict(c,id,place,number(e,"starts"),number(e,"ends"));
            change(c,"DELETE FROM event_room WHERE event_id=?",id);
            change(c,"UPDATE events SET place=?,revision=revision+1 WHERE id=?",place,id);
            change(c,"UPDATE event_resource SET resource_key=? WHERE event_id=? AND kind='venue'",place,id);
            change(c,"UPDATE venue_changes SET status='approved' WHERE id=?",batch);
            change(c,"UPDATE venue_changes SET status='superseded' WHERE event_id=? AND status='pending'",id);
            for(var row:rows(c,"SELECT student FROM tickets WHERE event_id=?",id)){
                String student=row.get("student").toString();
                long n=notice(c,id,student,"场地由"+current+"调整至"+place+"，请确认已知悉。");
                change(c,"INSERT INTO change_receipts(batch,notice_id,student) VALUES(?,?,?)",batch,n,student);
            }
        } else {
            require("approved".equals(b.get("status")) && number(e,"revision")==number(b,"revision")+1,"仅能提醒当前有效变更");
            for(var row:rows(c,"SELECT r.student FROM change_receipts r JOIN notices n ON n.id=r.notice_id JOIN tickets t ON t.event_id=n.event_id AND t.student=r.student WHERE r.batch=? AND n.ack=0 AND r.reminder_id IS NULL FOR UPDATE",batch)){
                String student=row.get("student").toString();
                long n=notice(c,id,student,"换场提醒：本场地点为"+current+"，请确认知悉。");
                change(c,"UPDATE change_receipts SET reminder_id=? WHERE batch=? AND student=?",n,batch,student);
            }
        }
    }
}

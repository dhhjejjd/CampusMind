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

import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.*;

/** Shared policy for the wallet, mobile clients and assistant confirmations. Times are epoch seconds. */
public record TicketActions(long ticketId, int eventId, String state, long expires, long revision,
                     String phase, long ends, boolean captain) {
    private static final String SELECT =
        "SELECT t.id ticket_id,t.event_id,t.state,t.expires,e.revision,e.phase,e.ends," +
        "CASE WHEN EXISTS (SELECT 1 FROM project_member m JOIN project_team p ON p.id=m.team " +
        "WHERE m.student=t.student AND m.event_id=t.event_id AND p.leader=t.student) THEN 1 ELSE 0 END captain " +
        "FROM tickets t JOIN events e ON e.id=t.event_id WHERE t.student=?";

    private static TicketActions read(Map<String,Object> row) {
        return new TicketActions(number(row,"ticket_id"),(int)number(row,"event_id"),row.get("state").toString(),
            number(row,"expires"),number(row,"revision"),row.get("phase").toString(),number(row,"ends"),number(row,"captain")==1);
    }

    public static List<Map<String,Object>> mine(Connection c,String who,long time,boolean student) throws SQLException {
        var result=new ArrayList<Map<String,Object>>();
        for(var row:rows(c,SELECT,who)) {
            var t=read(row);
            var cancel=student?t.denial(false,time):"请切换回学生身份";
            var confirm=student?t.denial(true,time):"请切换回学生身份";
            row.remove("captain"); row.remove("ends"); row.remove("phase");
            row.put("actionVersion",1);
            row.put("canCancel",cancel.isEmpty()); row.put("cancelReason",cancel);
            row.put("canConfirm",confirm.isEmpty()); row.put("confirmReason",confirm);
            result.add(row);
        }
        return result;
    }

    public String denial(boolean confirm,long time) {
        if ("cancelled".equals(phase)) return "活动已取消";
        if ("ended".equals(phase) || time>=ends) return "活动已结束";
        if (!"live".equals(phase)) return "活动已关闭";
        if ("in".equals(state)) return "已签到，不能再变更席位";
        if ("offered".equals(state) && time>=expires) return "候补邀请已过期，请刷新票夹";
        if (confirm) return "offered".equals(state) ? "" : "当前没有待确认的候补邀请";
        if (!Set.of("waiting","offered","booked").contains(state)) return "当前票据不可取消";
        return captain ? "请先在项目组队中解散队伍，再取消报名" : "";
    }

    public void check(boolean confirm,long time) {
        String reason=denial(confirm,time);
        require(reason.isEmpty(),reason);
    }

    // Callers must first acquire the event row lock. Re-read the ticket under that lock.
    public static TicketActions lock(Connection c,String who,int event,HttpServletRequest r,boolean confirm) throws SQLException {
        var found=rows(c,SELECT+" AND t.event_id=? FOR UPDATE",who,event);
        require(!found.isEmpty(),"没有有效票据，请刷新票夹");
        var ticket=read(found.get(0));
        ticket.validateSnapshot(r);
        ticket.check(confirm,now());
        return ticket;
    }

    private void validateSnapshot(HttpServletRequest r) {
        // Legacy clients send id only or id+ticketId. Never downgrade a partial v1 snapshot.
        boolean strict=r.getParameter("actionVersion")!=null || r.getParameter("ticketState")!=null || r.getParameter("expires")!=null;
        if (strict) {
            require("1".equals(r.getParameter("actionVersion")),"票夹版本不匹配，请刷新后重试");
            require(state.equals(r.getParameter("ticketState")) && param(r,"expires",-1)==expires,
                "席位状态或邀请时限已变化，请刷新票夹");
        }
        if (strict || r.getParameter("ticketId")!=null)
            require(param(r,"ticketId",-1)==ticketId,"票据已变化，请刷新票夹");
        if (strict || r.getParameter("revision")!=null)
            require(param(r,"revision",-1)==revision,"场次已变化，请重新核对");
    }

    // A one-time assistant intent also binds status and expiry. Its ticket ID is checked separately.
    // Negative values keep these snapshots distinct from legacy positive event-only revisions.
    public long intentRevision() throws Exception {
        return -1L-Long.parseLong(Identity.sha(revision+"|"+state+"|"+expires).substring(0,15),16);
    }
}

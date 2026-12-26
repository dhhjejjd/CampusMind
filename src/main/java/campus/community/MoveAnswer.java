package campus.community;

import campus.access.Accounts;
import campus.access.Identity;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.*;
import java.util.*;
import static campus.booking.Workflow.event;
import static campus.infra.HttpSupport.allow;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** One answer per approved move and original ticket. Never creates a booking or a check-in. */
public final class MoveAnswer {
    private MoveAnswer() {}

    // Used for all projections and writes. Missing historical bindings stay read-only.
    private static final String LIVE = """
        FROM move_answers a
        JOIN change_receipts r ON r.notice_id=a.notice_id
        JOIN venue_changes b ON b.id=r.batch
        JOIN events e ON e.id=b.event_id
        JOIN tickets t ON t.id=a.ticket_id AND t.event_id=e.id AND t.student=r.student
        JOIN identities u ON u.uid=r.student AND u.base_role='student' AND u.status='active'
        WHERE b.status='approved' AND b.revision+1=a.event_version AND e.revision=a.event_version
          AND e.place=b.new_place AND e.phase='live' AND e.ends>?
          AND (t.state IN ('booked','waiting') OR (t.state='offered' AND t.expires>?))
        """;

    public static void state(Connection c,String who,Map<String,Object> data)throws SQLException {
        long at=now();
        var mine=rows(c,"""
            SELECT b.event_id,r.notice_id notice,r.reminder_id reminder,r.batch,
                   a.event_version revision,a.ticket_id,a.choice,a.answered_at,
                   e.title,e.place,e.starts,e.ends,
                   COALESCE((SELECT v.directions FROM campus_venues v WHERE v.name=e.place),'') directions
            """+LIVE+" AND r.student=? ORDER BY e.starts,r.notice_id",at,at,who);
        data.put("moveTasks",mine.stream().filter(row->row.get("choice")==null).toList());
        data.put("moveReceipts",mine.stream().filter(row->row.get("choice")!=null).toList());
    }

    /** Keep the original historical counters separate from actionable counts. */
    public static List<Map<String,Object>> batches(Connection c,String who)throws SQLException {
        long at=now();
        return rows(c,"""
            SELECT b.*,e.title,p.needs,p.held,p.affected,p.venue_version,
                (SELECT COUNT(*) FROM tickets t WHERE t.event_id=e.id) current_recipients,
                (SELECT COUNT(*) FROM change_receipts r WHERE r.batch=b.id) recipients,
                (SELECT COUNT(*) FROM change_receipts r JOIN notices n ON n.id=r.notice_id
                    WHERE r.batch=b.id AND n.ack=1) acknowledged,
                (SELECT COUNT(*) FROM change_receipts r WHERE r.batch=b.id AND r.reminder_id IS NOT NULL) reminded,
                COALESCE(m.pending_count,0) pending_count,COALESCE(m.remindable_count,0) remindable_count,
                COALESCE(m.accepted_count,0) accepted_count,COALESCE(m.declined_count,0) declined_count,
                COALESCE(m.help_count,0) help_count
            FROM venue_changes b LEFT JOIN move_previews p ON p.batch=b.id JOIN events e ON e.id=b.event_id
            LEFT JOIN (
                SELECT r.batch,COUNT(*)-COUNT(a.choice) pending_count,
                       SUM(CASE WHEN a.choice IS NULL AND r.reminder_id IS NULL THEN 1 ELSE 0 END) remindable_count,
                       SUM(CASE WHEN a.choice='ack' THEN 1 ELSE 0 END) accepted_count,
                       SUM(CASE WHEN a.choice='decline' THEN 1 ELSE 0 END) declined_count,
                       SUM(CASE WHEN a.choice='help' THEN 1 ELSE 0 END) help_count
            """+LIVE+"""
                GROUP BY r.batch
            ) m ON m.batch=b.id
            WHERE e.owner=? OR ?='admin' ORDER BY b.requested_at DESC,b.id
            """,at,at,who,Accounts.role(who));
    }

    public static List<Map<String,Object>> remindable(Connection c,String batch)throws SQLException {
        long at=now();
        return rows(c,"SELECT r.student "+LIVE+
            " AND r.batch=? AND a.choice IS NULL AND r.reminder_id IS NULL",at,at,batch);
    }

    public static List<Map<String,Object>> roster(Connection c,int id,String batch)throws SQLException {
        long at=now();
        return rows(c,"""
            SELECT r.student,n.seen,n.is_read,n.ack,CASE WHEN t.id IS NULL THEN 0 ELSE 1 END enrolled,
                   CASE WHEN m.notice_id IS NULL THEN 0 ELSE 1 END remindable
            FROM change_receipts r JOIN notices n ON n.id=r.notice_id
            LEFT JOIN tickets t ON t.event_id=n.event_id AND t.student=r.student
            LEFT JOIN (SELECT r.notice_id
            """+LIVE+"""
              AND r.batch=? AND a.choice IS NULL AND r.reminder_id IS NULL
            ) m ON m.notice_id=r.notice_id
            WHERE n.event_id=? AND r.batch=? ORDER BY r.student
            """,at,at,batch,id,batch);
    }

    private static String one(HttpServletRequest req,String name){
        var values=req.getParameterValues(name);
        require(values!=null && values.length==1 && !values[0].isBlank(),"请核对换场信息后再答复");
        return values[0];
    }

    public static Object submit(Connection c,HttpServletRequest req,int id,Identity.User caller)throws Exception {
        allow(caller.role().equals("student") && caller.uid().equals(caller.effective()) && caller.scope().isEmpty());
        require(Integer.toString(id).equals(one(req,"id")),"活动已变更");
        long notice=Long.parseLong(one(req,"notice"));
        var keys=req.getParameterMap().keySet();
        boolean legacy=keys.equals(Set.of("id","notice"));
        require(legacy || keys.equals(Set.of("id","notice","choice","batch","ticket_id","revision")),"请刷新后重新核对场次");
        String choice=legacy?"ack":one(req,"choice");
        require(Set.of("ack","decline","help").contains(choice),"请选择回复方式");

        // Same lock order as move approval. Revalidate the current session after lock waits.
        scheduleLock(c);
        event(c,id);
        String uid=caller.uid();
        rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid);
        rows(c,"SELECT uid FROM login_sessions WHERE digest=? FOR UPDATE",caller.session());
        allow(caller.equals(Identity.identify(c,req)));
        long at=now();
        var active=rows(c,"SELECT r.batch,r.notice_id,r.reminder_id,a.ticket_id,a.event_version,a.choice,a.answered_at "+
            LIVE+" AND r.student=? AND e.id=? AND (r.notice_id=? OR r.reminder_id=?)",at,at,uid,id,notice,notice);
        require(active.size()==1,"此换场安排已失效，请查看最新日程");
        var task=active.get(0);
        if(!legacy){
            require(one(req,"batch").equals(task.get("batch"))
                && one(req,"revision").equals(task.get("event_version").toString())
                && one(req,"ticket_id").equals(task.get("ticket_id").toString()),"场次或报名已变化，请刷新");
        }
        long key=number(task,"notice_id");
        if(task.get("choice")!=null){
            require(choice.equals(task.get("choice")),"此变更已有其他答复，请查看原回执");
            at=number(task,"answered_at");
        }else{
            try(var stmt=query(c,"UPDATE move_answers SET choice=?,answered_at=? WHERE notice_id=? AND choice IS NULL",choice,at,key)){
                require(stmt.executeUpdate()==1,"答复已变化，请刷新");
            }
            change(c,"UPDATE notices SET seen=1,is_read=1,ack=1 WHERE student=? AND event_id=? AND (id=? OR id=?)",
                uid,id,key,task.get("reminder_id"));
            Identity.audit(c,req,caller,"/ack",String.valueOf(id),"ok","");
            change(c,"INSERT INTO outbox(event_id,action) VALUES(?,?)",id,"/ack");
            req.setAttribute("changedEvent",id);
        }
        return Map.of("ok",true,"id",id,"notice",key,"batch",task.get("batch"),"ticket_id",task.get("ticket_id"),
            "revision",task.get("event_version"),"choice",choice,"answered_at",at);
    }
}

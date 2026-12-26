package campus.venue;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.util.*;
import java.sql.Connection;

import static campus.Api.*;
import static campus.Workflow.number;
import static campus.Workflow.now;
import static campus.venue.RoundService.check;

/** Final assignments refer to existing tickets. A receipt is never a substitute for a ticket or check-in. */
public final class RoundConfirmation {
    private RoundConfirmation() {}

    public static String issue(Connection c,Map<String,Object> event,Attendance.Rule rule,long time) throws Exception {
        if("closed".equals(rule.mode()) || rule.stop()<=time) return "签到已关闭，请先与现场负责人核对。";
        if(!rows(c,"SELECT 1 FROM tickets WHERE event_id=? AND state='offered' AND expires>? LIMIT 1",event.get("id"),time).isEmpty())
            return "仍有候补名额等待确认。请等报名结果确定后重新预演。";
        return "";
    }

    /** Check-in changes booked to in, without changing a person's assigned workstation. */
    private static String assignedRoster(Connection c,int eventId) throws Exception {
        var actual=rows(c,"""
            SELECT t.id,t.student,m.team,g.stage,g.revision,g.leader
            FROM tickets t
            LEFT JOIN project_member m ON m.student=t.student AND m.event_id=t.event_id
            LEFT JOIN project_team g ON g.id=m.team AND g.event_id=t.event_id
            WHERE t.event_id=? AND t.state IN ('booked','in') ORDER BY t.id
            """,eventId);
        var last=rows(c,"SELECT COALESCE(MAX(id),0) AS marker FROM outbox WHERE event_id=? AND action='team-disband'",eventId);
        return Identity.sha(json.writeValueAsString(List.of(actual,last)));
    }

    public static boolean current(Connection c,Map<String,Object> e,Map<String,Object> plan,long time) throws Exception {
        if(!"live".equals(e.get("phase")) || time>=number(e,"ends") || !e.get("owner").equals(plan.get("host_uid"))
                || number(e,"revision")!=number(plan,"event_rev")) return false;
        var records=rows(c,"SELECT roster_hash FROM round_confirmation WHERE plan_id=?",plan.get("plan_id"));
        if(records.size()!=1 || !assignedRoster(c,(int)number(e,"id")).equals(records.get(0).get("roster_hash"))) return false;
        try { return RoundBinding.digest(c,e,RoundService.keys(plan)).equals(plan.get("binding_hash")); }
        catch(IllegalArgumentException invalid) { return false; }
    }

    public static void project(Connection c,Identity.User user,Map<String,Object> plan,Map<String,Object> response) throws Exception {
        Object pid=plan.get("plan_id");
        var summary=rows(c,"SELECT confirmed_at,receipt_count FROM round_confirmation WHERE plan_id=?",pid).get(0);
        response.put("confirmedAt",summary.get("confirmed_at"));
        if(RoundService.host(user)) {
            response.put("receiptCount",summary.get("receipt_count"));
        } else {
            var mine=rows(c,"""
                SELECT r.receipt_id,r.device_key FROM round_receipt r
                JOIN round_member m ON m.plan_id=r.plan_id AND m.ticket_id=r.ticket_id
                WHERE m.plan_id=? AND m.uid=?
                """,pid,user.uid());
            check(mine.size()==1,"请联系主办方重新核对工位");
            response.put("receiptId",mine.get(0).get("receipt_id"));
            response.put("deviceKey",mine.get(0).get("device_key"));
        }
    }

    // Called with calendar, event and latest proposal locked in this order, never by an agent tool.
    public static boolean confirm(Connection c,Map<String,Object> event,Map<String,Object> plan,Identity.User user,
                           RoundCommand command,long time) throws Exception {
        allow(RoundService.host(user) && user.uid().equals(plan.get("host_uid")));
        long version=number(plan,"version_no");
        if("confirmed".equals(plan.get("stage")) && command.version()==version-1) return false;
        check(version==command.version(),"答复有变化，请刷新后再确认");
        check("ready".equals(RoundService.phase(c,event,plan,time)),"征询未完成、已截止或安排有变化，请刷新");
        var rule=Attendance.rule(c,event);
        String issue=issue(c,event,rule,time);
        check(issue.isEmpty(),issue);
        var roster=RehearsalSnapshot.current(c,event,command.eventId(),number(plan,"event_rev"),time);
        var preview=RehearsalSnapshot.preview(roster,(int)number(plan,"desks"),(int)number(plan,"extra"));
        check(preview.feasible() && preview.movedGroups()>0 && roster.offered()==0,"请重新核对分轮安排");
        var moved=new HashSet<Integer>();
        for(var proposal:preview.proposals()) moved.add(proposal.index());
        var ballots=rows(c,"""
            SELECT m.ticket_id,m.group_no,m.round_no,m.reply,m.replied_at
            FROM round_member m JOIN tickets t ON t.id=m.ticket_id AND t.student=m.uid
            WHERE m.plan_id=? AND t.event_id=? AND t.state IN ('booked','in') FOR UPDATE
            """,command.planId(),command.eventId());
        var byTicket=new HashMap<Long,Map<String,Object>>();
        for(var ballot:ballots) byTicket.put(number(ballot,"ticket_id"),ballot);
        check(byTicket.size()==roster.booked(),"票据和征询人数不符，请重新核对");
        var devices=RoundService.keys(plan);
        int[] offset={0,0};
        int group=0, count=0;
        long until=number(plan,"reply_until");
        try(var insert=c.prepareStatement("INSERT INTO round_receipt(plan_id,ticket_id,receipt_id,device_key) VALUES(?,?,?,?)")) {
            for(var unit:roster.units()) {
                boolean later=moved.contains(++group);
                int index=later?1:0;
                check(offset[index]<number(plan,later?"extra":"desks") && offset[index]<devices.size(),"可用工位不足");
                String device=devices.get(offset[index]++);
                for(long ticket:unit.tickets()) {
                    var ballot=byTicket.remove(ticket);
                    check(ballot!=null && number(ballot,"group_no")==group && number(ballot,"round_no")==index+1
                            && (later?"agree":"kept").equals(ballot.get("reply")),"队伍或意愿已变化，请重新核对");
                    if(later) check(ballot.get("replied_at")!=null && number(ballot,"replied_at")<until,"存在未按时答复的成员");
                    insert.setString(1,command.planId());
                    insert.setLong(2,ticket);
                    insert.setString(3,UUID.randomUUID().toString());
                    insert.setString(4,device);
                    insert.addBatch();
                    count++;
                }
            }
            check(byTicket.isEmpty() && count==roster.booked(),"报名记录不完整");
            insert.executeBatch();
        }
        String rosterHash=assignedRoster(c,command.eventId());
        long confirmedAt=now();
        check(confirmedAt<until && confirmedAt<rule.stop(),"已过确认或签到截止时间");
        change(c,"INSERT INTO round_confirmation(plan_id,roster_hash,confirmed_at,receipt_count) VALUES(?,?,?,?)",
                command.planId(),rosterHash,confirmedAt,count);
        RoundService.transition(c,plan,"confirmed",confirmedAt);
        change(c,"""
            INSERT INTO notices(event_id,student,body)
            SELECT ?,m.uid,? FROM round_member m JOIN round_receipt r
              ON r.plan_id=m.plan_id AND r.ticket_id=m.ticket_id WHERE m.plan_id=?
            """,command.eventId(),"工位分轮已确认，请在活动详情查看本人回执。请按原签到时间到场，回执不能用于签到。",command.planId());
        return true;
    }
}

package campus.venue;

import campus.access.Identity;
import campus.booking.Attendance;
import com.baomidou.dynamic.datasource.annotation.DS;
import jakarta.servlet.http.HttpServletRequest;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.datasource.TransactionAwareDataSourceProxy;
import org.springframework.transaction.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import static campus.booking.Workflow.event;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** One proposal per event at a time. Lock order is shared with scheduling and registration. */
@org.springframework.stereotype.Service
@DS("primary")
public class RoundService {
    private final DataSource database;
    private static final Set<String> OPEN=Set.of("pending","ready");

    public RoundService(DataSource ds) { database=new TransactionAwareDataSourceProxy(ds); }

    @jakarta.annotation.PostConstruct
    public void initializeLocal() throws Exception {
        if(LOCAL) try(var c=database.getConnection()) { schema(c); }
    }

    public static void schema(Connection c) throws Exception {
        try(var in=RoundService.class.getResourceAsStream("/rounds.sql");var st=c.createStatement()) {
            for(var sql:new String(Objects.requireNonNull(in).readAllBytes(),StandardCharsets.UTF_8).split(";"))
                if(!sql.isBlank()) st.execute(sql);
        }
    }

    public static void check(boolean condition,String msg) {
        if(!condition) throw new ResponseStatusException(HttpStatus.CONFLICT,msg);
    }

    public static boolean host(Identity.User u) { return "club".equals(u.role()); }

    private static Identity.User authorize(Connection c,HttpServletRequest req,Map<String,Object> event) throws Exception {
        allow(req.getHeader("X-Campus-Grant")==null);
        var u=Identity.identify(c,req);
        allow(!u.session().isBlank() && u.effective().equals(u.uid()) && u.scope().isEmpty()
                && ("student".equals(u.role()) || host(u) && u.uid().equals(event.get("owner"))));
        return u;
    }

    public static Map<String,Object> latest(Connection c,int id,boolean lock) throws Exception {
        var result=rows(c,"SELECT * FROM round_plan WHERE event_id=? ORDER BY seq_no DESC LIMIT 1"+(lock?" FOR UPDATE":""),id);
        return result.isEmpty()?null:result.get(0);
    }

    public static List<String> keys(Map<String,Object> plan) {
        return List.of(plan.get("device_keys").toString().split(","));
    }

    public static String phase(Connection c,Map<String,Object> e,Map<String,Object> plan,long time) throws Exception {
        if(plan==null) return "none";
        String stage=plan.get("stage").toString();
        if("confirmed".equals(stage)) return RoundConfirmation.current(c,e,plan,time)?"confirmed":"stale";
        if(!OPEN.contains(stage)) return stage;
        if(time>=number(plan,"reply_until")) return "expired";
        if(!e.get("owner").equals(plan.get("host_uid"))) return "stale";
        try {
            var current=RehearsalSnapshot.current(c,e,(int)number(e,"id"),number(plan,"event_rev"),time);
            if(current.snapshot().equals(plan.get("snapshot_hash"))
                    && RoundBinding.digest(c,e,keys(plan)).equals(plan.get("binding_hash"))) return stage;
        } catch(RehearsalSnapshot.Changed | IllegalArgumentException ignored) {
            // A changed roster, closed venue or reservation conflict invalidates the entire agreement.
        }
        return "stale";
    }

    public static Map<String,Object> display(Connection c,Map<String,Object> e,Identity.User user,Map<String,Object> plan,long time) throws Exception {
        var data=new LinkedHashMap<String,Object>();
        data.put("eventId",e.get("id"));
        data.put("now",time);
        data.put("stage","none");
        if(host(user)) {
            data.put("revision",e.get("revision"));
            data.put("starts",e.get("starts"));
            data.put("ends",e.get("ends"));
            data.put("devices",RoundBinding.devices(c,e));
        }
        if(plan==null) return data;
        Object pid=plan.get("plan_id");
        if(host(user)) {
            if(!user.uid().equals(plan.get("host_uid"))) return data;
            var counts=rows(c,"SELECT COUNT(*) AS invited, SUM(CASE WHEN reply='agree' THEN 1 ELSE 0 END) AS agreed FROM round_member WHERE plan_id=? AND round_no=2",pid).get(0);
            data.put("invitedCount",counts.get("invited"));
            data.put("agreeCount",counts.get("agreed"));
            data.put("version",plan.get("version_no"));
            data.put("desks",plan.get("desks"));
            data.put("extra",plan.get("extra"));
            data.put("deviceKeys",keys(plan));
        } else {
            var mine=rows(c,"""
                SELECT m.reply,m.round_no FROM round_member m
                JOIN tickets t ON t.id=m.ticket_id AND t.event_id=? AND t.student=m.uid AND t.state IN ('booked','in')
                WHERE m.plan_id=? AND m.uid=? AND (m.round_no=2 OR EXISTS(
                    SELECT 1 FROM round_confirmation rc WHERE rc.plan_id=m.plan_id))
                """,e.get("id"),pid,user.uid());
            if(mine.isEmpty()) return data;
            data.put("choice",mine.get(0).get("reply"));
            data.put("round",mine.get(0).get("round_no"));
        }
        String state=phase(c,e,plan,time);
        data.put("stage",state);
        var rule=Attendance.rule(c,e);
        data.put("checkinStart",rule.start());
        data.put("checkinStop",rule.stop());
        if("confirmed".equals(state)) RoundConfirmation.project(c,user,plan,data);
        if("ready".equals(state) && host(user)) {
            String issue=RoundConfirmation.issue(c,e,rule,time);
            if(!issue.isEmpty()) data.put("confirmIssue",issue);
        }
        data.put("planId",pid);
        data.put("starts",plan.get("starts"));
        data.put("ends",plan.get("ends"));
        data.put("split",plan.get("split_at"));
        data.put("replyUntil",plan.get("reply_until"));
        return data;
    }

    @Transactional(readOnly=true,rollbackFor=Exception.class,isolation=Isolation.REPEATABLE_READ)
    public Map<String,Object> view(HttpServletRequest req,int id) throws Exception {
        try(var c=database.getConnection()) {
            var events=rows(c,"SELECT * FROM events WHERE id=?",id);
            allow(events.size()==1);
            var e=events.get(0);
            var user=authorize(c,req,e);
            return display(c,e,user,latest(c,id,false),now());
        }
    }

    @Transactional(rollbackFor=Exception.class,isolation=Isolation.READ_COMMITTED)
    public Map<String,Object> submit(HttpServletRequest req,RoundCommand cmd) throws Exception {
        try(var c=database.getConnection()) {
            int id=cmd.eventId();
            scheduleLock(c);
            var e=event(c,id);
            var plan=latest(c,id,true);
            var user=authorize(c,req,e);
            long time=now();
            boolean changed;
            if(cmd.invite()!=null) {
                allow(host(user));
                var cached=rows(c,"SELECT * FROM round_plan WHERE event_id=? AND request_id=?",id,cmd.invite().requestId());
                String digest=Identity.sha(json.writeValueAsString(cmd.invite()));
                if(!cached.isEmpty()) {
                    var prior=cached.get(0);
                    check(plan!=null && plan.get("plan_id").equals(prior.get("plan_id")),"已有更新的征询，请刷新");
                    check(user.uid().equals(prior.get("host_uid")) && digest.equals(prior.get("request_hash")),"请重新核对征询内容");
                    return display(c,e,user,prior,time);
                }
                invite(c,e,plan,user,cmd.invite(),digest,time);
                changed=true;
            } else {
                allow(host(user)==Set.of("withdraw","confirm").contains(cmd.action()));
                check(plan!=null && cmd.planId().equals(plan.get("plan_id")),"征询已更新，请刷新");
                changed="confirm".equals(cmd.action()) ? RoundConfirmation.confirm(c,e,plan,user,cmd,time)
                        : answer(c,e,plan,user,cmd,time);
            }
            plan=latest(c,id,false);
            if(changed) {
                Identity.audit(c,req,user,"round."+cmd.action(),plan.get("plan_id").toString(),"ok","场次 "+id);
                change(c,"INSERT INTO outbox(event_id,action) VALUES(?,?)",id,"round."+cmd.action());
            }
            return display(c,e,user,plan,now());
        }
    }

    private void invite(Connection c,Map<String,Object> e,Map<String,Object> old,Identity.User user,
                        RoundCommand.Invite form,String digest,long time) throws Exception {
        int id=(int)number(e,"id");
        long starts=number(e,"starts"), ends=number(e,"ends");
        String state=phase(c,e,old,time);
        check(!OPEN.contains(state) && !"confirmed".equals(state),"已有征询，请先核对当前进度");
        require(time<form.replyUntil() && form.replyUntil()<=starts,"答复时间需在活动开始前");
        require(form.split()-starts>=300 && ends-form.split()>=300,"每轮至少五分钟");
        RehearsalSnapshot.Roster roster;
        String binding;
        try {
            roster=RehearsalSnapshot.current(c,e,id,form.revision(),time);
            binding=RoundBinding.digest(c,e,form.devices());
        } catch(RehearsalSnapshot.Changed | IllegalArgumentException ex) {
            throw new ResponseStatusException(HttpStatus.CONFLICT,"场次、场馆或工位已变化，请重新预演");
        }
        check(form.snapshot().equals(roster.snapshot()),"报名情况已更新，请重新预演");
        var preview=RehearsalSnapshot.preview(roster,form.desks(),form.extra());
        check(preview.feasible() && preview.movedGroups()>0,"当前方案无需征询或工位不足");
        var moved=new HashSet<Integer>();
        for(var proposal:preview.proposals()) moved.add(proposal.index());
        var holders=new HashMap<Long,String>();
        for(var row:rows(c,"SELECT id,student FROM tickets WHERE event_id=?",id))
            holders.put(number(row,"id"),row.get("student").toString());
        if(old!=null && OPEN.contains(old.get("stage"))) transition(c,old,state,time);
        String pid=UUID.randomUUID().toString();
        change(c,"""
            INSERT INTO round_plan(plan_id,event_id,host_uid,request_id,request_hash,version_no,event_rev,
                snapshot_hash,binding_hash,stage,starts,split_at,ends,reply_until,created_at,updated_at,device_keys,desks,extra)
            VALUES(?,?,?,?,?,1,?,?,?,'pending',?,?,?,?,?,?,?,?,?)
            """,pid,id,user.uid(),form.requestId(),digest,form.revision(),form.snapshot(),binding,starts,form.split(),ends,
                form.replyUntil(),time,time,String.join(",",form.devices()),form.desks(),form.extra());
        int group=0;
        try(var members=c.prepareStatement("INSERT INTO round_member(plan_id,ticket_id,uid,group_no,round_no,reply) VALUES(?,?,?,?,?,?)")) {
            for(var unit:roster.units()) {
                boolean ask=moved.contains(++group);
                for(long ticket:unit.tickets()) {
                    String uid=holders.get(ticket);
                    check(uid!=null,"报名信息已变化，请重新预演");
                    members.setString(1,pid);
                    members.setLong(2,ticket);
                    members.setString(3,uid);
                    members.setInt(4,group);
                    members.setInt(5,ask?2:1);
                    members.setString(6,ask?"pending":"kept");
                    members.addBatch();
                }
            }
            members.executeBatch();
        }
        change(c,"INSERT INTO notices(event_id,student,body) SELECT ?,uid,? FROM round_member WHERE plan_id=? AND round_no=2",
                id,"活动拟分两轮使用工位，请到活动详情答复能否参加第二轮。原票和签到时间不变。",pid);
        check(now()<Math.min(roster.validUntil(),form.replyUntil()),"预演已过期，请重新核对");
    }

    private boolean answer(Connection c,Map<String,Object> e,Map<String,Object> plan,Identity.User user,
                           RoundCommand cmd,long time) throws Exception {
        if(host(user)) {
            allow(user.uid().equals(plan.get("host_uid")));
            if("withdrawn".equals(plan.get("stage")) && cmd.version()==number(plan,"version_no")-1) return false;
            check(cmd.version()==number(plan,"version_no"),"已有新答复，请重新核对");
            check(OPEN.contains(phase(c,e,plan,time)),"征询已结束或条件已变化");
            transition(c,plan,"withdrawn",time);
            return true;
        }
        var mine=rows(c,"SELECT reply FROM round_member WHERE plan_id=? AND uid=? AND round_no=2 FOR UPDATE",cmd.planId(),user.uid());
        allow(mine.size()==1);
        check(!"confirmed".equals(plan.get("stage")),"分轮已经确认，无法更改答复");
        if(cmd.action().equals(mine.get(0).get("reply"))) return false;
        check(OPEN.contains(phase(c,e,plan,time)) && now()<number(plan,"reply_until"),"征询已结束或条件已变化，请刷新查看");
        change(c,"UPDATE round_member SET reply=?,replied_at=? WHERE plan_id=? AND uid=?",cmd.action(),time,cmd.planId(),user.uid());
        String next="declined";
        if("agree".equals(cmd.action())) {
            next=rows(c,"SELECT 1 FROM round_member WHERE plan_id=? AND round_no=2 AND reply<>'agree' LIMIT 1",cmd.planId())
                    .isEmpty()?"ready":"pending";
        }
        transition(c,plan,next,time);
        return true;
    }

    public static void transition(Connection c,Map<String,Object> plan,String stage,long time) throws Exception {
        try(var update=query(c,"UPDATE round_plan SET version_no=version_no+1,stage=?,updated_at=? WHERE plan_id=? AND version_no=?",
                stage,time,plan.get("plan_id"),plan.get("version_no"))) {
            check(update.executeUpdate()==1,"征询已更新，请重新核对");
        }
    }
}

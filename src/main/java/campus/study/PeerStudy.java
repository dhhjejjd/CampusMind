package campus.study;

import campus.access.Identity;
import campus.study.StudyInput.Changed;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;
import static campus.study.StudyInput.TOPICS;
import static campus.study.StudyInput.fields;
import static campus.study.StudyInput.schema;
import static campus.study.StudyInput.uuid;

/** Fifteen-minute online appointments. The calendar mutex also covers paired drafts. */
@RestController
public final class PeerStudy {
    public static final int LENGTH=900;
    private static final String JOIN=" FROM peer_slot s JOIN peer_skill k ON k.id=s.skill ";
    private static final String SESSION=" FROM peer_booking b JOIN peer_slot s ON s.id=b.slot JOIN peer_skill k ON k.id=s.skill ";
    private static final String LIVE=" (b.state='accepted' OR (b.state='held' AND b.expires>?)) ";
    private static final String IDENTITY="SELECT uid FROM identities WHERE uid=? FOR UPDATE";
    public static long serverTime(Connection c)throws Exception {
        return number(rows(c,"SELECT UNIX_TIMESTAMP() AS ts").get(0),"ts");
    }
    public static boolean allowedLoad(List<Long> starts,long proposed){
        var times=new ArrayList<>(starts);
        times.add(proposed);
        Collections.sort(times);
        for(int i=12;i<times.size();i++){
            if(times.get(i)-times.get(i-12)<604800)return false;
        }
        return true;
    }
    public static boolean expired(long at,long deadline){return at>=deadline;}
    public static String status(String state,long starts,long expires,long at) {
        if(state.equals("held")&&expired(at,expires))return "expired";
        if(state.equals("accepted")&&expired(at,starts+LENGTH))return "ended";
        return state;
    }
    private static boolean present(Connection c)throws Exception{
        try(var tables=c.getMetaData().getTables(c.getCatalog(),null,"peer_skill",null)){return tables.next();}
    }
    // Expired holds and completed sessions must retain their original outcome after revocation.
    private static final String ACTIVE=" ((state='held' AND expires>?) OR (state='accepted' AND slot IN (SELECT id FROM peer_slot WHERE starts>?))) ";
    public static void cancelDemand(Connection c,String id,long at)throws Exception{
        change(c,"UPDATE peer_booking SET state='cancelled' WHERE demand=? AND "+ACTIVE,id,at,at-LENGTH);
    }
    public static void suspend(Connection c,String uid)throws Exception{
        if(!present(c))return;
        scheduleLock(c);
        change(c,"UPDATE peer_skill SET state='revoked',live_key=NULL WHERE mentor=? AND live_key IS NOT NULL",uid);
        change(c,"UPDATE peer_slot SET closed=1 WHERE skill IN (SELECT id FROM peer_skill WHERE mentor=?)",uid);
        long at=serverTime(c);
        change(c,"UPDATE peer_booking SET state='cancelled' WHERE "+ACTIVE+" AND (learner=? OR slot IN (SELECT s.id"+JOIN+"WHERE k.mentor=?))",at,at-LENGTH,uid,uid);
    }
    public static void erase(Connection c,String uid)throws Exception{
        if(!present(c))return;
        suspend(c,uid);
        String alias="deleted-"+UUID.randomUUID();
        change(c,"UPDATE peer_booking SET learner=? WHERE learner=?",alias,uid);
        change(c,"UPDATE peer_skill SET mentor=? WHERE mentor=?",alias,uid);
    }
    private static Identity.User actor(Connection c,HttpServletRequest r)throws Exception{
        var u=Identity.identify(c,r);
        allow(Set.of("student","admin").contains(u.role())&&u.uid().equals(u.effective())&&u.scope().isEmpty()&&r.getHeader("X-Campus-Grant")==null);
        return u;
    }
    @RequestMapping(value = {"/compat/peer-study", "/api/peer-study"},
            method = {RequestMethod.GET, RequestMethod.POST})
    public void handle(HttpServletRequest r,HttpServletResponse out)throws IOException{
        r.setAttribute("trace",UUID.randomUUID().toString());
        r.setCharacterEncoding("UTF-8");
        out.setHeader("Cache-Control","private, no-store");
        try(var c=db(r,"primary")){
            require(r.getQueryString()==null,"请使用表单");
            boolean read="GET".equals(r.getMethod());
            if(!read&&!"POST".equals(r.getMethod())){out.setStatus(405);return;}
            c.setTransactionIsolation(read?Connection.TRANSACTION_REPEATABLE_READ:Connection.TRANSACTION_READ_COMMITTED);
            var u=actor(c,r);
            schema(c,r);
            c.setAutoCommit(false);
            Object result;
            try{
                if(read){fields(r);result=list(c,u,serverTime(c));}
                else{
                    String action=field(r,"action",15),id=uuid(r,"id");
                    scheduleLock(c);
                    rows(c,IDENTITY,u.uid());
                    allow(u.equals(actor(c,r)));
                    long at=serverTime(c);
                    change(c,"UPDATE peer_booking SET state='expired' WHERE state='held' AND expires<=?",at);
                    mutate(c,r,u,action,id,at);
                    Identity.audit(c,r,u,"peer."+action,id,"ok","互助办理");
                    result=Map.of("id",id);
                }
                c.commit();
            }catch(Exception ex){c.rollback();throw ex;}
            output(out,result);
        }catch(SecurityException e){fail(out,403,"没有办理权限，请核对本人资格和求助");}
        catch(IllegalArgumentException e){fail(out,400,"请检查主题、时段和人数，至少提前一分钟，限七天内");}
        catch(Changed e){fail(out,409,e.getMessage());}
        catch(java.sql.SQLIntegrityConstraintViolationException e){fail(out,409,"原操作已变化，请刷新");}
        catch(Exception e){log.error("peer request {} {}",r.getAttribute("trace"),e.getClass().getSimpleName());fail(out,500,"请刷新确认预约状态");}
    }
    private static void fail(HttpServletResponse out,int status,String msg)throws IOException{
        out.setStatus(status);output(out,Map.of("error",msg));
    }

    // Correlates peer_skill k and peer_slot s. Bind the server time for expiring ticket offers.
    public static final String MENTOR_FREE="NOT EXISTS (SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id"
            +" WHERE t.student=k.mentor AND e.phase='live' AND e.starts<s.starts+"+LENGTH+" AND e.ends>s.starts"
            +" AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?)))";
    private static final String SUPPLY="SELECT s.id,k.topic,s.starts,s.capacity,k.mentor,"
            +" s.capacity-(SELECT COUNT(*) FROM peer_booking b WHERE b.slot=s.id AND "+LIVE+") AS available"
            +JOIN+"WHERE s.closed=0 AND k.state='approved' AND s.starts>? ";
    // A mentor may have voted for A. Only the organizer's single-helper budget excludes proposal voters.
    public static boolean hasSupply(Connection c,String uid,String topic,long starts,long at)throws Exception{
        return !rows(c,"SELECT 1 FROM ("+SUPPLY+"AND k.mentor<>? AND k.topic=? AND s.starts=? AND "
                +MENTOR_FREE+") candidates WHERE available>0 LIMIT 1",at,at,uid,topic,starts,at).isEmpty();
    }

    public static List<Map<String,Object>> visibleSlots(Connection c,String uid,long at)throws Exception{
        // Keep the mentor's own slot manageable even when it can no longer take new learners.
        var slots=rows(c,SUPPLY+"AND (k.mentor=? OR ("+MENTOR_FREE
                +" AND EXISTS (SELECT 1 FROM study_request d WHERE d.student=? AND d.topic=k.topic"
                +" AND d.channel='peer' AND d.active_key IS NOT NULL AND d.expires>s.starts)))"
                +" ORDER BY s.starts,s.id",at,at,uid,at,uid);
        for(var s:slots)s.put("mine",uid.equals(s.remove("mentor")));
        return slots;
    }

    private static Object list(Connection c,Identity.User u,long at)throws Exception{
        String uid=u.uid();
        if(u.role().equals("admin"))return Map.of("now",at,"skills",rows(c,
                "SELECT id,topic,state,mentor AS student FROM peer_skill WHERE live_key IS NOT NULL ORDER BY created DESC,id"),
                "slots",List.of(),"bookings",List.of());
        var skills=rows(c,"SELECT id,topic,state FROM peer_skill WHERE mentor=? ORDER BY created DESC,id",uid);
        var slots=visibleSlots(c,uid,at);
        var bookings=rows(c,"SELECT b.id,b.slot,k.topic,s.starts,b.expires,b.state,k.mentor"+SESSION+
            "WHERE (b.learner=? OR k.mentor=?) AND s.starts>? ORDER BY s.starts,b.id",uid,uid,at-7*86400);
        for(var b:bookings){
            b.put("mentor",uid.equals(b.remove("mentor")));
            b.put("state",status(b.get("state").toString(),number(b,"starts"),number(b,"expires"),at));
        }
        return Map.of("now",at,"slots",slots,"bookings",bookings,"skills",skills);
    }
    private static void check(boolean ok,String message){if(!ok)throw new Changed(message);}
    private static void noConflict(Connection c,String uid,long start,long at)throws Exception{
        long end=start+LENGTH;
        check(rows(c,"SELECT s.id"+JOIN+"WHERE k.mentor=? AND s.closed=0 AND s.starts<? AND s.starts>?",uid,end,start-LENGTH).isEmpty()
                && rows(c,"SELECT b.id"+SESSION+"WHERE b.learner=? AND "+LIVE+"AND s.starts<? AND s.starts>?",uid,at,end,start-LENGTH).isEmpty(),
                "与另一个互助时段冲突");
        check(rows(c,"SELECT e.id FROM tickets t JOIN events e ON e.id=t.event_id WHERE t.student=? AND e.phase='live' AND e.starts<? AND e.ends>? AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))",uid,end,start,at).isEmpty(),"与已约活动冲突");
    }
    private static String topic(HttpServletRequest r){
        String topic=field(r,"topic",32);require(TOPICS.contains(topic),"无效主题");return topic;
    }
    private static void mutate(Connection c,HttpServletRequest r,Identity.User u,String op,String id,long at)throws Exception{
        String uid=u.uid();
        if(Set.of("approve","revoke").contains(op)){
            fields(r,"action","id");allow(u.role().equals("admin"));
            var skill=rows(c,"SELECT state FROM peer_skill WHERE id=?",id);
            allow(!skill.isEmpty());
            String state=skill.get(0).get("state").toString();
            if(op.equals("approve")){
                check(!state.equals("revoked"),"申请已撤回");
                change(c,"UPDATE peer_skill SET state='approved' WHERE id=?",id);
            }else{
                change(c,"UPDATE peer_skill SET state='revoked',live_key=NULL WHERE id=?",id);
                change(c,"UPDATE peer_slot SET closed=1 WHERE skill=?",id);
                change(c,"UPDATE peer_booking SET state='cancelled' WHERE "+ACTIVE+" AND slot IN (SELECT id FROM peer_slot WHERE skill=?)",at,at-LENGTH,id);
            }
            return;
        }
        allow(u.role().equals("student"));
        switch(op){
            case "apply"->{
                fields(r,"action","id","topic");String topic=topic(r);
                String key=Identity.sha(uid+":"+topic);
                var old=rows(c,"SELECT id,live_key FROM peer_skill WHERE id=? OR live_key=?",id,key);
                if(!old.isEmpty()){
                    check(old.size()==1 && id.equals(old.get(0).get("id")) && key.equals(old.get(0).get("live_key")),"同一主题已有申请或原申请已撤销");
                    return;
                }
                change(c,"INSERT INTO peer_skill VALUES(?,?,?,'pending',?,?)",id,uid,topic,at,key);
            }
            case "offer"->{
                fields(r,"action","id","topic","starts","capacity");
                String topic=topic(r);long starts=param(r,"starts",0),cap=param(r,"capacity",0);
                var approved=rows(c,"SELECT id FROM peer_skill WHERE mentor=? AND topic=? AND state='approved'",uid,topic);
                allow(!approved.isEmpty());
                var prior=rows(c,"SELECT skill,starts,capacity,closed FROM peer_slot WHERE id=?",id);
                Object skill=approved.get(0).get("id");
                if(!prior.isEmpty()){
                    var p=prior.get(0);
                    check(skill.equals(p.get("skill"))&&starts==number(p,"starts")&&cap==number(p,"capacity")&&number(p,"closed")==0,"时段已变化");return;
                }
                require(starts>=at+60&&starts<=at+7*86400&&cap>=1&&cap<=3,"时段或人数无效");
                noConflict(c,uid,starts,at);
                check(allowedLoad(rows(c,"SELECT s.starts"+JOIN+"WHERE k.mentor=? AND s.closed=0 AND s.starts>? AND s.starts<?",uid,starts-604800,starts+604800)
                        .stream().map(row->number(row,"starts")).toList(),starts),"七天内最多开放十二场");
                change(c,"INSERT INTO peer_slot(id,skill,starts,capacity) VALUES(?,?,?,?)",id,skill,starts,cap);
            }
            case "close"->{
                fields(r,"action","id");
                var s=rows(c,"SELECT s.starts"+JOIN+"WHERE s.id=? AND k.mentor=?",id,uid);
                allow(!s.isEmpty());
                check(number(s.get(0),"starts")+LENGTH>at,"时段已结束");
                change(c,"UPDATE peer_slot SET closed=1 WHERE id=?",id);
                change(c,"UPDATE peer_booking SET state='cancelled' WHERE slot=? AND "+ACTIVE,id,at,at-LENGTH);
            }
            case "hold"->hold(c,r,uid,id,at);
            case "accept","decline","cancel"->respond(c,r,uid,id,op,at);
            default->throw new IllegalArgumentException();
        }
    }
    private static void hold(Connection c,HttpServletRequest r,String uid,String id,long at)throws Exception{
        boolean bound=r.getParameterMap().containsKey("rid");
        if(bound)fields(r,"action","id","slot","rid");else fields(r,"action","id","slot");
        String rid=bound?uuid(r,"rid"):null;
        hold(c,uid,id,at,rid,uuid(r,"slot"),null,0);
    }
    // A lost reply may be retried from either node. Never extend a hold when replaying it.
    public static boolean sameBooking(Connection c,String uid,String id,long at,String rid,String slot,String topic,long start)throws Exception{
        return !rows(c,"SELECT 1"+SESSION+"WHERE b.learner=? AND b.id=? AND b.demand=? AND b.slot=? AND k.topic=?"
                +" AND s.starts=? AND s.closed=0 AND k.state='approved' AND "+LIVE,uid,id,rid,slot,topic,start,at).isEmpty();
    }
    // A guided hold must still refer to the exact topic and start shown to this student.
    public static void hold(Connection c,String uid,String id,long at,String rid,String slot,String topic,long start)throws Exception{
        boolean bound=rid!=null;
        if(topic!=null)check(!rows(c,"SELECT 1"+JOIN+"WHERE s.id=? AND k.topic=? AND s.starts=?",slot,topic,start).isEmpty(),
                "候选时段已变化，请重新选择");
        var prior=rows(c,"SELECT learner,slot,state,expires,demand FROM peer_booking WHERE id=?",id);
        if(!prior.isEmpty()){
            var p=prior.get(0);
            allow(uid.equals(p.get("learner")));
            check(!bound||rid.equals(p.get("demand")),"原求助已变化，请重新选择");
            check(slot.equals(p.get("slot"))&&("accepted".equals(p.get("state"))||("held".equals(p.get("state"))&&number(p,"expires")>at)),"原预约已变化");
            return;
        }
        var slots=rows(c,"SELECT s.*,k.topic,k.mentor,k.state"+JOIN+"WHERE s.id=?",slot);
        allow(!slots.isEmpty());
        var s=slots.get(0);long starts=number(s,"starts");
        allow(!uid.equals(s.get("mentor")));
        check(number(s,"closed")==0&&starts>at&&"approved".equals(s.get("state")),"时段已关闭");
        var d=rows(c,"SELECT id FROM study_request WHERE student=? AND active_key IS NOT NULL AND channel='peer' AND topic=? AND expires>?",uid,s.get("topic"),starts);
        allow(!d.isEmpty());
        Object demand=d.get(0).get("id");
        check(!bound||rid.equals(demand),"原求助已变化，请重新选择");
        check(rows(c,"SELECT b.id"+SESSION+"WHERE b.demand=? AND s.starts>? AND "+LIVE,demand,at-LENGTH,at).isEmpty(),"此求助已有预约");
        check(!rows(c,"SELECT 1"+JOIN+"WHERE s.id=? AND "+MENTOR_FREE,slot,at).isEmpty(),"讲解时段已变化，请重新选择");
        noConflict(c,uid,starts,at);
        check(rows(c,"SELECT b.id FROM peer_booking b WHERE b.slot=? AND "+LIVE,slot,at).size()<number(s,"capacity"),"最后一个名额已被预留");
        change(c,"INSERT INTO peer_booking VALUES(?,?,?,?,'held',?,?)",id,slot,uid,demand,Math.min(at+120,starts),at);
    }
    public static boolean coversStart(Connection c,Object demand,String uid,Object topic,long starts)throws Exception{
        return !rows(c,"SELECT id FROM study_request WHERE id=? AND student=? AND channel='peer' AND topic=?"
                +" AND active_key IS NOT NULL AND expires>?",demand,uid,topic,starts).isEmpty();
    }
    private static void respond(Connection c,HttpServletRequest r,String uid,String id,String op,long at)throws Exception{
        fields(r,"action","id");
        var found=rows(c,"SELECT b.*,s.starts,s.capacity,s.closed,k.mentor,k.topic,k.state AS verified"+SESSION+"WHERE b.id=?",id);
        allow(!found.isEmpty());
        var p=found.get(0);
        boolean cancel=op.equals("cancel");
        allow(uid.equals(p.get("learner"))||(cancel&&uid.equals(p.get("mentor"))));
        long starts=number(p,"starts");
        String state=status(p.get("state").toString(),starts,number(p,"expires"),at);
        String target=cancel?"cancelled":op.equals("accept")?"accepted":"declined";
        if(target.equals(state))return;
        check((cancel?"accepted":"held").equals(state)&&number(p,"closed")==0&&"approved".equals(p.get("verified")),"预约已变化，请刷新");
        if(op.equals("accept")){
            check(rows(c,"SELECT b.id FROM peer_booking b WHERE b.slot=? AND b.id<>? AND "+LIVE,
                    p.get("slot"),id,at).size()<number(p,"capacity"),"名额已变化，请刷新");
            check(coversStart(c,p.get("demand"),uid,p.get("topic"),starts),"求助已失效");
            for(Object person:List.of(uid,p.get("mentor"))){
                check(rows(c,"SELECT e.id FROM tickets t JOIN events e ON e.id=t.event_id WHERE t.student=? AND e.phase='live' AND e.starts<? AND e.ends>? AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))",person,starts+LENGTH,starts,at).isEmpty(),"双方日程已变化");
            }
        }
        change(c,"UPDATE peer_booking SET state=? WHERE id=?",target,id);
    }
}

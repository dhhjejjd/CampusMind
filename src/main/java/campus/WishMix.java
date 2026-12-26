package campus;

import campus.access.Identity;
import campus.study.PeerStudy;
import campus.study.StudyInput;
import campus.study.StudyMatch;
import campus.venue.VenueDirectory;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.*;
import static campus.booking.Workflow.conflict;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** Compare alternatives on one locked proposal. No booking, invitation, or ticket may be created here. */
public final class WishMix {
    private WishMix(){}
    private static String topic(Map<String,Object> w) {
        // A category may rule out remote study, but only the published title can establish a topic.
        return StudyMatch.requiresPresence(Objects.toString(w.get("kind"),""))
                ? "" : StudyMatch.peerTopic(Objects.toString(w.get("title"),""));
    }
    private static boolean eligible(Connection c,Object id,String uid)throws Exception{
        return !rows(c,"SELECT 1 FROM wish_vote WHERE wish_id=? AND student=? AND slot_no=2 AND answer='yes'",id,uid).isEmpty();
    }
    private static Map<String,Object> decision(Connection c,Object id,String uid)throws Exception{
        var found=rows(c,"SELECT revision,willing FROM wish_online WHERE wish_id=? AND student=?",id,uid);
        return found.isEmpty()?Map.of("revision",0L,"willing",0):found.get(0);
    }
    // One revision on wish_online covers both routes. wish_short contains only active, independent grants.
    private static boolean independent(Connection c,Map<String,Object> w,String uid,String topic)throws Exception{
        return !rows(c,"SELECT 1 FROM wish_short WHERE wish_id=? AND student=? AND topic=? AND starts=?",
                w.get("id"),uid,topic,number(w,"slot_b")).isEmpty();
    }
    public static void describe(Connection c,Map<String,Object> w,Identity.User u)throws Exception{
        if(w.get("event_id")!=null||number(w,"closed")!=0||number(w,"slot_b")<=now())return;
        String topic=topic(w);if(topic.isEmpty())return;
        w.put("mixTopic",topic);
        if(!u.role().equals("student")||!u.uid().equals(u.effective()))return;
        var d=decision(c,w.get("id"),u.uid());
        boolean allowed=eligible(c,w.get("id"),u.uid());
        w.put("mixEligible",allowed);
        w.put("mixOnline",allowed&&number(d,"willing")==1);
        w.put("mixVersion",number(d,"revision"));
        w.put("shortOnline",independent(c,w,u.uid(),topic));
    }
    // Changing B to no/maybe must also invalidate a late opt-in from a previous ballot.
    public static void reset(Connection c,String id,String uid)throws Exception{
        if(number(decision(c,id,uid),"revision")!=0)change(c,"UPDATE wish_online SET willing=0,revision=revision+1 WHERE wish_id=? AND student=?",id,uid);
        else
            change(c,"INSERT INTO wish_online VALUES(?,?,0,1)",id,uid);
    }
    // Called after the vote while its proposal is locked. A retry or another yes cannot reset seniority.
    public static void track(Connection c,String id,String uid)throws Exception{
        if(rows(c,"SELECT 1 FROM wish_vote WHERE wish_id=? AND student=? AND answer='yes'",id,uid).isEmpty())
            change(c,"DELETE FROM wish_wait WHERE wish_id=? AND student=?",id,uid);
        else if(rows(c,"SELECT 1 FROM wish_wait WHERE wish_id=? AND student=?",id,uid).isEmpty())
            change(c,"INSERT INTO wish_wait VALUES(?,?,?)",id,uid,PeerStudy.serverTime(c));
    }
    public static void act(Connection c,HttpServletRequest r,Identity.User u,Map<String,Object> w,
                    Map<String,Object> out,String action)throws Exception{
        boolean separate="short".equals(action);
        boolean request="shortRequest".equals(action), hold="shortHold".equals(action);
        boolean check="shortPreview".equals(action)||request||hold;
        boolean student="online".equals(action)||separate||check;
        allow(u.uid().equals(u.effective())&&r.getHeader("X-Campus-Grant")==null&&u.scope().isEmpty()
                && (student?u.role().equals("student"):u.role().equals("club")&&u.uid().equals(w.get("owner"))));
        require(r.getQueryString()==null,"请在提案中重新操作");
        String topic=topic(w);
        require(!topic.isEmpty(),"此提案不适合短讲");
        if(!student||check)scheduleLock(c);
        if(student)rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",u.uid());
        allow(u.equals(Identity.identify(c,r)));
        long at=PeerStudy.serverTime(c);
        if(w.get("event_id")!=null||number(w,"slot_b")<=at)throw new WishPlanning.Changed("提案已变更，请刷新");
        Object id=w.get("id");
        if(check){
            if(request){
                StudyInput.fields(r,"id","action","revision","topic","starts","operation","consent");
                require("1".equals(r.getParameter("consent")),"请确认求助用途");
            }else if(hold)StudyInput.fields(r,"id","action","revision","topic","starts","operation","rid","slot");
            else StudyInput.fields(r,"id","action","revision","topic","starts");
            long starts=number(w,"slot_b");
            var prior=decision(c,id,u.uid());
            if(!topic.equals(r.getParameter("topic"))||!Long.toString(starts).equals(r.getParameter("starts"))
                    ||!Long.toString(number(prior,"revision")).equals(r.getParameter("revision")))
                throw new WishPlanning.Changed("意向或时段已变化，请刷新");
            allow(independent(c,w,u.uid(),topic)||(number(prior,"willing")==1&&eligible(c,id,u.uid())));
            // Neither disclose a mentor's identity nor return per-offer data before a separate peer request.
            String status=preview(c,id,u.uid(),topic,starts,at);
            if(!request&&!hold){out.put("status",status);return;}
            // Serialize a guided write with revocation and changes to the schedule. The ordinary
            // services still work independently, including confirmation of a hold after withdrawal.
            String operation=StudyInput.uuid(r,"operation");
            if(!"open".equals(status)){
                // The student's own successful hold makes a later preview "committed".
                if(!hold||!PeerStudy.sameBooking(c,u.uid(),operation,at,StudyInput.uuid(r,"rid"),
                        StudyInput.uuid(r,"slot"),topic,starts))throw new WishPlanning.Changed("该时段的预约条件已变化");
                out.put("operation",operation);
                return;
            }
            if(request){
                var registration=StudyHelp.register(c,u.uid(),operation,topic,"peer",at);
                if(number(registration.row(),"expires")<=starts)throw new WishPlanning.Changed("原求助无法覆盖开讲时刻");
                if(registration.created())Identity.audit(c,r,u,"study.request",operation,"ok","已登记");
            }else{
                PeerStudy.hold(c,u.uid(),operation,at,StudyInput.uuid(r,"rid"),StudyInput.uuid(r,"slot"),topic,starts);
                Identity.audit(c,r,u,"peer.hold",operation,"ok","互助办理");
            }
            out.put("operation",operation);
            return;
        }
        if(student){
            if(separate)StudyInput.fields(r,"id","action","answer","revision","topic","starts","consent");
            else StudyInput.fields(r,"id","action","answer","revision");
            String answer=field(r,"answer",3);
            require(Set.of("yes","no").contains(answer),"请选择是否接受短讲");
            boolean yes=answer.equals("yes");
            var legacy=decision(c,id,u.uid());
            long rev=number(legacy,"revision");
            if(!Long.toString(rev).equals(r.getParameter("revision")))throw new WishPlanning.Changed("意愿已更新，请重新查看");
            boolean active=independent(c,w,u.uid(),topic);
            if(separate){
                require((yes?"1":"0").equals(r.getParameter("consent")),"请核对是否同意计入短讲预演");
                long starts=number(w,"slot_b");
                if(!topic.equals(r.getParameter("topic"))||!Long.toString(starts).equals(r.getParameter("starts")))
                    throw new WishPlanning.Changed("主题或时段已变化，请重新查看");
                if(active==yes||number(legacy,"willing")==1)
                    throw new WishPlanning.Changed("意向已变化，请重新查看");
                if(yes)require(at<number(w,"cutoff"),"意向征集已结束");
                // Neither a ballot nor a reservation. Deleting a grant still advances the shared revision.
                reset(c,id.toString(),u.uid());
                change(c,"DELETE FROM wish_short WHERE wish_id=? AND student=?",id,u.uid());
                if(yes)change(c,"INSERT INTO wish_short(wish_id,student,topic,starts,since_at) VALUES(?,?,?,?,?)",
                        id,u.uid(),topic,starts,at);
                out.put("mixVersion",rev+1);out.put("shortOnline",yes);
                return;
            }
            if(active)throw new WishPlanning.Changed("已单独登记短讲意向，请从原入口撤回");
            require(!yes||eligible(c,id,u.uid()),"请先确认第二个时段有空");
            if(rev==0)change(c,"INSERT INTO wish_online VALUES(?,?,?,1)",id,u.uid(),yes?1:0);
            else change(c,"UPDATE wish_online SET willing=?,revision=revision+1 WHERE wish_id=? AND student=?",yes?1:0,id,u.uid());
            out.put("mixVersion",rev+1);out.put("mixOnline",yes);
        }else{
            String prior=r.getParameter("snapshot");
            boolean confirmed=r.getParameter("sameGoal")!=null;
            List<String> names=new ArrayList<>(List.of("id","action","place"));
            if(prior!=null)names.add("snapshot");
            if(confirmed)names.addAll(List.of("sameGoal","topic","slotA","starts"));
            StudyInput.fields(r,names.toArray(String[]::new));
            if(confirmed){
                require("1".equals(r.getParameter("sameGoal")),"请先核对同一答疑目标");
                if(!topic.equals(r.getParameter("topic"))
                        ||!Long.toString(number(w,"slot_a")).equals(r.getParameter("slotA"))
                        ||!Long.toString(number(w,"slot_b")).equals(r.getParameter("starts")))
                    throw new WishPlanning.Changed("答疑目标或时段已变化，请重新预演");
            }
            var result=compare(c,w,field(r,"place",120),topic,at,prior,confirmed);
            out.put("mix",result);
        }
    }
    public static String preview(Connection c,Object id,String uid,String topic,long starts,long at)throws Exception{
        if(starts<=at)throw new WishPlanning.Changed("时段已开始");
        if(starts>=at+7*86400)return "later";
        if(committed(c,id,topic,at).contains(uid))return "committed";
        if(busy(c,id,starts,PeerStudy.LENGTH,at,"").contains(uid))return "busy";
        return PeerStudy.hasSupply(c,uid,topic,starts,at)?"open":"waiting";
    }
    private static boolean open(Connection c,String place,long start,long at)throws Exception{
        if(start<=at)return false;
        try{conflict(c,0,place,start,start+3600);return true;}
        catch(IllegalArgumentException busy){return false;}
    }
    // Restrict conflict checks to actual participants, including those with no full-hour ballot.
    private static final String PARTICIPANTS="""
            SELECT DISTINCT v.student FROM (
              SELECT student FROM wish_vote WHERE wish_id=? AND answer='yes'
              UNION SELECT s.student FROM wish_short s JOIN campus_wish w ON w.id=s.wish_id
                WHERE s.wish_id=? AND s.starts=w.slot_b
            ) v WHERE (
            """;
    public static Set<String> busy(Connection c,Object id,long start,long length,long at,String place)throws Exception{
        var blocked=new HashSet<String>();
        for(var row:rows(c,PARTICIPANTS+"""
              EXISTS(SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id
                WHERE t.student=v.student AND e.phase='live' AND ((e.starts<? AND e.ends>?)
                  OR (?<>'' AND e.place<>? AND (e.starts=? OR e.ends=?)))
                AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))) OR
              EXISTS(SELECT 1 FROM peer_booking p JOIN peer_slot s ON p.slot=s.id
                WHERE p.learner=v.student AND s.starts<? AND s.starts>?
                AND (p.state='accepted' OR (p.state='held' AND p.expires>?))) OR
              EXISTS(SELECT 1 FROM peer_slot s JOIN peer_skill k ON k.id=s.skill
                WHERE k.mentor=v.student AND s.closed=0 AND s.starts<? AND s.starts>?))
            """,id,id,start+length,start,place,place,start+length,start,at,start+length,start-900,at,start+length,start-900))
            blocked.add(row.get("student").toString());
        return blocked;
    }
    // A confirmed or unexpired same-topic seat is not an additional beneficiary, even at a different hour.
    public static Set<String> committed(Connection c,Object id,String topic,long at)throws Exception{
        var fixed=new HashSet<String>();
        for(var row:rows(c,PARTICIPANTS+"""
              EXISTS(SELECT 1 FROM peer_booking p JOIN peer_slot s ON p.slot=s.id JOIN peer_skill k ON k.id=s.skill
                WHERE p.learner=v.student AND k.topic=? AND s.starts>? AND
                (p.state='accepted' OR (p.state='held' AND p.expires>?))) OR
              EXISTS(SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id JOIN demand_class d ON e.id=d.event_id
                WHERE t.student=v.student AND d.topic=? AND e.phase='live' AND e.ends>? AND
                (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))))
            """,id,id,topic,at-PeerStudy.LENGTH,at,topic,at,at))
            fixed.add(row.get("student").toString());
        return fixed;
    }
    // Consent and availability are independent. A 15-minute opening alone can give mask 4 or 5.
    public static boolean mayDescribe(List<Map<String,Object>> votes,Set<String> fixed,int peerSeats){
        if(peerSeats<2)return false;
        int optedIn=0,others=0;
        for(var voter:votes){
            if(fixed.contains(voter.get("student"))||number(voter,"second_ok")!=1)continue;
            if(number(voter,"willing")==1)optedIn++;
            else others++;
        }
        return optedIn>=5&&others>=5;
    }
    private static List<Map<String,Object>> offers(Connection c,Object id,String topic,long b,long at)throws Exception{
        // At most one independent helper. Do not count their own vote, a cancelled offer or a reserved seat twice.
        return rows(c,"""
            SELECT s.id,k.mentor,s.capacity-(SELECT COUNT(*) FROM peer_booking p WHERE p.slot=s.id
              AND (p.state='accepted' OR (p.state='held' AND p.expires>?))) AS available
            FROM peer_slot s JOIN peer_skill k ON k.id=s.skill JOIN identities i ON i.uid=k.mentor
            WHERE s.starts=? AND s.closed=0 AND k.topic=? AND k.state='approved' AND i.status='active'
              AND i.base_role='student' AND NOT EXISTS(SELECT 1 FROM wish_vote v
                WHERE v.wish_id=? AND v.student=k.mentor AND v.answer='yes')
              AND NOT EXISTS(SELECT 1 FROM wish_short ws WHERE ws.wish_id=? AND ws.student=k.mentor
                AND ws.starts=s.starts AND ws.topic=k.topic)
              AND
            """+PeerStudy.MENTOR_FREE+" ORDER BY available DESC,s.id LIMIT 1",at,b,topic,id,id,at);
    }
    // Counts are for the isolated teaching fixture only. Its allowlist is configured
    // at launch, never taken from request fields, proposal titles or login prefixes.
    private static boolean synthetic(Connection c,Map<String,Object> w,List<Map<String,Object>> votes,
                                     List<Map<String,Object>> offers)throws Exception{
        if(!LOCAL||!"1".equals(System.getenv("CAMPUS_MIX_DEMO"))
                ||!"H2".equals(c.getMetaData().getDatabaseProductName()))return false;
        String roster=System.getenv("CAMPUS_MIX_FIXTURE");
        if(roster==null||roster.isBlank())return false;
        Set<String> synthetic=new HashSet<>(Arrays.asList(roster.split(",")));
        return synthetic.contains(w.get("author"))&&synthetic.contains(w.get("owner"))
                &&votes.stream().allMatch(v->synthetic.contains(v.get("student")))
                &&offers.stream().allMatch(o->synthetic.contains(o.get("mentor")));
    }
    private static int capacity(List<Map<String,Object>> offers) {
        return offers.isEmpty()?0:Math.max(0,(int)number(offers.get(0),"available"));
    }
    private static Map<String,Object> compare(Connection c,Map<String,Object> w,String place,String topic,
                                              long at,String prior,boolean confirmed)throws Exception{
        Object id=w.get("id");
        int min=(int)number(w,"minimum_count"),max=(int)number(w,"maximum_count");
        VenueDirectory.validateCapacity(c,place,max);
        long a=number(w,"slot_a"),b=number(w,"slot_b");
        boolean first=open(c,place,a,at), second=open(c,place,b,at), overlap=Math.abs(a-b)<3600;
        var votes=rows(c,"""
            SELECT v.student,MAX(CASE WHEN v.slot_no=1 THEN 1 ELSE 0 END) AS first_ok,
             MAX(CASE WHEN v.slot_no=2 THEN 1 ELSE 0 END) AS second_ok,
             MAX(CASE WHEN v.slot_no=3 OR (v.slot_no=2 AND o.willing=1) THEN 1 ELSE 0 END) AS willing,
             MAX(COALESCE(o.revision,0)) AS rev,MIN(COALESCE(v.short_since,q.since_at)) AS since_at
             FROM (
                SELECT wish_id,student,slot_no,NULL AS short_since FROM wish_vote WHERE wish_id=? AND answer='yes'
                UNION ALL
                SELECT wish_id,student,3 AS slot_no,since_at FROM wish_short WHERE wish_id=? AND starts=? AND topic=?
             ) v JOIN identities i ON i.uid=v.student AND i.base_role='student' AND i.status='active'
             LEFT JOIN wish_online o ON o.wish_id=v.wish_id AND o.student=v.student
             LEFT JOIN wish_wait q ON q.wish_id=v.wish_id AND q.student=v.student
             GROUP BY v.student ORDER BY v.student
            """,id,id,b,topic);
        var occupiedA=busy(c,id,a,3600,at,place);var occupiedB=busy(c,id,b,3600,at,place);var occupiedShort=busy(c,id,b,900,at,"");
        var fixed=committed(c,id,topic,at);
        var voters=new ArrayList<WishBudget.Voter>();
        int[] counts=new int[8];long versions=0;
        for(var v:votes){
            var who=v.get("student");
            int mask=number(v,"first_ok")==1&&!occupiedA.contains(who)?1:0;
            if(number(v,"second_ok")==1&&!occupiedB.contains(who))mask|=2;
            if(number(v,"willing")==1&&!occupiedShort.contains(who))mask|=4;
            boolean protectedSeat=fixed.contains(who);
            long since=v.get("since_at")==null?Long.MAX_VALUE:number(v,"since_at");
            voters.add(new WishBudget.Voter(mask,since,protectedSeat));
            counts[protectedSeat?0:mask]++;versions+=number(v,"rev");
        }
        var offers=offers(c,id,topic,b,at);
        int peer=capacity(offers);
        int ca=first?max:0;
        var comparison=WishBudget.compare(voters,min,max,first,second,peer,overlap,a,b);
        var base=comparison.baseline();
        var budget=comparison.equalBudget();
        var without=MixPlanner.solve(counts,min,ca,0,0,overlap);
        var plus=MixPlanner.solve(counts,min,ca,0,peer,overlap);
        boolean demo=synthetic(c,w,votes,offers);
        Map<String,Object> result=new LinkedHashMap<>();
        result.put("demo",demo);result.put("aOpen",first);result.put("bOpen",second);result.put("overlap",overlap);
        String summary="按原授课预算预演，保留已有安排。短讲需本人另行预约。";
        if(demo||mayDescribe(votes,fixed,plus.peer()))
            summary=budget.gain()>0?"同等授课预算下可用短讲补充名额，仍需本人预约。":"同等授课预算下未增加覆盖，保留已有安排。";
        result.put("summary",summary);
        result.put("snapshot","");
        if(demo){
            result.put("unique",votes.size());result.put("baseline",base);result.put("withoutB",without);result.put("withPeer",plus);
            result.put("equalBudget",budget);
            result.put("outage",WishBudget.outage(voters,min,max,first,peer,a,b));
            result.put("snapshot",Identity.sha(json.writeValueAsString(List.of("mix-v3",id,w.get("owner"),place,a,b,min,max,
                    first,second,counts,versions,offers,base,without,plus,voters,budget))));
        }
        if((prior!=null&&(prior.isBlank()||!prior.equals(result.get("snapshot"))))
                ||(confirmed&&(!second||(demo&&prior==null))))
            throw new WishPlanning.Changed("场地、时段或意愿已变化，请重新预演");
        if(confirmed){
            // Confirmation applies only to this preview. Existing reservations are immutable.
            var report=WishChange.solve(voters,base,min,max,first,overlap,peer,null,100_000_000L).report();
            if(demo)result.put("change",report);
            else {
                // No new headcount, history, timing, or assignment fields in a real proposal.
                String note="已重新核对。请优先保留现有安排，个别情况另行确认。";
                if(mayDescribe(votes,fixed,plus.peer())){
                    if(report.extended().plan().covered()>report.remaining().plan().covered())
                        note="加开短讲可能扩大覆盖。请先核对额外教学时间并另行审批。";
                    else note="增加短讲未扩大覆盖。请先核对原有安排和其他时段。";
                }
                result.put("changeNote",note);
            }
        }
        return result;
    }
}

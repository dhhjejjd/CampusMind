package campus;

import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.*;

/** Compare alternatives on one locked proposal. No booking, invitation, or ticket may be created here. */
final class WishMix {
    private WishMix(){}
    private static String topic(Map<String,Object> w) {
        String title=w.get("title").toString();
        if(title.matches(".*(整场|整节|上机|实操|实训|实习|实验课|考试|比赛|考核).*"))return "";
        for(String key:StudyHelp.TOPICS)if(!StudyMatch.reason(key,title).isEmpty())return key;
        return "";
    }
    private static boolean eligible(Connection c,Object id,String uid)throws Exception{
        return !rows(c,"SELECT 1 FROM wish_vote WHERE wish_id=? AND student=? AND slot_no=2 AND answer='yes'",id,uid).isEmpty();
    }
    private static Map<String,Object> decision(Connection c,Object id,String uid)throws Exception{
        var found=rows(c,"SELECT revision,willing FROM wish_online WHERE wish_id=? AND student=?",id,uid);
        return found.isEmpty()?Map.of("revision",0L,"willing",0):found.get(0);
    }
    static void describe(Connection c,Map<String,Object> w,Identity.User u)throws Exception{
        if(w.get("event_id")!=null||number(w,"closed")!=0||number(w,"slot_b")<=now())return;
        String topic=topic(w);if(topic.isEmpty())return;
        w.put("mixTopic",topic);
        if(!u.role().equals("student")||!u.uid().equals(u.effective()))return;
        var d=decision(c,w.get("id"),u.uid());
        boolean allowed=eligible(c,w.get("id"),u.uid());
        w.put("mixEligible",allowed);
        w.put("mixOnline",allowed&&number(d,"willing")==1);
        w.put("mixVersion",number(d,"revision"));
    }
    // Changing B to no/maybe must also invalidate a late opt-in from a previous ballot.
    static void reset(Connection c,String id,String uid)throws Exception{
        if(number(decision(c,id,uid),"revision")!=0)change(c,"UPDATE wish_online SET willing=0,revision=revision+1 WHERE wish_id=? AND student=?",id,uid);
        else
            change(c,"INSERT INTO wish_online VALUES(?,?,0,1)",id,uid);
    }
    // Called after the vote while its proposal is locked. A retry or another yes cannot reset seniority.
    static void track(Connection c,String id,String uid)throws Exception{
        if(rows(c,"SELECT 1 FROM wish_vote WHERE wish_id=? AND student=? AND answer='yes'",id,uid).isEmpty())
            change(c,"DELETE FROM wish_wait WHERE wish_id=? AND student=?",id,uid);
        else if(rows(c,"SELECT 1 FROM wish_wait WHERE wish_id=? AND student=?",id,uid).isEmpty())
            change(c,"INSERT INTO wish_wait VALUES(?,?,?)",id,uid,PeerStudy.serverTime(c));
    }
    static void act(Connection c,HttpServletRequest r,Identity.User u,Map<String,Object> w,
                    Map<String,Object> out,String action)throws Exception{
        boolean student="online".equals(action);
        allow(u.uid().equals(u.effective())&&r.getHeader("X-Campus-Grant")==null&&u.scope().isEmpty()
                && (student?u.role().equals("student"):u.role().equals("club")&&u.uid().equals(w.get("owner"))));
        require(r.getQueryString()==null,"请在提案中重新操作");
        String topic=topic(w);
        require(!topic.isEmpty(),"此提案不适合短讲");
        if(!student)scheduleLock(c);
        allow(u.equals(Identity.identify(c,r)));
        long at=PeerStudy.serverTime(c);
        if(w.get("event_id")!=null||number(w,"slot_b")<=at)throw new WishPlanning.Changed("提案已变更，请刷新");
        Object id=w.get("id");
        if(student){
            StudyHelp.fields(r,"id","action","answer","revision");
            String answer=field(r,"answer",3);
            require(Set.of("yes","no").contains(answer),"请选择是否接受短讲");
            boolean yes=answer.equals("yes");
            long rev=number(decision(c,id,u.uid()),"revision");
            if(!Long.toString(rev).equals(r.getParameter("revision")))throw new WishPlanning.Changed("意愿已更新，请重新查看");
            require(!yes||eligible(c,id,u.uid()),"请先确认第二个时段有空");
            if(rev==0)change(c,"INSERT INTO wish_online VALUES(?,?,?,1)",id,u.uid(),yes?1:0);
            else change(c,"UPDATE wish_online SET willing=?,revision=revision+1 WHERE wish_id=? AND student=?",yes?1:0,id,u.uid());
            out.put("mixVersion",rev+1);out.put("mixOnline",yes);
        }else{
            String prior=r.getParameter("snapshot");
            if(prior==null)StudyHelp.fields(r,"id","action","place");
            else StudyHelp.fields(r,"id","action","place","snapshot");
            var result=compare(c,w,field(r,"place",120),topic,at);
            if(prior!=null && (prior.isBlank()||!prior.equals(result.get("snapshot"))))
                throw new WishPlanning.Changed("场地、时段或意愿已变化，请重新预演");
            out.put("mix",result);
        }
    }
    private static boolean open(Connection c,String place,long start,long at)throws Exception{
        if(start<=at)return false;
        try{conflict(c,0,place,start,start+3600);return true;}
        catch(IllegalArgumentException busy){return false;}
    }
    // Restrict reads to this proposal's voters. Private calendars and learning requests are never imported.
    static Set<String> busy(Connection c,Object id,long start,long length,long at,String place)throws Exception{
        var blocked=new HashSet<String>();
        for(var row:rows(c,"""
            SELECT DISTINCT v.student FROM wish_vote v WHERE v.wish_id=? AND v.answer='yes' AND (
              EXISTS(SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id
                WHERE t.student=v.student AND e.phase='live' AND ((e.starts<? AND e.ends>?)
                  OR (?<>'' AND e.place<>? AND (e.starts=? OR e.ends=?)))
                AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))) OR
              EXISTS(SELECT 1 FROM peer_booking p JOIN peer_slot s ON p.slot=s.id
                WHERE p.learner=v.student AND s.starts<? AND s.starts>?
                AND (p.state='accepted' OR (p.state='held' AND p.expires>?))) OR
              EXISTS(SELECT 1 FROM peer_slot s JOIN peer_skill k ON k.id=s.skill
                WHERE k.mentor=v.student AND s.closed=0 AND s.starts<? AND s.starts>?))
            """,id,start+length,start,place,place,start+length,start,at,start+length,start-900,at,start+length,start-900))
            blocked.add(row.get("student").toString());
        return blocked;
    }
    // A confirmed or unexpired same-topic seat is not an additional beneficiary, even at a different hour.
    static Set<String> committed(Connection c,Object id,String topic,long at)throws Exception{
        var fixed=new HashSet<String>();
        for(var row:rows(c,"""
            SELECT DISTINCT v.student FROM wish_vote v WHERE v.wish_id=? AND v.answer='yes' AND (
              EXISTS(SELECT 1 FROM peer_booking p JOIN peer_slot s ON p.slot=s.id JOIN peer_skill k ON k.id=s.skill
                WHERE p.learner=v.student AND k.topic=? AND s.starts>? AND
                (p.state='accepted' OR (p.state='held' AND p.expires>?))) OR
              EXISTS(SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id JOIN demand_class d ON e.id=d.event_id
                WHERE t.student=v.student AND d.topic=? AND e.phase='live' AND e.ends>? AND
                (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))))
            """,id,topic,at-PeerStudy.LENGTH,at,topic,at,at))
            fixed.add(row.get("student").toString());
        return fixed;
    }
    // Consent and availability are independent. A 15-minute opening alone can give mask 4 or 5.
    static boolean mayDescribe(List<Map<String,Object>> votes,Set<String> fixed,int peerSeats){
        if(peerSeats<2)return false;
        int optedIn=0,others=0;
        for(var voter:votes){
            if(fixed.contains(voter.get("student"))||number(voter,"second_ok")!=1)continue;
            if(number(voter,"willing")==1)optedIn++;
            else others++;
        }
        return optedIn>=5&&others>=5;
    }
    private static Map<String,Object> compare(Connection c,Map<String,Object> w,String place,String topic,long at)throws Exception{
        Object id=w.get("id");
        int min=(int)number(w,"minimum_count"),max=(int)number(w,"maximum_count");
        VenueDirectory.validateCapacity(c,place,max);
        long a=number(w,"slot_a"),b=number(w,"slot_b");
        boolean first=open(c,place,a,at), second=open(c,place,b,at), overlap=Math.abs(a-b)<3600;
        var votes=rows(c,"""
            SELECT v.student,MAX(CASE WHEN v.slot_no=1 THEN 1 ELSE 0 END) AS first_ok,
             MAX(CASE WHEN v.slot_no=2 THEN 1 ELSE 0 END) AS second_ok,
             MAX(COALESCE(o.willing,0)) AS willing,MAX(COALESCE(o.revision,0)) AS rev,MAX(q.since_at) AS since_at
             FROM wish_vote v JOIN identities i ON i.uid=v.student AND i.base_role='student' AND i.status='active'
             LEFT JOIN wish_online o ON o.wish_id=v.wish_id AND o.student=v.student
             LEFT JOIN wish_wait q ON q.wish_id=v.wish_id AND q.student=v.student
             WHERE v.wish_id=? AND v.answer='yes' GROUP BY v.student ORDER BY v.student
            """,id);
        var occupiedA=busy(c,id,a,3600,at,place);var occupiedB=busy(c,id,b,3600,at,place);var occupiedShort=busy(c,id,b,900,at,"");
        var fixed=committed(c,id,topic,at);
        var voters=new ArrayList<WishBudget.Voter>();
        int[] counts=new int[8];long versions=0;
        for(var v:votes){
            var who=v.get("student");
            int mask=number(v,"first_ok")==1&&!occupiedA.contains(who)?1:0;
            if(number(v,"second_ok")==1){
                if(!occupiedB.contains(who))mask|=2;
                if(number(v,"willing")==1&&!occupiedShort.contains(who))mask|=4;
            }
            boolean protectedSeat=fixed.contains(who);
            long since=v.get("since_at")==null?Long.MAX_VALUE:number(v,"since_at");
            voters.add(new WishBudget.Voter(mask,since,protectedSeat));
            counts[protectedSeat?0:mask]++;versions+=number(v,"rev");
        }
        // At most one independent helper. Do not count their own vote, a cancelled offer or a reserved seat twice.
        var offers=rows(c,"""
            SELECT s.id,s.capacity-(SELECT COUNT(*) FROM peer_booking p WHERE p.slot=s.id
              AND (p.state='accepted' OR (p.state='held' AND p.expires>?))) AS available
            FROM peer_slot s JOIN peer_skill k ON k.id=s.skill JOIN identities i ON i.uid=k.mentor
            WHERE s.starts=? AND s.closed=0 AND k.topic=? AND k.state='approved' AND i.status='active'
              AND i.base_role='student' AND NOT EXISTS(SELECT 1 FROM wish_vote v
                WHERE v.wish_id=? AND v.student=k.mentor AND v.answer='yes')
              AND NOT EXISTS(SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id
                WHERE t.student=k.mentor AND e.phase='live' AND e.starts<? AND e.ends>?
                  AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?)))
            ORDER BY available DESC,s.id LIMIT 1
            """,at,b,topic,id,b+900,b,at);
        int peer=offers.isEmpty()?0:Math.max(0,(int)number(offers.get(0),"available"));
        int ca=first?max:0;
        var comparison=WishBudget.compare(voters,min,max,first,second,peer,overlap,a,b);
        var base=comparison.baseline();
        var budget=comparison.equalBudget();
        var without=MixPlanner.solve(counts,min,ca,0,0,overlap);
        var plus=MixPlanner.solve(counts,min,ca,0,peer,overlap);
        boolean demo=LOCAL && "1".equals(System.getenv("CAMPUS_MIX_DEMO")) && c.getMetaData().getDatabaseProductName().equals("H2");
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
        return result;
    }
}

package campus;

import campus.access.Identity;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.*;
import static campus.booking.Workflow.createDraft;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** Aggregate demand only. A vote never creates a ticket or assigns a student to a session. */
public final class WishPlanning {
    private WishPlanning() {}
    public static final class Changed extends RuntimeException {
        Changed(String message) { super(message); }
    }

    public record Suggestion(int unique,int singleA,int singleB,int preferred,int acrossA,int acrossB,
                      int gain,String reason,String snapshot,int flexible,int yesA,int yesB) {}

    public static Suggestion preview(Connection c,Map<String,Object> wish) throws Exception {
        var votes=rows(c,"""
            SELECT COUNT(*) AS participants,COALESCE(SUM(ok_a),0) AS total_a,COALESCE(SUM(ok_b),0) AS total_b
            FROM (SELECT MAX(CASE WHEN slot_no=1 THEN 1 ELSE 0 END) AS ok_a,
                         MAX(CASE WHEN slot_no=2 THEN 1 ELSE 0 END) AS ok_b
                FROM wish_vote WHERE wish_id=? AND answer='yes' AND slot_no IN (1,2) GROUP BY student) v
            """,wish.get("id")).get(0);
        int n=Math.toIntExact(number(votes,"participants"));
        int a=Math.toIntExact(number(votes,"total_a")),b=Math.toIntExact(number(votes,"total_b"));
        int both=a+b-n;
        long first=number(wish,"slot_a"), second=number(wish,"slot_b");
        int low=(int)number(wish,"minimum_count"), high=(int)number(wish,"maximum_count");
        var plan=WishSplit.solve(n-b,n-a,both,low,high,Math.abs(first-second)>=3600);
        // Bind what the organizer reviewed, without serializing identities, calendar details or assignments.
        String digest=Identity.sha(json.writeValueAsString(List.of("split-v1",wish.get("id"),wish.get("owner"),
                wish.get("title"),first,second,low,high,a,b,both,plan)));
        return new Suggestion(plan.unique(),plan.singleA(),plan.singleB(),plan.preferred(),plan.acrossA(),plan.acrossB(),
                plan.gain(),plan.reason(),digest,both,a,b);
    }

    /** Called inside the original wish transaction with its row locked. */
    public static void split(Connection c,HttpServletRequest r,Identity.User user,Map<String,Object> wish,
                      Map<String,Object> result) throws Exception {
        allow("club".equals(user.role()) && user.uid().equals(wish.get("owner")) && user.uid().equals(user.effective())
                && user.scope().isEmpty() && r.getHeader("X-Campus-Grant")==null);
        require(r.getParameterMap().keySet().equals(Set.of("id","action","place","snapshot"))
                && r.getParameterMap().values().stream().allMatch(v->v.length==1),"请重新核对拼场信息");
        String id=wish.get("id").toString(), place=field(r,"place",120), hash=field(r,"snapshot",64);
        require(hash.matches("[0-9a-f]{64}"),"请刷新提案");
        scheduleLock(c);
        allow(user.equals(Identity.identify(c,r)));
        if(wish.get("event_id")!=null) {
            var old=rows(c,"SELECT * FROM wish_split WHERE wish_id=?",id);
            if(old.size()!=1 || !hash.equals(old.get(0).get("snapshot_hash")) || !place.equals(old.get(0).get("selected_place")))
                throw new Changed("提案已有草稿，请刷新查看");
            result.put("event",wish.get("event_id"));
            result.put("secondEvent",old.get(0).get("second_event_id"));
            return;
        }
        var plan=preview(c,wish);
        if(!hash.equals(plan.snapshot())) throw new Changed("投票人数有变化，请刷新后重新核对");
        if(!"split".equals(plan.reason())) throw new Changed("当前不适合开两场，请刷新查看建议");
        long a=number(wish,"slot_a"),b=number(wish,"slot_b");
        if(Math.min(a,b)<=now()) throw new Changed("已有候选时段开始，请核对其他时段");
        String title=wish.get("title").toString();
        Identity.active.set(user);
        int first=createDraft(c,user.uid(),title,place,plan.acrossA(),a,Math.addExact(a,3600),a,0);
        int second=createDraft(c,user.uid(),title,place,plan.acrossB(),b,Math.addExact(b,3600),b,0);
        change(c,"INSERT INTO wish_split(wish_id,second_event_id,snapshot_hash,selected_place) VALUES(?,?,?,?)",
                id,second,hash,place);
        change(c,"UPDATE campus_wish SET event_id=? WHERE id=?",first,id);
        for(int event:List.of(first,second))
            change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'create')",event);
        result.put("event",first);
        result.put("secondEvent",second);
    }
}

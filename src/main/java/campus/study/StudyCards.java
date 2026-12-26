package campus.study;

import campus.access.Identity;
import campus.study.StudyInput.Changed;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import static campus.booking.Workflow.validate;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;
import static campus.study.StudyInput.fields;
import static campus.study.StudyInput.schema;
import static campus.study.StudyInput.student;
import static campus.study.StudyInput.uuid;

/** One opt-in, one summary, one explicitly assigned peer. No access to personal files. */
@RestController
public final class StudyCards {
    @PostMapping("/compat/study-card")
    public void handle(HttpServletRequest r,HttpServletResponse out)throws IOException{
        out.setHeader("Cache-Control","private, no-store");
        r.setCharacterEncoding("UTF-8");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            require(r.getQueryString()==null,"仅支持表单");
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
            var user=student(c,r);
            schema(c,r);
            c.setAutoCommit(false);
            Object result;
            try{
                result=execute(c,r,user);
                c.commit();
            }catch(Exception e){c.rollback();throw e;}
            output(out,result);
        }catch(Changed|java.sql.SQLIntegrityConstraintViolationException e){error(out,409,"分享或材料已变化，请重新查看");}
        catch(SecurityException e){error(out,403,"本次答疑已不可用");}
        catch(IllegalArgumentException e){error(out,400,"请重新核对选项与出处");}
        catch(Exception e){
            log.error("study card {} {}",r.getAttribute("trace"),e.getClass().getSimpleName());
            error(out,500,"暂时无法核对答疑，请刷新");
        }
    }

    private static void error(HttpServletResponse out,int code,String message)throws IOException{
        out.setStatus(code);
        output(out,Map.of("error",message));
    }
    private static void check(boolean ok){if(!ok)throw new Changed("答疑已更新");}
    private static void validate(HttpServletRequest r,String action){
        switch(action){
            case "read" -> fields(r,"action","booking");
            case "share" -> fields(r,"action","booking","rev","key","version","consent");
            case "withdraw" -> fields(r,"action","booking","rev");
            case "adopt","edit","reject" -> fields(r,"action","booking","rev","section","citation");
            case "try" -> fields(r,"action","booking","rev","citation","choice");
            default -> throw new IllegalArgumentException();
        }
    }
    public static boolean current(long now,long starts,long expires){
        return now<expires && now<starts+PeerStudy.LENGTH;
    }
    private static Map<String,Object> latest(Connection c,String booking)throws Exception{
        var found=rows(c,"SELECT * FROM study_card WHERE booking=? ORDER BY seq_no DESC LIMIT 1 FOR UPDATE",booking);
        return found.isEmpty()?Map.of():found.get(0);
    }
    private static String citation(String booking,long rev,CardLesson lesson)throws Exception{
        return Identity.sha(booking+"|"+rev+"|"+lesson.version());
    }

    private static Object execute(Connection c,HttpServletRequest r,Identity.User user)throws Exception{
        String action=field(r,"action",12),booking=uuid(r,"booking"),uid=user.uid();
        validate(r,action);
        // Lock participants in a stable order before the appointment, as learners and peers may act concurrently.
        String pair=" FROM peer_booking b JOIN peer_slot s ON s.id=b.slot JOIN peer_skill k ON k.id=s.skill ";
        var participants=rows(c,"SELECT b.learner,k.mentor"+pair+"WHERE b.id=? AND (b.learner=? OR k.mentor=?)",
            booking,uid,uid);
        allow(!participants.isEmpty());
        var initial=participants.get(0);
        String learner=initial.get("learner").toString(),mentor=initial.get("mentor").toString();
        boolean teaching=uid.equals(mentor);
        allow(!learner.equals(mentor)&&(teaching||uid.equals(learner)));
        var people=rows(c,"SELECT uid FROM identities WHERE uid IN (?,?) AND status='active' AND base_role='student' ORDER BY uid FOR UPDATE",
            learner,mentor);
        allow(user.equals(student(c,r)));
        // Withdrawing cannot depend on the course still being published.
        if(action.equals("withdraw")){
            allow(!teaching);
            allow(!rows(c,"SELECT id FROM peer_booking WHERE id=? AND learner=? FOR UPDATE",booking,uid).isEmpty());
            var row=latest(c,booking);
            check(!row.isEmpty()&&number(row,"seq_no")==param(r,"rev",-1));
            if(row.get("withdrawn_at")==null)change(c,"UPDATE study_card SET withdrawn_at=? WHERE booking=? AND seq_no=?",
                PeerStudy.serverTime(c),booking,row.get("seq_no"));
            return Map.of("state","withdrawn","rev",row.get("seq_no"));
        }
        allow(people.size()==2);
        var found=rows(c,"SELECT b.demand,s.starts,s.skill,k.topic,d.expires"+pair
            +" JOIN study_request d ON d.id=b.demand AND d.student=b.learner AND d.topic=k.topic"
            +" WHERE b.id=? AND b.learner=? AND k.mentor=? AND b.state='accepted' AND s.closed=0 AND k.state='approved'"
            +" AND d.channel='peer' AND d.active_key IS NOT NULL AND d.withdrawn IS NULL FOR UPDATE",
            booking,learner,mentor);
        allow(found.size()==1);
        var link=found.get(0);
        var choices=CardLesson.forTopic(link.get("topic").toString());
        allow(!choices.isEmpty());
        // Do not offer a peer solution after this learner enters independent assessment.
        allow(rows(c,"SELECT id FROM study_probe WHERE student=? AND context_id=? FOR UPDATE",learner,booking).isEmpty());
        var row=latest(c,booking);
        long now=PeerStudy.serverTime(c),ends=number(link,"starts")+PeerStudy.LENGTH,expires=number(link,"expires");
        allow(current(now,number(link,"starts"),expires));
        long rev=row.isEmpty()?0:number(row,"seq_no");
        long expected=param(r,"rev",-1);
        boolean active=!row.isEmpty()&&row.get("withdrawn_at")==null&&row.get("stale_at")==null;
        CardLesson lesson=null;
        if(active){
            for(var item:choices)if(item.key().equals(row.get("concept_key"))&&item.version().equals(row.get("source_hash"))
                &&link.get("demand").equals(row.get("request_id"))&&link.get("skill").equals(row.get("skill_id")))lesson=item;
            if(lesson==null){
                // A read permanently retires an obsolete source, even if an older node later serves a request.
                change(c,"UPDATE study_card SET stale_at=? WHERE booking=? AND seq_no=?",now,booking,rev);
                active=false;
            }
        }
        if(action.equals("share")){
            allow(!teaching);
            require("1".equals(r.getParameter("consent")),"需要同意");
            CardLesson pick=choices.stream().filter(item->item.key().equals(r.getParameter("key"))).findFirst()
                .orElseThrow(IllegalArgumentException::new);
            check(pick.version().equals(r.getParameter("version")));
            if(active)check(expected==rev-1&&lesson==pick);
            else {
                check(expected==rev);
                change(c,"INSERT INTO study_card(booking,seq_no,request_id,skill_id,concept_key,source_hash,shared_at)"
                    +" VALUES(?,?,?,?,?,?,?)",booking,++rev,link.get("demand"),link.get("skill"),pick.key(),pick.version(),now);
                row=latest(c,booking);
                active=true;
                lesson=pick;
            }
        }
        var result=new LinkedHashMap<String,Object>();
        result.put("remaining",Math.min(ends,expires)-now);
        if(!active){
            check(action.equals("read"));
            if(teaching){result.put("state","none");return result;}
            result.put("state",rev==0?"none":row.get("withdrawn_at")==null?"stale":"withdrawn");
            result.put("rev",rev);
            var previews=new ArrayList<Map<String,Object>>();
            for(var item:choices)previews.add(item.preview());
            result.put("previews",previews);
            return result;
        }
        String proof=citation(booking,rev,lesson);
        if(!action.equals("read")&&!action.equals("share")){
            check(expected==rev&&proof.equals(r.getParameter("citation")));
            if(action.equals("try")){
                allow(!teaching);
                check(Set.of("adopt","edit").contains(Objects.toString(row.get("decision"),"")));
                require(r.getParameter("choice").matches("[0-2]"),"选项无效");
                result.put("feedback",lesson.feedback(Integer.parseInt(r.getParameter("choice"))));
            }else{
                allow(teaching);
                check(lesson.section().equals(r.getParameter("section"))&&row.get("viewed_at")!=null);
                if(row.get("decision")==null){
                    check(now>=number(row,"viewed_at"));
                    try(var update=query(c,"UPDATE study_card SET decision=?,decided_at=? WHERE booking=? AND seq_no=?"
                        +" AND decision IS NULL AND stale_at IS NULL AND withdrawn_at IS NULL AND source_hash=?",
                        action,now,booking,rev,lesson.version())){
                        check(update.executeUpdate()==1);
                    }
                    row=latest(c,booking);
                }else check(action.equals(row.get("decision")));
            }
        }
        String state=Objects.toString(row.get("decision"),"pending");
        result.put("rev",rev);
        result.put("state",state);
        if(teaching&&row.get("viewed_at")==null){
            change(c,"UPDATE study_card SET viewed_at=? WHERE booking=? AND seq_no=? AND viewed_at IS NULL",now,booking,rev);
        }
        if(teaching&&!state.equals("pending"))result.put("elapsed",number(row,"decided_at")-number(row,"viewed_at"));
        if(state.equals("reject"))return result;
        result.put("summary",lesson.question());
        if(!teaching&&state.equals("pending"))return result;
        result.put("citation",proof);
        result.put("source",lesson.source());
        result.put("exercise",lesson.problem());
        if(teaching){
            result.put("solution",lesson.exercise().why());
            if(state.equals("pending"))result.put("alternate",lesson.alternate());
        }
        result.put("explanation",state.equals("edit")?lesson.alternate():lesson.first());
        return result;
    }
}

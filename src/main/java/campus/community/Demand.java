package campus.community;

import campus.access.Identity;
import campus.catalog.PublicCatalog;
import campus.study.PeerStudy;
import campus.study.StudyInput.Changed;
import campus.study.StudyMatch;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import static campus.booking.Workflow.createDraft;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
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

/** No individual drill-down. Only expressly shared, unresolved group requests enter the aggregate. */
@RestController
public final class Demand {
    public static final int MIN=5;
    public static String band(long count){
        if(count<MIN)return "";
        if(count>=30)return "30 人以上";
        long low=count/5*5;
        return low+"–"+(low+4)+" 人";
    }
    public static final String COUNTS="""
        SELECT d.topic,COUNT(DISTINCT d.student) AS total
        FROM study_request d JOIN demand_consent a ON a.request_id=d.id
        JOIN identities i ON d.student=i.uid AND i.status='active' AND i.base_role='student'
        WHERE d.active_key IS NOT NULL AND d.withdrawn IS NULL AND d.channel='group'
          AND d.topic<>'other' AND d.expires>?
        GROUP BY d.topic HAVING COUNT(DISTINCT d.student)>=5 ORDER BY d.topic
        """;
    private static Identity.User actor(Connection c,HttpServletRequest r)throws Exception{
        var u=Identity.identify(c,r);
        allow(u.uid().equals(u.effective())&&u.scope().isEmpty()&&r.getHeader("X-Campus-Grant")==null
                && Set.of("student","admin","club").contains(u.role()));
        return u;
    }
    @GetMapping({"/compat/demand", "/api/demand"})
    public void methodNotAllowed(HttpServletResponse out) {
        out.setStatus(HttpServletResponse.SC_METHOD_NOT_ALLOWED);
    }

    @PostMapping({"/compat/demand", "/api/demand"})
    public void handle(HttpServletRequest r,HttpServletResponse out)throws IOException{
        out.setHeader("Cache-Control","private, no-store");
        r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            require(r.getQueryString()==null,"不接受查询参数");
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
            var u=actor(c,r);
            schema(c,r);c.setAutoCommit(false);
            Object result;
            try{
                String op=field(r,"action",16);
                boolean write=!op.equals("read");
                if(write){
                    scheduleLock(c);
                    rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",u.uid());
                    allow(u.equals(actor(c,r)));
                }
                long at=PeerStudy.serverTime(c);
                if("student".equals(u.role()))result=individual(c,r,u,op,at);
                else if(!write){fields(r,"action");result=Map.of("items",overview(c,u,at));}
                else{
                    allow("club".equals(u.role())&&"draft".equals(op));
                    result=draft(c,r,u,at);
                }
                c.commit();
            }catch(Exception ex){c.rollback();throw ex;}
            output(out,result);
        }catch(Changed ex){error(out,409,ex.getMessage());}
        catch(SecurityException ex){error(out,403,"请核对当前身份和有效求助");}
        catch(IllegalArgumentException ex){error(out,400,"请核对授权、人数、时段和场地是否可用");}
        catch(Exception ex){log.error("demand {} {}",r.getAttribute("trace"),ex.getClass().getSimpleName());error(out,500,"暂时无法核对，请刷新进展");}
        finally{Identity.active.remove();}
    }
    private static void error(HttpServletResponse out,int code,String reason)throws IOException{
        out.setStatus(code);output(out,Map.of("error",reason));
    }
    private static List<Map<String,Object>> catalog(Connection c,long at)throws Exception{
        return rows(c,"SELECT e.id,e.title,e.place,e.starts FROM events e WHERE "+PublicCatalog.PUBLISHED+
            " AND e.starts>? AND e.starts<=? AND e.deadline>? ORDER BY e.starts,e.id",at,at+604800,at);
    }
    public static List<Map<String,Object>> matches(List<Map<String,Object>> events,String topic){
        var result=new ArrayList<Map<String,Object>>();
        for(var e:events){
            String reason=StudyMatch.reason(topic,e.get("title").toString());
            if(reason.isBlank())continue;
            var copy=new LinkedHashMap<>(e);
            copy.put("reason",reason);result.add(copy);
            if(result.size()==5)break;
        }
        return result;
    }
    private static Object individual(Connection c,HttpServletRequest r,Identity.User u,String op,long at)throws Exception{
        allow(Set.of("read","optin","optout","solve").contains(op));
        if(op.equals("optin")){
            fields(r,"action","rid","consent");require("1".equals(r.getParameter("consent")),"未授权");
        }else fields(r,"action","rid");
        String rid=uuid(r,"rid");
        var list=rows(c,"SELECT topic FROM study_request WHERE id=? AND student=? AND channel='group' AND active_key IS NOT NULL AND expires>?",rid,u.uid(),at);
        allow(!list.isEmpty());
        String topic=list.get(0).get("topic").toString();
        boolean shared=!rows(c,"SELECT request_id FROM demand_consent WHERE request_id=?",rid).isEmpty();
        boolean solved=op.equals("solve");
        if(op.equals("optin")){
            require(TOPICS.contains(topic)&&!topic.equals("other"),"需要具体疑点");
            if(!shared)change(c,"INSERT INTO demand_consent VALUES(?,?)",rid,at);
            shared=true;
        }
        if(solved||op.equals("optout")){
            change(c,"DELETE FROM demand_consent WHERE request_id=?",rid);
            shared=false;
            if(solved)change(c,"UPDATE study_request SET withdrawn=?,active_key=NULL WHERE id=?",at,rid);
        }
        if(!op.equals("read"))Identity.audit(c,r,u,"demand."+op,rid,"ok","已更新小班意向");
        return Map.of("rid",rid,"topic",topic,"shared",shared,"solved",solved,"events",solved?List.of():matches(catalog(c,at),topic));
    }
    private static List<Map<String,Object>> overview(Connection c,Identity.User u,long at)throws Exception{
        var result=new ArrayList<Map<String,Object>>();
        var catalog=catalog(c,at);
        for(var row:rows(c,COUNTS,at)){
            String topic=row.get("topic").toString();
            if(!TOPICS.contains(topic))continue;
            var item=new LinkedHashMap<String,Object>();
            String band=band(number(row,"total"));
            var found=matches(catalog,topic);
            var held=rows(c,"SELECT e.id,e.owner FROM demand_class a JOIN events e ON e.id=a.event_id WHERE a.topic=? AND e.phase IN ('draft','pending','rejected') AND e.starts>? ORDER BY a.created DESC LIMIT 1",topic,at);
            if(!held.isEmpty()&&u.uid().equals(held.get(0).get("owner")))item.put("draft",held.get(0).get("id"));
            item.put("topic",topic);item.put("title",StudyMatch.title(topic));item.put("band",band);
            item.put("events",found);item.put("blocked",!held.isEmpty());
            // Never include the exact count, individual ids, or a digest of them in the response.
            item.put("snapshot",Identity.sha(json.writeValueAsString(List.of("daily-v1",u.uid(),(at+28800)/86400,item))));
            result.add(item);
        }
        return result;
    }
    private static Object draft(Connection c,HttpServletRequest r,Identity.User u,long at)throws Exception{
        fields(r,"action","topic","snapshot","starts","capacity","place");
        String topic=field(r,"topic",32),snapshot=field(r,"snapshot",64),place=field(r,"place",120);
        long starts=param(r,"starts",0),capacity=param(r,"capacity",0);
        require(snapshot.matches("[0-9a-f]{64}")&&TOPICS.contains(topic)&&!topic.equals("other"),"无效建议");
        var prior=rows(c,"SELECT e.id,e.place,e.starts,e.capacity FROM demand_class a JOIN events e ON e.id=a.event_id WHERE a.reviewed=? AND a.topic=? AND e.owner=? AND e.phase='draft'",snapshot,topic,u.uid());
        if(!prior.isEmpty()){
            var p=prior.get(0);
            if(place.equals(p.get("place"))&&number(p,"starts")==starts&&number(p,"capacity")==capacity)return Map.of("event",p.get("id"));
            throw new Changed("已有草稿，请先核对");
        }
        var current=overview(c,u,at).stream().filter(item->topic.equals(item.get("topic"))).findFirst().orElseThrow(()->new Changed("当前未达到公开门槛"));
        if(!snapshot.equals(current.get("snapshot"))||Boolean.TRUE.equals(current.get("blocked")))throw new Changed("建议已变化，请重新核对");
        if(!((List<?>)current.get("events")).isEmpty())throw new Changed("已有相关场次，请先核对");
        require(starts>=at+3600&&starts<=at+604800&&capacity>=2&&capacity<=30,"时间或人数无效");
        Identity.active.set(u);
        int id=createDraft(c,u.uid(),StudyMatch.title(topic),place,capacity,starts,starts+3600,starts,0);
        change(c,"INSERT INTO demand_class VALUES(?,?,?,?)",id,topic,snapshot,at);
        change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'create')",id);
        Identity.audit(c,r,u,"demand.draft",Integer.toString(id),"ok","新建答疑草稿");
        return Map.of("event",id);
    }
}

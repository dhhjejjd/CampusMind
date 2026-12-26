package campus;

import campus.access.Identity;
import campus.study.StudyInput;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.booking.Workflow.createDraft;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class Wishes {
    private static boolean ready;
    private static synchronized void localSchema(java.sql.Connection c,HttpServletRequest r)throws Exception{
        if(!LOCAL||ready)return;
        try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/wishes.sql")){
            String ddl=new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            for(String statement:ddl.split(";"))if(!statement.isBlank())change(c,statement);
        }
        ready=true;
    }
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");
        r.setCharacterEncoding("UTF-8");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            var u=Identity.identify(c,r);allow(Set.of("student","club","admin").contains(u.role())&&u.scope().isEmpty());
            localSchema(c,r);
            String intent=Objects.toString(r.getParameter("action"),"").trim();
            boolean guided="shortRequest".equals(intent)||"shortHold".equals(intent);
            boolean compare="mix".equals(intent)||"shortPreview".equals(intent)||guided;
            if(compare)StudyInput.schema(c,r);
            if("GET".equals(r.getMethod()))c.setTransactionIsolation(java.sql.Connection.TRANSACTION_REPEATABLE_READ);
            else if("short".equals(intent)||"online".equals(intent)||compare)
                c.setTransactionIsolation(java.sql.Connection.TRANSACTION_READ_COMMITTED);
            c.setAutoCommit(false);
            String actor=u.uid();
            if("GET".equals(r.getMethod())){
                var wishes=rows(c,"SELECT w.id,w.title,w.kind,w.minimum_count,w.maximum_count,w.slot_a,w.slot_b,w.cutoff,w.owner,w.event_id,w.closed,e.phase,sp.second_event_id,e2.phase AS second_phase,CASE WHEN w.author=? THEN 1 ELSE 0 END AS own FROM campus_wish w LEFT JOIN events e ON e.id=w.event_id LEFT JOIN wish_split sp ON sp.wish_id=w.id LEFT JOIN events e2 ON e2.id=sp.second_event_id ORDER BY w.created_at DESC,w.id",actor);
                for(var w:wishes){
                    var id=w.get("id");
                    w.put("serverNow",now());
                    if("club".equals(u.role()) && actor.equals(w.get("owner")) && w.get("event_id")==null && number(w,"closed")==0)
                        w.put("splitPlan",WishPlanning.preview(c,w));
                    w.put("votes",rows(c,"SELECT slot_no,answer,COUNT(*) AS total FROM wish_vote WHERE wish_id=? GROUP BY slot_no,answer",id));
                    w.put("mine",rows(c,"SELECT slot_no,answer FROM wish_vote WHERE wish_id=? AND student=?",id,actor));
                    WishMix.describe(c,w,u);
                    w.put("notes",rows(c,"SELECT kind,body,created_at FROM wish_note WHERE wish_id=? AND kind='comment' ORDER BY id",id));
                    if(u.role().equals("admin"))w.put("reports",rows(c,"SELECT body,created_at FROM wish_note WHERE wish_id=? AND kind='report' ORDER BY id",id));
                }
                output(res,wishes);return;
            }
            if(!"POST".equals(r.getMethod())){res.setStatus(405);return;}
            String action=field(r,"action",16),id=UUID.fromString(field(r,"id",36)).toString();
            Map<String,Object> result=new HashMap<>();result.put("id",id);
            try {
            if(action.equals("propose")){
                allow(u.role().equals("student"));long a=param(r,"slot_a",0),b=param(r,"slot_b",0),cut=param(r,"cutoff",0),lo=param(r,"minimum_count",0),hi=param(r,"maximum_count",0);
                require(now()<cut&&cut<Math.min(a,b)&&Math.max(a,b)<=253402297199L&&a!=b&&lo>=1&&hi>=lo&&hi<=5000,"请检查未来截止时间、两个不同时段与人数范围");
                change(c,"INSERT INTO campus_wish(id,author,title,kind,minimum_count,maximum_count,slot_a,slot_b,cutoff,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",id,actor,field(r,"title",160),field(r,"kind",80),lo,hi,a,b,cut,now());
            }else{
                var found=rows(c,"SELECT * FROM campus_wish WHERE id=? FOR UPDATE",id);require(!found.isEmpty(),"需求不存在");var w=found.get(0);
                require(number(w,"closed")==0,"该需求已关闭");
                switch(action){
                    case "short","shortPreview","shortRequest","shortHold","online","mix"->WishMix.act(c,r,u,w,result,action);
                    case "split"->WishPlanning.split(c,r,u,w,result);
                    case "claim"->{allow(u.role().equals("club"));require(w.get("owner")==null,"已有社团认领");require(Math.max(number(w,"slot_a"),number(w,"slot_b"))>now(),"候选时间已过，请重新征集");change(c,"UPDATE campus_wish SET owner=? WHERE id=?",actor,id);}
                    case "vote"->{allow(u.role().equals("student"));long slot=param(r,"slot_no",0);String answer=field(r,"answer",12);
                        require(now()<number(w,"cutoff")&&w.get("event_id")==null,"投票已结束");require((slot==1||slot==2)&&Set.of("yes","no","maybe").contains(answer),"投票选项无效");
                        if(slot==2 && !"yes".equals(answer))WishMix.reset(c,id,actor);
                        change(c,"DELETE FROM wish_vote WHERE wish_id=? AND student=? AND slot_no=?",id,actor,slot);
                        change(c,"INSERT INTO wish_vote VALUES(?,?,?,?)",id,actor,slot,answer);
                        WishMix.track(c,id,actor);}
                    case "close"->{allow(u.role().equals("admin")||actor.equals(w.get("author")));require(w.get("event_id")==null,"正式活动需另行处理");change(c,"UPDATE campus_wish SET closed=1 WHERE id=?",id);}
                    case "comment","report"->{change(c,"INSERT INTO wish_note(wish_id,actor,kind,body,created_at) VALUES(?,?,?,?,?)",id,actor,action,field(r,"body",500),now());}
                    case "draft"->{allow(u.role().equals("club")&&actor.equals(w.get("owner")));require(w.get("event_id")==null,"已有草稿");long start=param(r,"starts",0);
                        require(start==number(w,"slot_a")||start==number(w,"slot_b"),"请选择投票时段");scheduleLock(c);
                        allow(u.equals(Identity.identify(c,r)));
                        require(start>now(),"时段已过期");
                        require(field(r,"title",160).equals(w.get("title")) && param(r,"ends",0)==start+3600
                            && param(r,"deadline",0)==start,"请按原提案创建一小时的草稿");
                        long capacity=param(r,"capacity",0);require(capacity>=number(w,"minimum_count")&&capacity<=number(w,"maximum_count"),"容量超出需求范围");
                        Identity.active.set(u);int event=createDraft(c,actor,w.get("title").toString(),field(r,"place",120),capacity,start,start+3600,start,0);
                        change(c,"UPDATE campus_wish SET event_id=? WHERE id=?",event,id);
                        change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'create')",event);result.put("event",event);}
                    default->throw new IllegalArgumentException("未知操作");
                }
            }
            if(!guided)Identity.audit(c,r,u,"wish."+action,id,"ok","需求共创");
            c.commit();
            } catch(Exception ex) { c.rollback(); throw ex; }
            output(res,result);
        }catch(WishPlanning.Changed|StudyInput.Changed ex){res.setStatus(409);output(res,Map.of("error",ex.getMessage()));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","无此操作权限"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入无效")));}
        catch(java.sql.SQLIntegrityConstraintViolationException ex){res.setStatus(409);output(res,Map.of("error","记录已存在，请刷新"));}
        catch(Exception ex){log.error("wish request failed",ex);res.setStatus(500);output(res,Map.of("error","需求服务暂不可用"));}
        finally{Identity.active.remove();}
    }
}

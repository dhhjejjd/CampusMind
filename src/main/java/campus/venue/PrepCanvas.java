package campus.venue;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class PrepCanvas{
    public static boolean ready;
    public static synchronized void schema(java.sql.Connection c,HttpServletRequest r)throws Exception{
        if(!LOCAL||ready)return;try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/canvas.sql")){for(String s:new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8).split(";"))if(!s.isBlank())change(c,s);}ready=true;
    }
    public static final Set<String> TYPES=Set.of("目标","议程","场次","任务","场馆","设备","人员","问题","材料","决定");
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            int event=Integer.parseInt(field(r,"event",12));var u=Identity.identify(c,r);boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            schema(c,r);c.setAutoCommit(false);var e=rows(c,"SELECT owner FROM events WHERE id=?"+(write?" FOR UPDATE":""),event);require(!e.isEmpty(),"场次不存在");
            boolean owner=u.role().equals("club")&&u.effective().equals(e.get(0).get("owner"));allow(owner||(!write&&u.role().equals("admin")&&(u.scope().isEmpty()||u.scope().equals(""+event))));
            if(!write){output(res,Map.of("editable",owner,"objects",rows(c,"SELECT * FROM canvas_object WHERE event_id=? ORDER BY due_day,id",event),"history",rows(c,"SELECT h.object_id,h.revision,h.actor,h.kind,h.body,h.created_at FROM canvas_history h JOIN canvas_object o ON o.id=h.object_id WHERE o.event_id=? ORDER BY h.id DESC",event)));return;}
            String op=field(r,"action",16),id=UUID.fromString(field(r,"id",36)).toString();var old=rows(c,"SELECT revision FROM canvas_object WHERE event_id=? AND id=?",event,id);long rev=old.isEmpty()?0:number(old.get(0),"revision");
            if(param(r,"revision",-1)!=rev){res.setStatus(409);output(res,Map.of("error","此对象已有新版，请核对后保存"));return;}
            String note;
            if(op.equals("save")){
                String title=field(r,"title",160),type=field(r,"category",16),stage=field(r,"stage",16),lead=Objects.toString(r.getParameter("lead"),"").strip(),due=Objects.toString(r.getParameter("due_day"),""),dep=Objects.toString(r.getParameter("dependency"),"");
                require(TYPES.contains(type)&&Set.of("待办","进行中","完成","归档").contains(stage)&&lead.length()<=64,"检查类型、负责人及状态");
                if(!due.isBlank())try{java.time.LocalDate.parse(due);}catch(Exception ex){throw new IllegalArgumentException("日期无效");}
                if(!dep.isBlank()){
                    var seen=new HashSet<String>();seen.add(id);String cursor=dep;
                    while(cursor!=null){require(seen.add(cursor),"依赖关系不能成环");var parent=rows(c,"SELECT dependency,stage FROM canvas_object WHERE event_id=? AND id=?",event,cursor);require(!parent.isEmpty(),"依赖须来自同一场次");if(cursor.equals(dep)&&stage.equals("完成"))require("完成".equals(parent.get(0).get("stage")),"前置任务尚未完成");cursor=(String)parent.get(0).get("dependency");}
                }
                if(rev==0)change(c,"INSERT INTO canvas_object VALUES(?,?,?,?,?,?,?,?,1)",id,event,type,title,lead,due,stage,dep.isBlank()?null:dep);
                else change(c,"UPDATE canvas_object SET category=?,title=?,`lead`=?,due_day=?,stage=?,dependency=?,revision=? WHERE id=?",type,title,lead,due,stage,dep.isBlank()?null:dep,rev+1,id);
                note=json.writeValueAsString(Map.of("title",title,"stage",stage,"lead",lead,"due_day",due,"category",type,"dependency",dep));
            }else if(op.equals("comment")){require(rev>0,"对象不存在");note=field(r,"body",350);change(c,"UPDATE canvas_object SET revision=revision+1 WHERE id=?",id);}
            else throw new IllegalArgumentException("未知操作");
            change(c,"INSERT INTO canvas_history(object_id,revision,actor,kind,body,created_at) VALUES(?,?,?,?,?,?)",id,rev+1,u.uid(),op,note,now());
            Identity.audit(c,r,u,"canvas."+op,id,"ok","场次 "+event);c.commit();output(res,Map.of("revision",rev+1,"id",id));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","仅所属社团可编辑，校方按范围查阅"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入无效")));}
        catch(Exception ex){log.error("canvas failed",ex);res.setStatus(500);output(res,Map.of("error","画布暂不可用"));}
    }
}

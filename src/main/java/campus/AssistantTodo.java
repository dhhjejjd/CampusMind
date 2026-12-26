package campus;

import campus.access.Identity;
import campus.infra.Values;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;

public final class AssistantTodo {
 public static void serve(HttpServletRequest r,HttpServletResponse out)throws java.io.IOException{
  out.setHeader("Cache-Control","private,no-store");
  r.setCharacterEncoding("UTF-8");
  r.setAttribute("trace",UUID.randomUUID().toString());
  try(var c=db(r,"primary")){
   var u=Identity.identify(c,r);
   allow(!u.uid().isBlank() && u.scope().isEmpty() && r.getHeader("X-Campus-Grant")==null);
   if(LOCAL)change(c,"CREATE TABLE IF NOT EXISTS assistant_todo(owner_uid VARCHAR(64) NOT NULL,task_id VARCHAR(36) NOT NULL,title VARCHAR(160) NOT NULL,due_at BIGINT NOT NULL,stage VARCHAR(16) NOT NULL,revision INT NOT NULL,PRIMARY KEY(owner_uid,task_id))");
   c.setAutoCommit(false);
   if("POST".equals(r.getMethod())){
    String op=Objects.toString(r.getParameter("op"),"");
    String id=UUID.fromString(Objects.toString(r.getParameter("id"),"")).toString();
    String uid=u.uid();
    rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid);
    var old=rows(c,"SELECT stage,revision FROM assistant_todo WHERE owner_uid=? AND task_id=?",uid,id);
    if("create".equals(op)){
     if(old.isEmpty()){
      String title=Objects.toString(r.getParameter("title"),"").strip();
      long due=Long.parseLong(r.getParameter("due"));
      if(title.isBlank()||title.length()>160||due<=Values.now()||due>Values.now()+366*86400L)throw new IllegalArgumentException();
      change(c,"INSERT INTO assistant_todo VALUES(?,?,?,?,?,1)",uid,id,title,due,"open");
      Identity.audit(c,r,u,"todo.create",id,"ok","新建个人待办");
     }
    }else{
     int rev=Integer.parseInt(r.getParameter("revision"));
     if(old.isEmpty()||!old.get(0).get("revision").toString().equals(""+rev)||!"open".equals(old.get(0).get("stage"))){
      out.setStatus(409);output(out,Map.of("error","待办已变化，请刷新后重试"));return;
     }
     if("later".equals(op))change(c,"UPDATE assistant_todo SET due_at=?,revision=revision+1 WHERE owner_uid=? AND task_id=?",Values.now()+600,uid,id);
     else if("done".equals(op)||"cancel".equals(op))change(c,"UPDATE assistant_todo SET stage=?,revision=revision+1 WHERE owner_uid=? AND task_id=?",op,uid,id);
     else throw new IllegalArgumentException();
     Identity.audit(c,r,u,"todo."+op,id,"ok","更新个人待办");
    }
   }else if(!"GET".equals(r.getMethod())){out.setStatus(405);return;}
   var tasks=rows(c,"SELECT task_id,title,due_at,revision FROM assistant_todo WHERE owner_uid=? AND stage='open' ORDER BY due_at",u.uid());
   c.commit();output(out,Map.of("tasks",tasks,"now",Values.now()));
  }catch(SecurityException e){out.setStatus(403);output(out,Map.of("error","请切回本人账号"));}
  catch(IllegalArgumentException e){out.setStatus(400);output(out,Map.of("error","请填写标题和未来一年内的提醒时间"));}
  catch(Exception e){out.setStatus(503);output(out,Map.of("error","待办暂不可用"));}
 }
}

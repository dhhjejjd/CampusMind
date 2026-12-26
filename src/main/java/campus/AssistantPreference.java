package campus;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;

public final class AssistantPreference {
 public static void serve(HttpServletRequest r,HttpServletResponse out)throws java.io.IOException{
  out.setHeader("Cache-Control","private,no-store");
  r.setCharacterEncoding("UTF-8");
  r.setAttribute("trace",UUID.randomUUID().toString());
  try(var c=db(r,"primary")){
   var u=Identity.identify(c,r);
   allow(!u.uid().isBlank() && u.scope().isEmpty() && r.getHeader("X-Campus-Grant")==null);
   if(LOCAL)change(c,"CREATE TABLE IF NOT EXISTS assistant_preference(owner_uid VARCHAR(64) PRIMARY KEY,interest VARCHAR(16) NOT NULL,gap_min INT NOT NULL,paused INT NOT NULL,quiet INT NOT NULL,revision INT NOT NULL)");
   String uid=u.uid();
   if(!uid.equals(r.getParameter("account"))){out.setStatus(403);output(out,Map.of("error","请重新登录"));return;}
   String query="SELECT interest,gap_min,paused,quiet,revision FROM assistant_preference WHERE owner_uid=?";
   if("POST".equals(r.getMethod())){
    int rev=Integer.parseInt(r.getParameter("revision"));
    int gap=Integer.parseInt(r.getParameter("gap_min"));
    int paused=Integer.parseInt(r.getParameter("paused"));
    int quiet=Integer.parseInt(r.getParameter("quiet"));
    String interest=Objects.toString(r.getParameter("interest"),"!");
    if(!Set.of(0,15,30,60).contains(gap)||!Set.of(0,1).contains(paused)||!Set.of(0,1).contains(quiet)
      ||!Set.of("","羽毛球","讲座","阅读","摄影","音乐","志愿","运动","能源","检索","科技","社团","校园").contains(interest))
      throw new IllegalArgumentException();
    c.setAutoCommit(false);
    rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid);
    var old=rows(c,query,uid);
    if(rev!=(old.isEmpty()?0:Integer.parseInt(old.get(0).get("revision").toString()))){
     c.rollback();out.setStatus(409);output(out,Map.of("error","偏好已在其他设备更新，请重新读取"));return;
    }
    if(old.isEmpty())change(c,"INSERT INTO assistant_preference(owner_uid,interest,gap_min,paused,quiet,revision) VALUES(?,?,?,?,?,1)",uid,interest,gap,paused,quiet);
    else change(c,"UPDATE assistant_preference SET interest=?,gap_min=?,paused=?,quiet=?,revision=revision+1 WHERE owner_uid=?",interest,gap,paused,quiet,uid);
    Identity.audit(c,r,u,"preference.save",uid,"ok","保存个人行程设置");
    c.commit();output(out,Map.of("revision",rev+1));return;
   }
   if(!"GET".equals(r.getMethod())){out.setStatus(405);return;}
   var data=rows(c,query,uid);
   output(out,data.isEmpty()?Map.of("revision",0):data.get(0));
  }catch(SecurityException e){out.setStatus(403);output(out,Map.of("error","请切回本人账号"));}
  catch(IllegalArgumentException e){out.setStatus(400);output(out,Map.of("error","偏好参数无效"));}
  catch(Exception e){out.setStatus(503);output(out,Map.of("error","偏好同步暂不可用"));}
 }
}

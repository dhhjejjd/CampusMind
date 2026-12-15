package campus;

import jakarta.servlet.http.*;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.*;

public final class PersonalPlan{
    static final String DDL="CREATE TABLE IF NOT EXISTS personal_plan(student VARCHAR(64) PRIMARY KEY,revision INT NOT NULL,payload TEXT NOT NULL)";
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db("primary")){
            var u=Identity.identify(c,r);allow(u.role().equals("student")&&u.scope().isEmpty());
            if(LOCAL)change(c,DDL);c.setAutoCommit(false);
            boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(write)scheduleLock(c);
            var profile=rows(c,"SELECT eligible FROM identities WHERE uid=?"+(write?" FOR UPDATE":""),u.uid()).get(0);
            var saved=rows(c,"SELECT revision,payload FROM personal_plan WHERE student=?",u.uid());
            long rev=saved.isEmpty()?0:number(saved.get(0),"revision");
            if(!write){output(res,Map.of("revision",rev,"eligible",number(profile,"eligible")==1,"saved",saved.isEmpty()?List.of():json.readTree(saved.get(0).get("payload").toString())));return;}
            if(param(r,"revision",-1)!=rev){res.setStatus(409);output(res,Map.of("error","计划已有新版，请刷新后核对"));return;}
            String raw=Objects.toString(r.getParameter("ids"),"");require(raw.length()<256,"场次过多");
            var snapshot=new ArrayList<Map<String,Object>>();
            if(!raw.isBlank()){
                require(number(profile,"eligible")==1,"当前不具备活动参与资格");var ids=new LinkedHashSet<>(Arrays.asList(raw.split(",")));require(ids.size()<=20,"每份计划最多20场");
                String expected=r.getParameter("versions");String[] versions=expected==null?null:expected.split(",",-1);require(versions==null||versions.length==ids.size(),"方案版本不全，请重新生成");
                for(String str:ids){
                    var ev=rows(c,"SELECT id,title,place,starts,ends,phase,revision FROM events WHERE id=? AND phase='live'",Integer.parseInt(str));
                    require(!ev.isEmpty(),"场次已变更，请重新生成");var e=ev.get(0);
                    if(versions!=null&&!e.get("revision").toString().equals(versions[snapshot.size()])){res.setStatus(409);output(res,Map.of("error","场次已更新，请重新核对时间和地点再保存"));return;}
                    require(number(e,"starts")>now(),"场次已开始");snapshot.add(e);
                }
            }
            String body=json.writeValueAsString(snapshot);
            if(rev==0)change(c,"INSERT INTO personal_plan(student,revision,payload) VALUES(?,1,?)",u.uid(),body);
            else change(c,"UPDATE personal_plan SET revision=revision+1,payload=? WHERE student=?",body,u.uid());
            Identity.audit(c,r,u,"plan.save",u.uid(),"ok","保存个人安排");c.commit();output(res,Map.of("saved",snapshot,"revision",rev+1));
        }catch(SecurityException e){res.setStatus(403);output(res,Map.of("error","仅学生可管理自己的计划"));}
        catch(IllegalArgumentException e){res.setStatus(400);output(res,Map.of("error",Objects.toString(e.getMessage(),"输入无效")));}
        catch(Exception e){log.error("personal plan failed",e);res.setStatus(500);output(res,Map.of("error","计划暂时不可用"));}
    }
}

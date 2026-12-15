package campus;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.*;

public final class PersonalPlan {
    static final String DDL="CREATE TABLE IF NOT EXISTS personal_plan(student VARCHAR(64) PRIMARY KEY,revision INT NOT NULL,payload TEXT NOT NULL)";

    // Earlier releases persisted only the array. Migrate it lazily on a successful write.
    record Snapshot(List<JsonNode> saved, int gap, boolean avoidSteps, List<Integer> lockedIds) {
        static Snapshot read(String payload) throws IOException {
            JsonNode root=json.readTree(payload);
            JsonNode items=root.isArray()?root:root.path("saved");
            if(!items.isArray()) throw new IOException("Invalid stored plan");
            List<JsonNode> stops=new ArrayList<>();
            items.forEach(stops::add);
            List<Integer> locks=new ArrayList<>();
            root.path("lockedIds").forEach(id->locks.add(id.asInt()));
            return new Snapshot(stops,root.path("gap").asInt(15),root.path("avoidSteps").asBoolean(),locks);
        }
        Map<String,Object> response(long revision, boolean eligible) {
            return new LinkedHashMap<>(Map.of("revision",revision,"eligible",eligible,
                "saved",saved,"gap",gap,"avoidSteps",avoidSteps,"lockedIds",lockedIds,"preserve",true));
        }
    }

    static final class Conflict extends Exception {
        Conflict(String message){super(message);}
    }

    static boolean flag(String value,boolean fallback){
        if(value==null)return fallback;
        return switch(value){
            case "1","true" -> true;
            case "0","false" -> false;
            default -> throw new IllegalArgumentException("选项无效");
        };
    }
    static int gap(String value,int fallback) {
        if(value==null)return fallback;
        require(value.matches("[0-9]{1,3}")&&Integer.parseInt(value)<=120,"缓冲应为 0 到 120 分钟");
        return Integer.parseInt(value);
    }
    static List<Integer> ids(String raw) {
        if(raw==null||raw.isBlank())return List.of();
        require(raw.length()<256,"场次过多");
        var result=new LinkedHashSet<Integer>();
        for(String value:raw.split(",",-1)){
            require(value.matches("[1-9][0-9]{0,9}")&&Long.parseLong(value)<=Integer.MAX_VALUE,
                "场次编号无效");
            require(result.add(Integer.parseInt(value)),"场次重复");
            require(result.size()<=20,"每份计划最多20场");
        }
        return List.copyOf(result);
    }

    static Snapshot update(Connection c, Snapshot prior, boolean eligible, java.util.function.Function<String,String> form, long time)
            throws Exception {
        List<Integer> selected=ids(form.apply("ids"));
        boolean removal=flag(form.apply("preserve"),false);
        var old=new LinkedHashMap<Integer,JsonNode>();
        for(var e:prior.saved())old.put(e.path("id").asInt(),e);
        List<Integer> preserved=ids(form.apply("preserveIds"));
        if(removal){
            require(form.apply("ids")!=null&&preserved.isEmpty(),"移除操作需指定保留项");
            require(old.keySet().stream().filter(selected::contains).toList().equals(selected),
                "移除操作只能按原顺序保留已有场次");
            preserved=selected;
        }
        require(selected.containsAll(preserved)&&old.keySet().containsAll(preserved),"只可保留旧计划内的场次");
        var locks=form.apply("lockedIds")==null
            ? prior.lockedIds().stream().filter(selected::contains).toList() : ids(form.apply("lockedIds"));
        require(selected.containsAll(locks),"锁定项必须在本次计划内");
        String expected=form.apply("versions");
        // Legacy full replacements may omit versions. Preserving stale snapshots is always explicit.
        require(expected!=null||preserved.isEmpty(),"保留原安排时请携带原版本");
        String[] versions=expected==null?null:expected.isEmpty()?new String[0]:expected.split(",",-1);
        require(versions==null||versions.length==selected.size(),"方案版本不全，请重新生成");
        List<JsonNode> next=new ArrayList<>();
        for(int id:selected){
            JsonNode event;
            if(preserved.contains(id)){
                event=old.get(id);
            }else{
                require(eligible,"当前不具备活动参与资格");
                var ev=rows(c,"SELECT id,title,place,starts,ends,phase,revision FROM events WHERE id=? AND phase='live' FOR UPDATE",id);
                require(!ev.isEmpty(),"场次已变更，请重新生成");
                event=json.valueToTree(ev.get(0));
            }
            if(versions!=null&&!event.path("revision").asText().equals(versions[next.size()]))
                throw new Conflict("场次已更新，请重新核对时间和地点再保存");
            if(!preserved.contains(id))require(event.path("starts").asLong()>time,"场次已开始");
            next.add(event);
        }
        return new Snapshot(next,gap(form.apply("gap"),prior.gap()),flag(form.apply("avoidSteps"),prior.avoidSteps()),locks);
    }

    public static void serve(HttpServletRequest r,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db("primary")){
            var u=Identity.identify(c,r);
            allow(u.role().equals("student")&&u.scope().isEmpty());
            boolean write="POST".equals(r.getMethod());
            if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(LOCAL)change(c,DDL);
            c.setAutoCommit(false);
            if(write)scheduleLock(c);
            var profile=rows(c,"SELECT eligible FROM identities WHERE uid=?"+(write?" FOR UPDATE":""),u.uid()).get(0);
            boolean eligible=number(profile,"eligible")==1;
            var previous=rows(c,"SELECT revision,payload FROM personal_plan WHERE student=?"+(write?" FOR UPDATE":""),u.uid());
            long rev=previous.isEmpty()?0:number(previous.get(0),"revision");
            var prior=Snapshot.read(previous.isEmpty()?"[]":previous.get(0).get("payload").toString());
            if(!write){
                var response=prior.response(rev,eligible);
                if(flag(r.getParameter("review"),false)){
                    int buffer=gap(r.getParameter("gap"),prior.gap());
                    boolean avoid=flag(r.getParameter("avoidSteps"),prior.avoidSteps());
                    response.put("gap",buffer);
                    response.put("avoidSteps",avoid);
                    PlanReview.add(c,u.uid(),prior.saved(),eligible,buffer,avoid,now(),response,r.getServletContext());
                }
                c.commit();
                output(res,response);
                return;
            }
            if(param(r,"revision",-1)!=rev)throw new Conflict("计划已有新版，请刷新后核对");
            var next=update(c,prior,eligible,r::getParameter,now());
            String body=json.writeValueAsString(next);
            if(previous.isEmpty())change(c,"INSERT INTO personal_plan(student,revision,payload) VALUES(?,1,?)",u.uid(),body);
            else try(var stmt=query(c,"UPDATE personal_plan SET revision=revision+1,payload=? WHERE student=? AND revision=?",body,u.uid(),rev)){
                if(stmt.executeUpdate()!=1)throw new Conflict("计划已有新版，请刷新后核对");
            }
            Identity.audit(c,r,u,"plan.save",u.uid(),"ok","保存个人安排");
            c.commit();
            output(res,next.response(rev+1,eligible));
        }catch(Conflict e){res.setStatus(409);output(res,Map.of("error",e.getMessage()));}
        catch(SecurityException e){res.setStatus(403);output(res,Map.of("error","仅学生可管理自己的计划"));}
        catch(IllegalArgumentException e){res.setStatus(400);output(res,Map.of("error",Objects.toString(e.getMessage(),"输入无效")));}
        catch(Exception e){log.error("personal plan failed",e);res.setStatus(500);output(res,Map.of("error","计划暂时不可用"));}
    }
}

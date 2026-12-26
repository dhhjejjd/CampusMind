package campus.community;

import campus.access.Identity;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.json;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class PersonalPlan {
    public static final String DDL="CREATE TABLE IF NOT EXISTS personal_plan(student VARCHAR(64) PRIMARY KEY,revision INT NOT NULL,payload TEXT NOT NULL)";

    // Only enumerated preferences travel with an itinerary. Never persist a conversation or calendar.
    public record Journey(String day,String period,String theme,String avoid,String strategy,long expires,String label) {
        static final List<String> DAYS=List.of("all","today","tomorrow","after","weekend","mon","tue","wed","thu","fri","sat","sun");
        static final List<String> LABELS=List.of("未来七天","今天","明天","后天","本周末","周一","周二","周三","周四","周五","周六","周日");
        static final Set<String> THEMES=Set.of("","羽毛球","讲座","阅读","摄影","音乐","志愿","运动","能源","检索","科技","社团","校园");
        static final Map<String,String> STRATEGIES=Map.of("interest","兴趣优先","walk","少走路","margin","转场从容");
        static Journey create(String raw,long now,List<JsonNode> stops)throws Conflict {
            if(raw==null)return null;
            String[] part=raw.split("[|]",-1);
            require(!stops.isEmpty()&&raw.length()<100&&part.length==6&&part[5].matches("[0-9]{1,12}"),"行程条件无效");
            String day=part[0],period=part[1],theme=part[2],avoid=part[3],strategy=part[4];
            require(DAYS.contains(day)&&Set.of("","上午","下午","晚上").contains(period)&&THEMES.contains(theme)
                &&THEMES.contains(avoid)&&(theme.isEmpty()||!theme.equals(avoid))&&STRATEGIES.containsKey(strategy),"行程条件无效");
            long midnight=((now+28800)/86400+1)*86400-28800;
            long checked=Long.parseLong(part[5]);
            if(checked<midnight-86400||checked>now+5||checked>=midnight||now-checked>=300)
                throw new Conflict("行程条件已过期，请重新核对");
            long expires=midnight;
            for(var event:stops)expires=Math.min(expires,event.path("starts").asLong());
            if(expires<=now)return null;
            String label=LABELS.get(DAYS.indexOf(day))+period+(theme.isEmpty()?"":" · "+theme)
                +(avoid.isEmpty()?"":" · 避开"+avoid)+" · "+STRATEGIES.get(strategy);
            return new Journey(day,period,theme,avoid,strategy,expires,label);
        }
    }

    // Earlier releases persisted only the array. Migrate it lazily on a successful write.
    public record Snapshot(List<JsonNode> saved, int gap, boolean avoidSteps, List<Integer> lockedIds,Journey journey) {
        public static Snapshot read(String payload) throws IOException {
            JsonNode root=json.readTree(payload);
            JsonNode items=root.isArray()?root:root.path("saved");
            if(!items.isArray()) throw new IOException("Invalid stored plan");
            List<JsonNode> stops=new ArrayList<>();
            items.forEach(stops::add);
            List<Integer> locks=new ArrayList<>();
            root.path("lockedIds").forEach(id->locks.add(id.asInt()));
            return new Snapshot(stops,root.path("gap").asInt(15),root.path("avoidSteps").asBoolean(),locks,root.hasNonNull("journey")?json.treeToValue(root.get("journey"),Journey.class):null);
        }
        public Map<String,Object> response(long revision, boolean eligible) {
            return response(revision,eligible,now());
        }
        public Map<String,Object> response(long revision, boolean eligible,long time) {
            Map<String,Object> result=new LinkedHashMap<>(Map.of("revision",revision,"eligible",eligible,
                "saved",saved,"gap",gap,"avoidSteps",avoidSteps,"lockedIds",lockedIds,"preserve",true));
            result.put("journeySupported",true);
            if(journey!=null){
                if(eligible&&time<journey.expires())result.put("journey",journey);
                else result.put("journeyExpired",true);
            }
            return result;
        }
    }

    public static final class Conflict extends Exception {
        public Conflict(String message){super(message);}
    }

    public static boolean flag(String value,boolean fallback){
        if(value==null)return fallback;
        return switch(value){
            case "1","true" -> true;
            case "0","false" -> false;
            default -> throw new IllegalArgumentException("选项无效");
        };
    }
    public static int gap(String value,int fallback) {
        if(value==null)return fallback;
        require(value.matches("[0-9]{1,3}")&&Integer.parseInt(value)<=120,"缓冲应为 0 到 120 分钟");
        return Integer.parseInt(value);
    }
    public static void checkWriteParameters(Map<String,String[]> params) {
        for (var values : params.values())
            require(values != null && values.length == 1,"行程参数重复，请重新打开计划");
    }

    public static List<Integer> ids(String raw) {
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

    public static Snapshot update(Connection c, Snapshot prior, boolean eligible, java.util.function.Function<String,String> form, long time)
            throws Exception {
        // A partial sync must never be interpreted as a request to clear all devices.
        // Both the Web and Android clients explicitly send ids="" to remove the last stop.
        String selection=form.apply("ids");
        require(selection!=null&&(selection.isEmpty()||!selection.isBlank()),"缺少行程列表，请刷新后再保存");
        List<Integer> selected=ids(selection);
        boolean removal=flag(form.apply("preserve"),false);
        var old=new LinkedHashMap<Integer,JsonNode>();
        for(var e:prior.saved())old.put(e.path("id").asInt(),e);
        List<Integer> preserved=ids(form.apply("preserveIds"));
        if(removal){
            require(preserved.isEmpty(),"移除操作需指定保留项");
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
        String raw=form.apply("journey");
        Journey continuation=null;
        if(raw==null&&prior.journey()!=null&&time<prior.journey().expires()&&next.size()==prior.saved().size()){
            boolean same=true;
            for(int i=0;i<next.size();i++){
                var before=prior.saved().get(i);
                var after=next.get(i);
                if(before.path("id").asInt()!=after.path("id").asInt()||
                   before.path("revision").asInt()!=after.path("revision").asInt())same=false;
            }
            if(same)continuation=prior.journey();
        }else if(!removal&&raw!=null&&!raw.isEmpty())continuation=Journey.create(raw,time,next);
        return new Snapshot(next,gap(form.apply("gap"),prior.gap()),flag(form.apply("avoidSteps"),prior.avoidSteps()),locks,continuation);
    }

    public static void serve(HttpServletRequest r,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        res.setHeader("Pragma","no-cache");
        res.setHeader("Vary","Authorization");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            var u=Identity.identify(c,r);
            allow(u.role().equals("student")&&u.scope().isEmpty());
            boolean write="POST".equals(r.getMethod());
            if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(write)checkWriteParameters(r.getParameterMap());
            String account=r.getParameter("expectedOwner");
            if(account!=null&&!account.equals(u.uid()))throw new Conflict("登录账号已切换，请重新打开计划");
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
                response.put("owner",u.uid());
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
            var receipt=next.response(rev+1,eligible);
            receipt.put("owner",u.uid());
            output(res,receipt);
        }catch(Conflict e){res.setStatus(409);output(res,Map.of("error",e.getMessage()));}
        catch(SecurityException e){res.setStatus(403);output(res,Map.of("error","仅学生可管理自己的计划"));}
        catch(IllegalArgumentException e){res.setStatus(400);output(res,Map.of("error",Objects.toString(e.getMessage(),"输入无效")));}
        catch(Exception e){log.error("personal plan failed",e);res.setStatus(500);output(res,Map.of("error","计划暂时不可用"));}
    }
}

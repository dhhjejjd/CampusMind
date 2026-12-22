package campus;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.util.*;
import jakarta.servlet.http.*;
import org.springframework.web.bind.annotation.*;
import static campus.Api.*;
import static campus.Workflow.*;

/** Student-owned requests. Never store input text, diagnoses, or personal calendars. */
@RestController
final class StudyHelp {
    static final Set<String> TOPICS = Set.of("boundary","containment","travel","literature","other");
    private static final String FIELDS = "id,topic,channel,created,expires";
    private static boolean ready;

    static synchronized void schema(Connection c,HttpServletRequest r) throws Exception {
        if (!LOCAL || ready) return;
        try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/study-help.sql")){
            String ddl=new String(in.readAllBytes(),StandardCharsets.UTF_8);
            for(String statement:ddl.split(";"))if(!statement.isBlank())change(c,statement);
        }
        ready=true;
    }
    // The local profile creates optional tables lazily. Never run DDL during account closure.
    static void erase(Connection c,String uid) throws Exception {
        for(String table:List.of("study_memory","study_memory_version")){
            try(var tables=c.getMetaData().getTables(c.getCatalog(),null,table,null)){
                while(tables.next())if(table.equalsIgnoreCase(tables.getString("TABLE_NAME"))){
                    change(c,"DELETE FROM "+table+" WHERE student=?",uid);
                    break;
                }
            }
        }
        try (var tables=c.getMetaData().getTables(c.getCatalog(),null,"wish_short",null)) {
            if(tables.next())change(c,"DELETE FROM wish_short WHERE student=?",uid);
        }
        try (var tables=c.getMetaData().getTables(c.getCatalog(),null,"study_request",null)) {
            if(!tables.next())return;
        }
        StudyLab.erase(c,uid);
        PeerStudy.erase(c,uid);
        change(c,"DELETE FROM study_replay WHERE request_id IN (SELECT id FROM study_request WHERE student=?)",uid);
        change(c,"DELETE FROM study_request WHERE student=?",uid);
    }
    static final class Changed extends RuntimeException {
        Changed(String message){super(message);}
    }
    static void fields(HttpServletRequest r,String... names){
        require(r.getParameterMap().keySet().equals(Set.of(names))
                && r.getParameterMap().values().stream().allMatch(v->v.length==1),"请检查提交内容");
    }
    static Identity.User student(Connection c,HttpServletRequest r) throws Exception {
        var u=Identity.identify(c,r);
        allow(u.role().equals("student") && u.scope().isEmpty() && u.uid().equals(u.effective())
                && r.getHeader("X-Campus-Grant")==null);
        return u;
    }
    static String uuid(HttpServletRequest r,String key){
        String id=field(r,key,36);
        require(id.equalsIgnoreCase(UUID.fromString(id).toString()),"请重新打开页面");
        return id.toLowerCase(Locale.ROOT);
    }

    /**
     * POST contrast takes text and consent (0 for local rules, 1 for optional cloud).
     * yes/no are candidate keys, independent of ranking. Neither answer creates a request.
     * POST variant takes key and an optional zero-based choice to reveal the explanation.
     */
    @RequestMapping("/compat/study-help")
    void handle(HttpServletRequest r,HttpServletResponse out) throws IOException {
        out.setHeader("Cache-Control","private, no-store");
        r.setCharacterEncoding("UTF-8");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try{
            require(r.getQueryString()==null,"请使用表单提交");
            boolean read="GET".equals(r.getMethod());
            if(!read && !"POST".equals(r.getMethod())){out.setStatus(405);return;}
            String action=read?"list":field(r,"action",16);
            require(read||!"list".equals(action),"请刷新后再试");
            Object result;
            String prompt=null;
            boolean cloud=false;
            Identity.User caller;
            try(var c=db("primary")){
                c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
                var user=student(c,r);
                caller=user;
                String account=r.getHeader("X-Study-Account");
                checkMemoryOwner(action,account==null?null:java.net.URLDecoder.decode(account,StandardCharsets.UTF_8),user.uid());
                schema(c,r);
                c.setAutoCommit(false);
                try{
                    if("diagnose".equals(action)||"contrast".equals(action)){
                        fields(r,"action","text","consent");
                        cloud="1".equals(r.getParameter("consent"));
                        require(cloud||("contrast".equals(action)&&"0".equals(r.getParameter("consent"))),"需要同意本次分析");
                        prompt=field(r,"text",500);
                        if(cloud) Identity.limit(c,"study-diagnosis:"+user.uid());
                        allow(user.equals(student(c,r)));
                        result=null;
                    } else if ("variant".equals(action)){
                        String choice=r.getParameter("choice");
                        if(choice==null) fields(r,"action","key");
                        else fields(r,"action","key","choice");
                        var exercise=new HashMap<>(StudyBank.variant(field(r,"key",16),choice));
                        if(choice==null&&r.getHeader("X-Study-Account")!=null)exercise.put("revision",revision(c,user.uid()));
                        result=exercise;
                    } else if (read){
                        fields(r);
                        long at=now();
                        result=Map.of("now",at,"items",rows(c,"SELECT "+FIELDS+" FROM study_request WHERE student=? AND active_key IS NOT NULL AND expires>? ORDER BY created DESC,id",user.uid(),at));
                    } else {
                        // Serialize requests per student, including distinct ids for the same topic.
                        if("withdraw".equals(action))scheduleLock(c);
                        lockStudent(c,user.uid());
                        allow(user.equals(student(c,r)));
                        result=switch(action){
                            case "memory" -> {
                                fields(r,"action");
                                yield memory(c,user.uid(),now());
                            }
                            case "remember","forget","forgetOne" -> {
                                boolean save=action.equals("remember");
                                boolean one=action.equals("forgetOne");
                                if(save)fields(r,"action","key","choice","revision");
                                else if(one)fields(r,"action","key","revision");
                                else fields(r,"action","revision");
                                yield one?removeMemory(c,user.uid(),field(r,"revision",36),field(r,"key",16),now()):
                                    updateMemory(c,user.uid(),field(r,"revision",36),
                                    save?field(r,"key",16):null,save?field(r,"choice",1):null,now());
                            }
                            default -> write(c,r,user,action);
                        };
                    }
                    c.commit();
                }catch(Exception e){c.rollback();throw e;}
            }
            // Never hold a connection or transaction open during the provider call.
            if(prompt!=null){
                result="contrast".equals(action)?HelpDiagnosis.contrast(prompt,cloud):HelpDiagnosis.analyze(prompt,cloud);
                try(var fresh=db("primary")){allow(caller.equals(student(fresh,r)));}
            }
            output(out,result);
        }catch(Changed ex){out.setStatus(409);output(out,Map.of("error",ex.getMessage()));}
        catch(java.sql.SQLIntegrityConstraintViolationException ex){out.setStatus(409);output(out,Map.of("error","状态已变化，请刷新后重试"));}
        catch(IllegalArgumentException ex){out.setStatus(400);output(out,Map.of("error","请核对选项和授权，移除个人信息后再试"));}
        catch(SecurityException ex){out.setStatus(403);output(out,Map.of("error","请使用本人学生账号"));}
        catch(Exception ex){
            log.error("study help {} failed: {}",r.getAttribute("trace"),ex.getClass().getSimpleName());
            out.setStatus(500);output(out,Map.of("error","暂时无法确认结果，请重新查看我的求助"));
        }
    }

    // One version per student survives clearing so delayed writes cannot restore forgotten material.
    static void checkMemoryOwner(String action,String expected,String uid){
        // Older clients can practice without a memory header, but cannot read or edit the notebook.
        if("variant".equals(action)&&expected==null)return;
        if(Set.of("variant","memory","remember","forget","forgetOne").contains(action))allow(uid.equals(expected));
    }

    private static String initialRevision(String uid){
        // A non-secret concurrency marker. Authorization always uses the authenticated student.
        return UUID.nameUUIDFromBytes(("study-memory/"+uid).getBytes(StandardCharsets.UTF_8)).toString();
    }

    static String revision(Connection c,String uid)throws Exception{
        var version=rows(c,"SELECT revision FROM study_memory_version WHERE student=?",uid);
        return version.isEmpty()?initialRevision(uid):(String)version.get(0).get("revision");
    }

    static Map<String,Object> memory(Connection c,String uid,long at)throws Exception{
        return Map.of("now",at,"revision",revision(c,uid),"items",rows(c,
            "SELECT concept,reviewed,due_at,stage FROM study_memory WHERE student=? ORDER BY due_at,concept",uid));
    }

    static void lockStudent(Connection c,String uid)throws Exception{
        allow(rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid).size()==1);
    }

    static Map<String,Object> removeMemory(Connection c,String uid,String expected,String key,long at)throws Exception {
        StudyBank.variant(key,null); // Exercise keys include and/or, unlike help request topics.
        if(!revision(c,uid).equals(expected)) throw new Changed("复习记录已更新，请重新查看");
        if(rows(c,"SELECT concept FROM study_memory WHERE student=? AND concept=?",uid,key).isEmpty())
            return memory(c,uid,at);
        change(c,"DELETE FROM study_memory WHERE student=? AND concept=?",uid,key);
        return advanceMemory(c,uid,expected,at);
    }

    private static Map<String,Object> advanceMemory(Connection c,String uid,String expected,long at)throws Exception {
        String next=UUID.randomUUID().toString();
        if(expected.equals(initialRevision(uid))) change(c,"INSERT INTO study_memory_version(student,revision) VALUES(?,?)",uid,next);
        else change(c,"UPDATE study_memory_version SET revision=? WHERE student=?",next,uid);
        return memory(c,uid,at);
    }
    // Caller holds the student's identity lock in the same transaction. Practice is ungraded.
    static Map<String,Object> updateMemory(Connection c,String uid,String expected,String key,
                                            String choice,long at)throws Exception{
        if(!revision(c,uid).equals(expected))throw new Changed("复习记录已更新，请重新查看");
        if(key==null){
            change(c,"DELETE FROM study_memory WHERE student=?",uid);
        }else{
            boolean correct=StudyBank.variant(key,choice).get("answer").equals(Integer.valueOf(choice));
            var old=rows(c,"SELECT stage,due_at FROM study_memory WHERE student=? AND concept=?",uid,key);
            int stage=correct?1:0;
            long[] delays={600,86400,3*86400,7*86400,14*86400,30*86400};
            long due=at+delays[stage];
            if(!old.isEmpty()){
                var last=old.get(0);
                long priorDue=((Number)last.get("due_at")).longValue();
                if(correct){
                    int previous=((Number)last.get("stage")).intValue();
                    // Early repetition of the same exercise cannot advance the review interval.
                    stage=priorDue>at?previous:Math.min(previous+1,delays.length-1);
                    due=priorDue>at?priorDue:at+delays[stage];
                }
                change(c,"DELETE FROM study_memory WHERE student=? AND concept=?",uid,key);
            }
            change(c,"INSERT INTO study_memory(student,concept,reviewed,due_at,stage) VALUES(?,?,?,?,?)",
                uid,key,at,due,stage);
        }
        return advanceMemory(c,uid,expected,at);
    }

    private static Object write(Connection c,HttpServletRequest r,Identity.User u,String action)throws Exception{
        String uid=u.uid(),id=uuid(r,"id");
        long at=now();
        if("withdraw".equals(action)){
            fields(r,"action","id");
            var mine=rows(c,"SELECT active_key FROM study_request WHERE id=? AND student=? FOR UPDATE",id,uid);
            allow(!mine.isEmpty());
            if(mine.get(0).get("active_key")!=null){
                change(c,"DELETE FROM demand_consent WHERE request_id=?",id);
                PeerStudy.cancelDemand(c,id,PeerStudy.serverTime(c));
                change(c,"UPDATE study_request SET active_key=NULL,withdrawn=? WHERE id=?",at,id);
                Identity.audit(c,r,u,"study.withdraw",id,"ok","已撤回");
            }
            return Map.of("ok",true);
        }
        fields(r,"action","id","topic","channel","consent");
        String topic=field(r,"topic",32), channel=field(r,"channel",12);
        require("request".equals(action) && TOPICS.contains(topic) && Set.of("group","peer").contains(channel)
                && "1".equals(r.getParameter("consent")),"请核对求助方式");
        var result=register(c,uid,id,topic,channel,at);
        if(result.created())Identity.audit(c,r,u,"study.request",id,"ok","已登记");
        return result.row();
    }

    record Registration(Map<String,Object> row,boolean created){}
    // Caller checks consent and locks the student. No proposal or vote data enters the request service.
    static Registration register(Connection c,String uid,String id,String topic,String channel,long at)throws Exception{
        String key=Identity.sha(uid+":"+topic), command=Identity.sha(uid+":"+id);
        var prior=rows(c,"SELECT "+FIELDS+",active_key FROM study_request WHERE student=? AND id=(SELECT request_id FROM study_replay WHERE request_key=?)",uid,command);
        if(!prior.isEmpty()){
            var row=prior.get(0);
            if(!key.equals(row.remove("active_key"))||number(row,"expires")<=at||!channel.equals(row.get("channel")))
                throw new Changed("原求助已改变或失效，请重新确认");
            return new Registration(row,false);
        }
        change(c,"UPDATE study_request SET active_key=NULL WHERE active_key=? AND expires<=?",key,at);
        var current=rows(c,"SELECT "+FIELDS+" FROM study_request WHERE active_key=?",key);
        if(!current.isEmpty()){
            if(!channel.equals(current.get(0).get("channel")))throw new Changed("同一问题已有求助，换方式前请撤回");
            id=current.get(0).get("id").toString();
        }else{
            change(c,"INSERT INTO study_request(id,student,topic,channel,created,expires,active_key) VALUES(?,?,?,?,?,?,?)",
                    id,uid,topic,channel,at,at+7*86400,key);
        }
        // Bind even a redundant submit to its original result. A late replay must never reopen it.
        change(c,"INSERT INTO study_replay(request_key,request_id) VALUES(?,?)",command,id);
        return new Registration(rows(c,"SELECT "+FIELDS+" FROM study_request WHERE student=? AND id=?",uid,id).get(0),current.isEmpty());
    }
}

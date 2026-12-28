package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.RuntimeSettings;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;
import org.springframework.stereotype.Service;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;

@Service
public final class AgentWorkflowService {
    private final Jdbc jdbc;
    private final AgentWorkflowAiClient ai;
    public AgentWorkflowService(Jdbc jdbc,AgentWorkflowAiClient ai){this.jdbc=jdbc;this.ai=ai;}

    public static final class Conflict extends RuntimeException{
        public final int status;
        Conflict(int status,String message){super(message);this.status=status;}
    }

    private void schema(Connection c)throws SQLException{
        if(!RuntimeSettings.LOCAL)return;
        change(c,"CREATE TABLE IF NOT EXISTS agent_workflow("+
            "id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,kind VARCHAR(16) NOT NULL,"+
            "state VARCHAR(16) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,payload TEXT NOT NULL,"+
            "venue VARCHAR(120),resource_key VARCHAR(120),starts_at BIGINT NOT NULL DEFAULT 0,"+
            "ends_at BIGINT NOT NULL DEFAULT 0,expires BIGINT NOT NULL,task_id VARCHAR(36),"+
            "created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_owner ON agent_workflow(owner_uid,state,updated_at)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_space ON agent_workflow(kind,state,venue,starts_at,ends_at)");
    }

    public Map<String,Object> preview(Identity.User u,JsonNode body,HttpServletRequest request)throws Exception{
        long now=now();
        AgentWorkflowPolicy.Validated deterministic;
        try(var c=jdbc.open("primary")){
            schema(c);
            Map<String,Object> context=context(c,u.uid(),body,now);
            deterministic=AgentWorkflowPolicy.plan(body,now,context);
        }
        // Do not hold a JDBC connection or transaction while an optional network dependency runs.
        AgentWorkflowPolicy.Validated plan=enrich(deterministic,ai.enrich(u,body,deterministic,request));
        try(var c=jdbc.open("primary")){
            schema(c);
            String id=UUID.randomUUID().toString(),task=UUID.randomUUID().toString();
            String payload=HttpSupport.json.writeValueAsString(plan);
            String venue="",resource="";
            long starts=number(plan.input().get("startsAt")),ends=number(plan.input().get("endsAt"));
            Object selected=plan.result().get("selected");
            if(selected instanceof Map<?,?> row){venue=Objects.toString(row.get("venue"),"");resource=Objects.toString(row.get("resourceKey"),"");}
            long expires=now+1800;
            boolean tx=false;
            try{
                c.setAutoCommit(false);tx=true;
                change(c,"INSERT INTO agent_workflow(id,owner_uid,kind,state,revision,title,payload,venue,resource_key,"+
                    "starts_at,ends_at,expires,task_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    id,u.uid(),plan.kind(),"draft",1,plan.title(),payload,venue,resource,starts,ends,expires,task,now,now);
                Identity.audit(c,request,u,"agent-workflow.preview",id,"ok",plan.kind()+" 草稿生成");
                c.commit();tx=false;
                return view(id,u.uid(),plan.kind(),"draft",1,plan.title(),payload,venue,resource,starts,ends,expires,task,now,now,now);
            }catch(Throwable failure){
                rollback(c,tx,failure);
                throwChecked(failure);
                return null;
            }finally{restoreAutoCommit(c);}
        }
    }

    public Map<String,Object> confirm(Identity.User u,String id,int expectedRevision,HttpServletRequest request)throws Exception{
        long now=now();
        try(var c=jdbc.open("primary")){
            boolean tx=false;
            try{
                schema(c);c.setAutoCommit(false);tx=true;scheduleLock(c);
                Map<String,Object> row=owned(c,u.uid(),id);
                int revision=integer(row.get("revision"));
                String state=Objects.toString(row.get("state"));
                if(!"draft".equals(state)||revision!=expectedRevision)
                    throw new Conflict(409,"草稿版本已变化或已经处理，请刷新后重试");
                if(now>number(row.get("expires")))throw new Conflict(409,"草稿已过期，请重新生成并核对");
                AgentWorkflowPolicy.Validated plan=HttpSupport.json.readValue(Objects.toString(row.get("payload")),AgentWorkflowPolicy.Validated.class);
                if(Boolean.TRUE.equals(plan.result().get("confirmationBlocked")))
                    throw new Conflict(409,"预览发现未解决的冲突，不能确认");
                String kind=Objects.toString(row.get("kind")),venue=Objects.toString(row.get("venue"),"");
                long starts=number(row.get("starts_at")),ends=number(row.get("ends_at"));
                if("space".equals(kind)&&venueConflict(c,venue,starts,ends,id))
                    throw new Conflict(409,"该地点时段已被占用，请重新生成候选");
                if("leave".equals(kind)&&scheduleConflict(c,u.uid(),starts,ends))
                    throw new Conflict(409,"确认前出现新的票务行程冲突，请重新核对");
                String task=Objects.toString(row.get("task_id"),"");
                String title=Objects.toString(row.get("title"));
                long due=starts>0?starts:now+3*86400L;
                String reminderTitle=boundedTodoTitle(title);
                change(c,"INSERT INTO assistant_todo(owner_uid,task_id,title,due_at,stage,revision) VALUES(?,?,?,?,?,1)",
                    u.uid(),task,reminderTitle,due,"open");
                updateExactlyOne(c,"UPDATE agent_workflow SET state='submitted',revision=revision+1,updated_at=? WHERE id=? AND owner_uid=? AND revision=? AND state='draft'",
                    now,id,u.uid(),expectedRevision);
                Identity.audit(c,request,u,"agent-workflow.confirm",id,"ok",kind+" 已确认并创建个人提醒");
                c.commit();tx=false;
                Map<String,Object> saved=owned(c,u.uid(),id);
                return view(saved,u.uid(),kind,"submitted",revision+1,title,Objects.toString(saved.get("payload")),venue,
                    Objects.toString(saved.get("resource_key"),""),starts,ends,number(saved.get("expires")),task,
                    number(saved.get("created_at")),now,now);
            }catch(Throwable failure){
                rollback(c,tx,failure);
                throwChecked(failure);
                return null;
            }finally{restoreAutoCommit(c);}
        }
    }

    public Map<String,Object> undo(Identity.User u,String id,int expectedRevision,HttpServletRequest request)throws Exception{
        long now=now();
        try(var c=jdbc.open("primary")){
            boolean tx=false;
            try{
                schema(c);c.setAutoCommit(false);tx=true;scheduleLock(c);
                Map<String,Object> row=owned(c,u.uid(),id);
                int revision=integer(row.get("revision"));
                String state=Objects.toString(row.get("state"));
                if(!"submitted".equals(state)||revision!=expectedRevision)
                    throw new Conflict(409,"只有当前版本已确认的工作流可以撤回");
                String task=Objects.toString(row.get("task_id"),"");
                boolean reminderReverted=false;
                try(var q=Jdbc.query(c,"UPDATE assistant_todo SET stage='cancel',revision=revision+1 WHERE owner_uid=? AND task_id=? AND stage='open'",u.uid(),task)){
                    reminderReverted=q.executeUpdate()==1;
                }
                updateExactlyOne(c,"UPDATE agent_workflow SET state='withdrawn',revision=revision+1,updated_at=? WHERE id=? AND owner_uid=? AND revision=? AND state='submitted'",
                    now,id,u.uid(),expectedRevision);
                Identity.audit(c,request,u,"agent-workflow.undo",id,"ok","撤回工作流并释放其个人提醒或本地预约");
                c.commit();tx=false;
                Map<String,Object> saved=owned(c,u.uid(),id);
                Map<String,Object> view=view(saved,u.uid(),Objects.toString(saved.get("kind")),"withdrawn",revision+1,
                    Objects.toString(saved.get("title")),Objects.toString(saved.get("payload")),Objects.toString(saved.get("venue"),""),
                    Objects.toString(saved.get("resource_key"),""),number(saved.get("starts_at")),number(saved.get("ends_at")),
                    number(saved.get("expires")),task,number(saved.get("created_at")),now,now);
                view.put("reminderReverted",reminderReverted);
                return view;
            }catch(Throwable failure){
                rollback(c,tx,failure);
                throwChecked(failure);
                return null;
            }finally{restoreAutoCommit(c);}
        }
    }

    public List<Map<String,Object>> list(Identity.User u)throws Exception{
        long now=now();
        try(var c=jdbc.open("primary")){
            schema(c);
            var result=new ArrayList<Map<String,Object>>();
            for(var row:rows(c,"SELECT * FROM agent_workflow WHERE owner_uid=? ORDER BY updated_at DESC,id LIMIT 30",u.uid())){
                String state=Objects.toString(row.get("state"));
                if("draft".equals(state)&&now>number(row.get("expires")))state="expired";
                result.add(view(row,u.uid(),Objects.toString(row.get("kind")),state,integer(row.get("revision")),
                    Objects.toString(row.get("title")),Objects.toString(row.get("payload")),Objects.toString(row.get("venue"),""),
                    Objects.toString(row.get("resource_key"),""),number(row.get("starts_at")),number(row.get("ends_at")),
                    number(row.get("expires")),Objects.toString(row.get("task_id"),""),number(row.get("created_at")),now,
                    number(row.get("updated_at"))));
            }
            return result;
        }
    }

    private Map<String,Object> owned(Connection c,String uid,String id)throws SQLException{
        var found=rows(c,"SELECT * FROM agent_workflow WHERE id=? AND owner_uid=? FOR UPDATE",id,uid);
        if(found.isEmpty())throw new Conflict(404,"工作流不存在");
        return found.get(0);
    }
    private boolean scheduleConflict(Connection c,String uid,long start,long end)throws SQLException{
        return !rows(c,"SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t JOIN events e ON e.id=t.event_id "+
            "WHERE t.student=? AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>? "+
            "AND (t.state<>'offered' OR t.expires>?) ORDER BY e.starts LIMIT 1",uid,end,start,now()).isEmpty();
    }
    private boolean venueConflict(Connection c,String venue,long start,long end,String exclude)throws SQLException{
        if(rows(c,"SELECT id FROM events WHERE place=? AND phase='live' AND starts<? AND ends>? LIMIT 1",venue,end,start).size()>0)return true;
        return !rows(c,"SELECT id FROM agent_workflow WHERE kind='space' AND state='submitted' AND venue=? AND id<>? AND starts_at<? AND ends_at>? LIMIT 1",
            venue,exclude,end,start).isEmpty();
    }
    private Map<String,Object> context(Connection c,String uid,JsonNode body,long now)throws SQLException{
        var result=new LinkedHashMap<String,Object>();
        if(body==null||!body.isObject())return result;
        String kind=body.path("kind").asText();
        if("leave".equals(kind)&&body.path("startsAt").isIntegralNumber()&&body.path("endsAt").isIntegralNumber()){
            long start=body.path("startsAt").asLong(),end=body.path("endsAt").asLong();
            var conflicts=rows(c,"SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t JOIN events e ON e.id=t.event_id "+
                "WHERE t.student=? AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>? "+
                "AND (t.state<>'offered' OR t.expires>?) ORDER BY e.starts LIMIT 1",uid,end,start,now);
            result.put("scheduleConflict",!conflicts.isEmpty());
            if(!conflicts.isEmpty())result.put("scheduleConflictItem",conflicts.get(0));
        }
        if("space".equals(kind)&&body.path("startsAt").isIntegralNumber()&&body.path("endsAt").isIntegralNumber()){
            long start=body.path("startsAt").asLong(),end=body.path("endsAt").asLong();
            var blocked=new LinkedHashSet<String>();
            for(var row:rows(c,"SELECT DISTINCT place FROM events WHERE phase='live' AND starts<? AND ends>?",end,start))blocked.add(Objects.toString(row.get("place")));
            for(var row:rows(c,"SELECT DISTINCT venue FROM agent_workflow WHERE kind='space' AND state='submitted' AND starts_at<? AND ends_at>?",end,start))blocked.add(Objects.toString(row.get("venue")));
            result.put("blockedVenues",blocked);
        }
        return result;
    }
    private static AgentWorkflowPolicy.Validated enrich(AgentWorkflowPolicy.Validated plan,
                                                        AgentWorkflowAiClient.Enrichment enrichment){
        var result=new LinkedHashMap<String,Object>(plan.result());
        result.put("sourceMode",enrichment.sourceMode());
        var citations=new ArrayList<Map<String,Object>>(plan.citations());
        var known=new HashSet<String>();
        for(var row:citations)known.add(Objects.toString(row.get("clauseId"),""));
        for(var row:enrichment.citations()){
            String id=Objects.toString(row.get("clauseId"),"");
            if(!id.isEmpty()&&known.add(id))citations.add(row);
        }
        if(!enrichment.citations().isEmpty())result.put("liveAiCitations",enrichment.citations());
        return new AgentWorkflowPolicy.Validated(plan.kind(),plan.title(),plan.input(),result,citations,plan.trace());
    }
    private static void updateExactlyOne(Connection c,String sql,Object... args)throws SQLException{
        try(var q=Jdbc.query(c,sql,args)){
            if(q.executeUpdate()!=1)throw new Conflict(409,"工作流版本已变化，请刷新后重试");
        }
    }
    private static String boundedTodoTitle(String title){
        String value="核对并跟进："+Objects.toString(title,"");
        if(value.codePointCount(0,value.length())<=160)return value;
        return value.codePoints().limit(160).collect(StringBuilder::new,StringBuilder::appendCodePoint,StringBuilder::append).toString();
    }
    private static void rollback(Connection c,boolean tx,Throwable failure){
        if(!tx)return;
        try{c.rollback();}catch(Throwable suppressed){failure.addSuppressed(suppressed);}
    }
    private static void restoreAutoCommit(Connection c){
        try{c.setAutoCommit(true);}catch(Throwable ignored){}
    }
    private static void throwChecked(Throwable failure)throws Exception{
        if(failure instanceof RuntimeException e)throw e;
        if(failure instanceof Error e)throw e;
        if(failure instanceof Exception e)throw e;
        throw new RuntimeException(failure);
    }
    private static Map<String,Object> view(Object rowOrId,String uid,String kind,String state,int revision,String title,String payload,
                                            String venue,String resource,long starts,long ends,long expires,String task,
                                            long created,long now,long updated)throws Exception{
        AgentWorkflowPolicy.Validated plan=HttpSupport.json.readValue(payload,AgentWorkflowPolicy.Validated.class);
        var out=new LinkedHashMap<String,Object>();
        out.put("id",rowOrId instanceof Map<?,?> map?Objects.toString(map.get("id")):rowOrId);
        out.put("kind",kind);out.put("state",state);out.put("revision",revision);out.put("title",title);
        out.put("input",plan.input());out.put("result",plan.result());out.put("citations",plan.citations());out.put("trace",plan.trace());
        out.put("sourceMode",Objects.toString(plan.result().getOrDefault("sourceMode","deterministic-fallback")));
        out.put("venue",venue);out.put("resourceKey",resource);out.put("startsAt",starts);out.put("endsAt",ends);
        out.put("expires",expires);out.put("taskId",task);out.put("createdAt",created);out.put("updatedAt",updated);
        out.put("confirmationRequired",true);
        return out;
    }
    private static long now(){return System.currentTimeMillis()/1000;}
    private static long number(Object value){return value instanceof Number n?n.longValue():0;}
    private static int integer(Object value){return value instanceof Number n?n.intValue():0;}
}

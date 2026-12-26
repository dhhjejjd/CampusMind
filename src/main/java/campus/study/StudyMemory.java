package campus.study;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.util.Map;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import static campus.Api.allow;
import static campus.Api.change;
import static campus.Api.rows;

/**
 * Per-student notebook. All times are epoch seconds. The caller supplies the
 * authenticated owner and holds the identity lock until commit or rollback.
 * No HTTP request, model input or calendar data belongs here.
 */
public final class StudyMemory {
    private StudyMemory() {}

    public static final class StaleRevision extends RuntimeException {
        StaleRevision(String message) { super(message); }
    }

    public record Schedule(int stage, long due) {}
    private static final long[] DELAYS = {600, 86400, 3*86400, 7*86400, 14*86400, 30*86400};

    public static Schedule nextReview(Schedule previous, boolean correct, long at) {
        if (!correct) return new Schedule(0, at + DELAYS[0]);
        if (previous != null && at < previous.due()) return previous;
        int stage = previous == null ? 1 : Math.min(previous.stage() + 1, DELAYS.length - 1);
        return new Schedule(stage, at + DELAYS[stage]);
    }

    public static void erase(Connection c,String uid) throws Exception {
        for(String table:List.of("study_memory","study_memory_version")){
            try(var tables=c.getMetaData().getTables(c.getCatalog(),null,table,null)){
                while(tables.next())if(table.equalsIgnoreCase(tables.getString("TABLE_NAME"))){
                    change(c,"DELETE FROM "+table+" WHERE student=?",uid);
                    break;
                }
            }
        }
    }

    public static void checkMemoryOwner(String action,String expected,String uid){
        // Older clients can practice without a memory header, but cannot read or edit the notebook.
        if("variant".equals(action)&&expected==null)return;
        if(Set.of("variant","memory","remember","forget","forgetOne").contains(action))allow(uid.equals(expected));
    }

    // Clearing still rotates the version so delayed writes cannot restore forgotten material.
    private static String initialRevision(String uid){
        // A non-secret concurrency marker. Authorization always uses the authenticated student.
        return UUID.nameUUIDFromBytes(("study-memory/"+uid).getBytes(StandardCharsets.UTF_8)).toString();
    }

    public static String revision(Connection c,String uid)throws Exception{
        var version=rows(c,"SELECT revision FROM study_memory_version WHERE student=?",uid);
        return version.isEmpty()?initialRevision(uid):(String)version.get(0).get("revision");
    }

    public static Map<String,Object> memory(Connection c,String uid,long at)throws Exception{
        return Map.of("now",at,"revision",revision(c,uid),"items",rows(c,
            "SELECT concept,reviewed,due_at,stage FROM study_memory WHERE student=? ORDER BY due_at,concept",uid));
    }

    public static Map<String,Object> removeMemory(Connection c,String uid,String expected,String key,long at)throws Exception {
        StudyBank.variant(key,null); // Exercise keys include and/or, unlike help request topics.
        if(!revision(c,uid).equals(expected)) throw new StaleRevision("复习记录已更新，请重新查看");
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
    public static Map<String,Object> updateMemory(Connection c,String uid,String expected,String key,
                                            String choice,long at)throws Exception{
        if(!revision(c,uid).equals(expected))throw new StaleRevision("复习记录已更新，请重新查看");
        if(key==null){
            change(c,"DELETE FROM study_memory WHERE student=?",uid);
        }else{
            boolean correct=StudyBank.variant(key,choice).get("answer").equals(Integer.valueOf(choice));
            var old=rows(c,"SELECT stage,due_at FROM study_memory WHERE student=? AND concept=?",uid,key);
            Schedule previous=null;
            if(!old.isEmpty()){
                var last=old.get(0);
                previous=new Schedule(((Number)last.get("stage")).intValue(),((Number)last.get("due_at")).longValue());
                change(c,"DELETE FROM study_memory WHERE student=? AND concept=?",uid,key);
            }
            Schedule schedule=nextReview(previous,correct,at);
            change(c,"INSERT INTO study_memory(student,concept,reviewed,due_at,stage) VALUES(?,?,?,?,?)",
                uid,key,at,schedule.due(),schedule.stage());
        }
        return advanceMemory(c,uid,expected,at);
    }
}

package campus.venue;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.sql.Connection;
import java.util.*;
import static campus.Workflow.number;
import static campus.Api.*;

/** All versions involved in a vote. Raw roster and resource rows never reach the clients. */
public final class RoundBinding {
    private RoundBinding() {}

    public static List<String> devices(Connection c, Map<String,Object> e) throws Exception {
        var result=new TreeSet<String>();
        for(var r:rows(c,"SELECT resource_key FROM event_resource WHERE event_id=? AND kind='device' AND starts<=? AND ends>=?",
                e.get("id"),e.get("starts"),e.get("ends"))) {
            String key=r.get("resource_key").toString();
            if(key.matches(RoundCommand.DEVICE)) result.add(key);
        }
        return List.copyOf(result);
    }

    public static String digest(Connection c, Map<String,Object> e, List<String> keys) throws Exception {
        int id=(int)number(e,"id");
        String place=e.get("place").toString();
        long starts=number(e,"starts"), ends=number(e,"ends");
        VenueDirectory.validateCapacity(c,place,number(e,"capacity"));
        Workflow.conflict(c,id,place,starts,ends);
        Workflow.require(devices(c,e).containsAll(keys),"工位未预订");
        var resources=rows(c,"SELECT kind,resource_key,starts,ends FROM event_resource WHERE event_id=? ORDER BY kind,resource_key",id);
        Workflow.require(resources.stream().anyMatch(r->"venue".equals(r.get("kind")) && place.equals(r.get("resource_key"))
                && number(r,"starts")<=starts && number(r,"ends")>=ends),"场馆预订已变化");
        var venue=rows(c,"SELECT id,version,seats,availability FROM campus_venues WHERE name=?",place);
        var shifts=rows(c,"SELECT id,student,duty,starts,ends,stage,revision FROM event_shift WHERE event_id=? ORDER BY id",id);
        var room=rows(c,"SELECT venue,floor_no,room_name FROM event_room WHERE event_id=?",id);
        return Identity.sha(json.writeValueAsString(List.of(id,e.get("owner"),place,e.get("capacity"),starts,ends,
                e.get("gate_user"),keys,venue,room,resources,shifts,Attendance.rule(c,e))));
    }
}

package campus.event;

import campus.access.Accounts;
import campus.access.Identity;
import campus.booking.Workflow;
import campus.community.MoveAnswer;
import campus.community.NoticePlan;
import campus.infra.Jdbc;
import campus.infra.Values;
import campus.venue.VenueAgent;
import campus.venue.VenueDirectory;
import com.baomidou.dynamic.datasource.annotation.DS;
import jakarta.servlet.http.*;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.jdbc.datasource.TransactionAwareDataSourceProxy;
import org.springframework.transaction.annotation.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;

@org.springframework.stereotype.Service
@DS("primary")
public class EventCommands {
    private final DataSource db;
    public EventCommands(DataSource ds){this.db=new TransactionAwareDataSourceProxy(ds);}
    @Transactional(rollbackFor=Exception.class,isolation=Isolation.READ_COMMITTED)
    public Object execute(String path,int id,Identity.User principal,HttpServletRequest req)throws Exception{
        String who=principal.effective();
        allow(!who.isEmpty());
        if(Set.of("/venueSave","/venuePreview").contains(path)){
          try(var c=db.getConnection()){var result=path.equals("/venueSave")?VenueDirectory.save(c,req,who):VenueDirectory.preview(c,req,id,who);return result;}
        }
        if(path.equals("/ack")){
          try(var c=db.getConnection()){
            var receipt=MoveAnswer.submit(c,req,id,principal);
            req.setAttribute("pendingAudit",true);
            return receipt;
          }
        }
        if(path.equals("/cleanup")){
          allow(Accounts.role(who).equals("admin"));String run=req.getParameter("run");
          allow(run!=null && run.matches("QA-[0-9a-f]{32}"));
          try(var c=db.getConnection()){Jdbc.scheduleLock(c);
            for(var row:rows(c,"SELECT id FROM events WHERE title LIKE ? FOR UPDATE",run+"-%")){
              change(c,"DELETE FROM move_previews WHERE event_id=?",row.get("id"));change(c,"DELETE FROM change_receipts WHERE batch IN (SELECT id FROM venue_changes WHERE event_id=?)",row.get("id"));change(c,"DELETE FROM venue_changes WHERE event_id=?",row.get("id"));
              for(String tbl:List.of("attendance_challenge","attendance_receipt","attendance_correction","attendance_rule","campus_time_action","entry_history","tickets","audit_log","notices","outbox"))change(c,"DELETE FROM "+tbl+" WHERE event_id=?",row.get("id"));
              change(c,"DELETE FROM events WHERE id=?",row.get("id"));
            }change(c,"DELETE FROM campus_venues WHERE name LIKE ?",run+"-%");
          }return Map.of("ok",true);
        }
        if(path.equals("/chatJoin")||path.equals("/chatDismiss")){
          try(var c=db.getConnection()){
              var current=Identity.identify(c,req);
              var booking=StudentBooking.confirm(c,req,current,id,path.equals("/chatDismiss"));
              req.setAttribute("pendingAudit",true);
              return booking;
          }
        }
        var receipt=new LinkedHashMap<String,Object>();
        try(var c=db.getConnection()){
            NoticePlan checklist = path.equals("/create") ? NoticePlan.parse(req, principal) : null;
            String summary="";
            if(Set.of("/edit","/move","/approve","/reject","/venueApprove").contains(path)){
              Jdbc.scheduleLock(c);var old=Workflow.event(c,id);summary=old.get("phase")+" v"+old.get("revision")+" "+old.get("place");
            }
            if(path.equals("/venueSubmit"))VenueDirectory.submit(c,req,who,id);
            else if(Set.of("/venueRequest","/venueApprove","/venueRemind").contains(path))VenueAgent.apply(c,req,path,who,id);
            else id=Workflow.apply(c,req,path,who,id);
            if (checklist != null) checklist.attach(c,req,principal,id);
            if(!Set.of("/seen","/read").contains(path))change(c,"INSERT INTO audit_log(event_id,actor,action,at_time) VALUES(?,?,?,?)",id,who,path,Values.now());
            if(!summary.isEmpty()){var after=Workflow.event(c,id);summary+=" → "+after.get("phase")+" v"+after.get("revision")+" "+after.get("place");}
            Identity.audit(c,req,principal,path,String.valueOf(id),"ok",summary.substring(0,Math.min(240,summary.length())));
            change(c,"INSERT INTO outbox(event_id,action) VALUES(?,?)",id,path);
            req.setAttribute("pendingAudit",true);
            req.setAttribute("changedEvent",id);
            receipt.put("ok",true);
            receipt.put("id",id);
            return receipt;
        }
    }
}

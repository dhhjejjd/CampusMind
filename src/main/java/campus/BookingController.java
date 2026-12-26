package campus;

import campus.access.Identity;
import campus.booking.Workflow;
import campus.infra.EnrollmentCheck;
import campus.infra.HttpSupport;
import campus.infra.Values;
import com.baomidou.dynamic.datasource.annotation.DS;
import jakarta.servlet.http.HttpServletRequest;
import java.util.*;
import javax.sql.DataSource;
import org.apache.ibatis.annotations.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.datasource.DataSourceUtils;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.*;
import org.springframework.web.bind.annotation.*;

@Mapper
interface BookingMapper {
    @Select("SELECT state FROM tickets WHERE event_id=#{event} AND student=#{uid}")
    String ticket(@Param("event") int event,@Param("uid") String uid);
    @Insert("INSERT INTO outbox(event_id,action) VALUES(#{event},#{action})")
    int publish(@Param("event") int event,@Param("action") String action);
    @Insert("INSERT INTO audit_log(event_id,actor,action,at_time) VALUES(#{event},#{uid},#{action},#{time})")
    int audit(@Param("event") int event,@Param("uid") String uid,@Param("action") String action,@Param("time") long time);
}
@Service @DS("primary")
class BookingService {
    @FunctionalInterface interface EligibilityCheck { void check(String uid) throws Exception; }
    private static final class RollbackWrapper extends RuntimeException {
        final Exception cause;
        RollbackWrapper(Exception cause){super(cause);this.cause=cause;}
    }
    private final BookingMapper mapper;
    private final DataSource ds;
    private final TransactionTemplate tx;
    private final EligibilityCheck eligibility;
    @Autowired
    BookingService(BookingMapper mapper,DataSource ds,PlatformTransactionManager txManager){
        this(mapper,ds,readCommittedTemplate(txManager),EnrollmentCheck::requireEligible);
    }
    BookingService(BookingMapper mapper,DataSource ds,TransactionTemplate tx,EligibilityCheck eligibility){
        this.mapper=mapper;this.ds=ds;this.tx=tx;this.eligibility=eligibility;
    }
    private static TransactionTemplate readCommittedTemplate(PlatformTransactionManager txManager){
        var template=new TransactionTemplate(txManager);
        template.setIsolationLevel(TransactionDefinition.ISOLATION_READ_COMMITTED);
        return template;
    }
    private Identity.User resolveUser(HttpServletRequest request)throws Exception{
        Identity.User cached=Identity.cached(request);
        if(cached!=null)return cached;
        if(request==null || request.getHeader("Authorization")==null)return Identity.PUBLIC;
        try(var c=ds.getConnection()){
            return Identity.identify(c,request);
        }
    }
    public Map<String,Object> command(int id,String action,HttpServletRequest request)throws Exception{
        // Resolve auth and execute remote RMI eligibility check strictly outside any DB transaction.
        Identity.User u=resolveUser(request);
        HttpSupport.allow("student".equals(u.role()));
        if("join".equals(action))eligibility.check(u.uid());
        try{
            return tx.execute(status->{
                var c=DataSourceUtils.getConnection(ds);
                try{
                    Identity.active.set(u);
                    Workflow.apply(c,request,"/"+action,u.effective(),id);
                    var reply=new LinkedHashMap<String,Object>();reply.put("ok",true);reply.put("id",id);
                    if(!"cancel".equals(action)){String state=mapper.ticket(id,u.uid());if(state!=null)reply.put("ticketState",state);}
                    mapper.audit(id,u.uid(),"/"+action,Values.now());mapper.publish(id,"/"+action);
                    Identity.audit(c,request,u,"/"+action,Integer.toString(id),"ok","");
                    return reply;
                }catch(RuntimeException ex){
                    throw ex;
                }catch(Exception ex){
                    throw new RollbackWrapper(ex);
                }finally{
                    Identity.active.remove();
                    DataSourceUtils.releaseConnection(c,ds);
                }
            });
        }catch(RollbackWrapper ex){
            throw ex.cause;
        }
    }
}
@RestController
public class BookingController {
    private final BookingService service;
    public BookingController(BookingService service){this.service=service;}
    @PostMapping("/api/{action:join|confirm|cancel}")
    public Map<String,Object> write(@PathVariable String action,@RequestParam(defaultValue="1") int id,HttpServletRequest request)throws Exception{
        if(id<=0)throw new IllegalArgumentException();return service.command(id,action,request);
    }
}

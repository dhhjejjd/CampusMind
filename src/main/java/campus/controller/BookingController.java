package campus.controller;



import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.baomidou.dynamic.datasource.annotation.DS;
import jakarta.servlet.http.HttpServletRequest;
import javax.sql.DataSource;
import java.util.*;
import org.apache.ibatis.annotations.*;
import org.springframework.stereotype.Service;
import org.springframework.jdbc.datasource.DataSourceUtils;
import org.springframework.transaction.annotation.Transactional;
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
    private final BookingMapper mapper;
    private final DataSource ds;
    private final Eligibility eligibility;
    BookingService(BookingMapper mapper,DataSource ds,Eligibility eligibility){this.mapper=mapper;this.ds=ds;this.eligibility=eligibility;}
    @Transactional(rollbackFor=Exception.class,isolation=org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
    public Map<String,Object> command(int id,String action,HttpServletRequest request)throws Exception{
        Identity.User u;
        try(var ident=Api.db("primary")){u=Identity.identify(ident,request);}
        Api.allow(u.role().equals("student"));
        if(action.equals("join")){
            Workflow.require(eligibility.eligible(u.uid()),"报名资格不符");
        }
        var c=DataSourceUtils.getConnection(ds);
        try{
            Identity.active.set(u);
            Workflow.apply(c,request,"/"+action,u.effective(),id);
            var reply=new LinkedHashMap<String,Object>();reply.put("ok",true);reply.put("id",id);
            if(!action.equals("cancel")){String state=mapper.ticket(id,u.uid());if(state!=null)reply.put("ticketState",state);}
            mapper.audit(id,u.uid(),"/"+action,Workflow.now());mapper.publish(id,"/"+action);
            Identity.audit(c,request,u,"/"+action,Integer.toString(id),"ok","");
            return reply;
        }finally{Identity.active.remove();DataSourceUtils.releaseConnection(c,ds);}
    }
}
@RestController
public class BookingController {
    private final BookingService service;
    BookingController(BookingService service){this.service=service;}
    @PostMapping("/api/{action:join|confirm|cancel}")
    Map<String,Object> write(@PathVariable String action,@RequestParam(defaultValue="1") int id,HttpServletRequest request)throws Exception{
        if(id<=0)throw new IllegalArgumentException();return service.command(id,action,request);
    }
}

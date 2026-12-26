package campus;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.util.List;
import java.util.Map;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.annotation.TableName;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.dynamic.datasource.annotation.DS;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;

@TableName("events")
class EventRecord {
    @TableId public Integer id;
    public String title;
    public String place;
    public Integer capacity;
}
@Mapper
interface CatalogMapper extends BaseMapper<EventRecord> {
    @Select("SELECT id,title,place,capacity FROM events e WHERE "+PublicCatalog.PUBLISHED+" ORDER BY id")
    List<Map<String,Object>> published();
}
@Service
class CatalogService {
    private final CatalogMapper mapper;
    CatalogService(CatalogMapper mapper){this.mapper=mapper;}
    @DS("slave") @Transactional(readOnly=true)
    public List<Map<String,Object>> history(){return mapper.published();}
    // Invoke on the Spring proxy after the failed replica transaction has unwound.
    @DS("primary") @Transactional(readOnly=true)
    public List<Map<String,Object>> primaryHistory(){return mapper.published();}
}
@RestController
public class CatalogController {
    private final java.util.concurrent.Semaphore emergencyReads = new java.util.concurrent.Semaphore(2);
    private final CatalogService service;
    public static boolean unavailable(Throwable error){
        for(int depth=0;error!=null&&depth<16;depth++,error=error.getCause()){
            if(error instanceof java.sql.SQLTransientConnectionException
                ||error instanceof org.springframework.jdbc.CannotGetJdbcConnectionException
                ||error instanceof java.sql.SQLException sql && sql.getSQLState()!=null
                    && sql.getSQLState().startsWith("08"))return true;
        }
        return false;
    }
    public CatalogController(CatalogService service){this.service=service;}
    @GetMapping("/api/history")
    public ResponseEntity<List<Map<String,Object>>> history(){
        try {
            return ResponseEntity.ok().header("X-Read-Source",Api.LOCAL?"local-h2":"replica").body(service.history());
        } catch(RuntimeException problem) {
            if(!unavailable(problem)||!emergencyReads.tryAcquire())throw problem;
            try{
                return ResponseEntity.ok().header("X-Read-Source","primary")
                        .header("Cache-Control","no-store").body(service.primaryHistory());
            }finally{emergencyReads.release();}
        }
    }
}
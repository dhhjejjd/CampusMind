package campus;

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
}
@RestController
class CatalogController {
    private final CatalogService service;
    CatalogController(CatalogService service){this.service=service;}
    @GetMapping("/api/history")
    ResponseEntity<List<Map<String,Object>>> history(){
        return ResponseEntity.ok().header("X-Read-Source",Api.LOCAL?"local-h2":"replica").body(service.history());
    }
}
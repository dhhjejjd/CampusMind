package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import java.time.*;
import java.time.temporal.TemporalAdjusters;
import java.util.*;
import com.baomidou.dynamic.datasource.annotation.DS;
import org.apache.ibatis.annotations.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@Mapper
interface BoardMetricsMapper {
    @Select("SELECT * FROM (SELECT e.id,e.title,e.place,e.starts,COUNT(CASE WHEN t.state='waiting' THEN 1 END) waiting,"+
        "COUNT(CASE WHEN t.state IN ('booked','in') THEN 1 END) booked,COUNT(CASE WHEN t.state='in' THEN 1 END) arrived "+
        "FROM events e LEFT JOIN tickets t ON t.event_id=e.id WHERE "+PublicCatalog.PUBLISHED+
        " AND e.ends>#{start} AND e.starts<#{end} AND (#{venue}='' OR e.place=#{venue}) GROUP BY e.id,e.title,e.place,e.starts) totals "+
        "ORDER BY CASE #{metric} WHEN 'waiting' THEN waiting WHEN 'booked' THEN booked ELSE arrived END DESC,starts,id LIMIT 5")
    List<Map<String,Object>> series(@Param("start") long start,@Param("end") long end,@Param("venue") String place,@Param("metric") String metric);
}
@Service
class MetricsService {
    private final BoardMetricsMapper mapper;
    MetricsService(BoardMetricsMapper mapper){this.mapper=mapper;}
    @DS("slave") @Transactional(readOnly=true)
    public Map<String,Object> report(String period,String metric,String place){
        if(!Set.of("week","today","nextWeek").contains(period)||!Set.of("waiting","booked","arrived").contains(metric)||place.length()>64)
            throw new IllegalArgumentException();
        ZoneId zone=ZoneId.of("Asia/Shanghai");LocalDate today=LocalDate.now(zone);
        LocalDate start=period.equals("today")?today:today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        if(period.equals("nextWeek"))start=start.plusWeeks(1);
        LocalDate end=start.plusDays(period.equals("today")?1:7);
        var rows=mapper.series(start.atStartOfDay(zone).toEpochSecond(),end.atStartOfDay(zone).toEpochSecond(),place,metric);
        return Map.of("rows",rows,"period",period,"metric",metric,"place",place,"from",start.toString(),"until",end.toString(),"zone",zone.toString(),"asOf",Instant.now().toString());
    }
}
@RestController
public class BoardMetrics {
    private final MetricsService service;
    public BoardMetrics(MetricsService service){this.service=service;}
    @GetMapping("/compat/board-metrics")
    public ResponseEntity<?> report(@RequestParam(defaultValue="week") String period,@RequestParam(defaultValue="waiting") String metric,
                             @RequestParam(defaultValue="") String place){
        return ResponseEntity.ok().header("X-Read-Source",Api.LOCAL?"local-h2":"replica").body(service.report(period,metric,place));
    }
}
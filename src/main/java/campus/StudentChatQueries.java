package campus;

import campus.catalog.PublicCatalog;
import campus.event.StudentBooking;
import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.sql.Connection;
import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.regex.Pattern;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.rows;

/** Read-only campus evidence for a validated single query or list of tasks. */
final class StudentChatQueries {
    private StudentChatQueries() {}

    private static final ZoneId ZONE=ZoneId.of("Asia/Shanghai");
    static final Pattern ORDINAL=Pattern.compile("第\\s*([一二两三四五六123456])\\s*(?:个|场|项|条|次)?");

    private static final String TURNS="SELECT t.seq,t.request_id,t.question,t.reply,t.facts,t.model_name,f.criteria,b.event_id,b.expires,b.status,b.ticket_ref FROM student_chat_turn t LEFT JOIN student_chat_filter f ON f.thread_id=t.thread_id AND f.seq=t.seq LEFT JOIN student_chat_booking b ON b.thread_id=t.thread_id AND b.seq=t.seq WHERE t.thread_id=? ORDER BY t.seq";

    @SuppressWarnings("unchecked")
    static List<Map<String,Object>> history(Connection c,String id)throws Exception{
        var turns=rows(c,TURNS,id);
        for(var turn:turns){
            JsonNode storedFacts=json.readTree(turn.get("facts").toString());
            turn.put("facts",storedFacts);
            var evidence=new ArrayList<Map<String,Object>>();
            if(storedFacts.isArray())for(JsonNode fact:storedFacts)
                evidence.add((Map<String,Object>)(Map<?,?>)json.convertValue(fact,Map.class));
            String storedQuestion=Objects.toString(turn.get("question"),"");
            turn.put("actionCards",AgentActionCards.build(storedQuestion,null,evidence,
                storedQuestion.matches("(?s).*(推荐|适合|换哪|换场|改场|比选|替换).*")));
            Number event=(Number)turn.remove("event_id"),expires=(Number)turn.remove("expires"),ticket=(Number)turn.remove("ticket_ref");
            String status=(String)turn.remove("status");
            if(event!=null)turn.put("booking",StudentBooking.view(event.intValue(),expires.longValue(),status,ticket.longValue()));
            Object criteria=turn.remove("criteria");
            if(criteria!=null)turn.put("filters",json.readTree(criteria.toString()));
        }
        return turns;
    }

    static List<Map<String,Object>> facts(Connection c,String uid,JsonNode plan,String question,List<Map<String,Object>> turns)throws Exception{
        String tool=plan.path("tool").asText();
        if(turns.isEmpty()&&tool.equals("reference"))tool="catalog";var args=new ArrayList<Object>();
        var matcher=ORDINAL.matcher(question);int pos=plan.path("position").asInt();
        if(matcher.find()&&!turns.isEmpty()&&!tool.equals("unsupported")){
            String n=matcher.group(1).replace("两","二");pos="一二三四五六".indexOf(n)+1;if(pos==0)pos=Integer.parseInt(n);tool="reference";
        }
        boolean mine=tool.equals("itinerary");
        String sql="SELECT e.id,e.title,e.place,e.starts,e.ends"+(mine?",t.state":"")+" FROM events e "+
            (mine?"JOIN tickets t ON t.event_id=e.id AND t.student=? ":"")+" WHERE "+PublicCatalog.PUBLISHED;
        if(mine)args.add(uid);
        if(question.matches(".*(刚才那|这一场|这场|那一场|它的|该场).*")&&!turns.isEmpty()&&!tool.equals("unsupported"))tool="reference";
        if(tool.equals("reference")){
            if(turns.isEmpty())return List.of();
            JsonNode prior=(JsonNode)turns.get(turns.size()-1).get("facts");
            if(pos==0&&prior.size()==1)pos=1;
            if(pos<1||pos>prior.size())return List.of();
            sql+=" AND e.id=?";args.add(prior.get(pos-1).path("id").asInt());
        }else if(tool.equals("catalog")||mine){
            LocalDate day=LocalDate.now(ZONE);LocalDate start=null;int days=1;
            String dateFilter=question.contains("明天")?"tomorrow":question.contains("今天")?"today":question.contains("周末")?"weekend":"any";
            switch(dateFilter){
                case "today" -> start=day;
                case "tomorrow" -> start=day.plusDays(1);
                case "weekend" -> {start=day.plusDays((6-day.getDayOfWeek().getValue()+7)%7);if(day.getDayOfWeek()==DayOfWeek.SUNDAY)start=day.minusDays(1);days=2;}
            }
            sql+=" AND e.ends>?";args.add(Instant.now().getEpochSecond());
            if(start!=null){sql+=" AND e.starts>=? AND e.starts<?";args.add(start.atStartOfDay(ZONE).toEpochSecond());args.add(start.plusDays(days).atStartOfDay(ZONE).toEpochSecond());}
            String word=plan.path("keyword").asText("").strip();
            if(!mine&&!word.isEmpty()&&question.contains(word)&&word.length()<=40&& !word.equals("活动")&&!word.equals("校园活动")){
                sql+=" AND (LOCATE(?,e.title)>0 OR LOCATE(?,e.place)>0)";args.add(word);args.add(word);
            }
        }else return List.of();
        var result=rows(c,sql+" ORDER BY e.starts,e.id LIMIT 6",args.toArray());
        for(var r:result)for(String key:List.of("starts","ends"))r.put(key,Instant.ofEpochSecond(((Number)r.get(key)).longValue()).atZone(ZONE).toLocalDateTime().toString().replace('T',' '));
        return result;
    }

    record Bundle(String reply,List<Map<String,Object>> facts){}

    @FunctionalInterface
    interface Progress {
        void checking(String label) throws IOException;
    }

    static Bundle run(Connection c, String uid, List<StudentChat.BatchChoice> tasks,
                      Map<String,String> tools, Progress progress) throws Exception {
        long now=Instant.now().getEpochSecond();
        LocalDate today=Instant.ofEpochSecond(now).atZone(ZONE).toLocalDate();
        var facts=new LinkedHashMap<Integer,Map<String,Object>>();
        var lines=new ArrayList<String>();
        int i=0;
        for(var task:tasks){
            String t=task.tool(),d=task.day();
            String label=(++i)+" · "+tools.get(t)+" · "+(d.equals("不限")?"未结束":d);
            progress.checking(label);
            String sql="SELECT e.id,e.title,e.place,e.starts,e.ends,t.state,e.capacity-(SELECT COUNT(*) FROM tickets p WHERE p.event_id=e.id AND p.state IN ('booked','in','offered')) AS remaining FROM events e LEFT JOIN tickets t ON t.event_id=e.id AND t.student=? WHERE "+PublicCatalog.PUBLISHED+" AND e.ends>?";
            var args=new ArrayList<Object>(List.of(uid,now));
            if(!d.equals("不限")){
                var day=today.plusDays(d.equals("明天")?1:d.equals("后天")?2:0);
                sql+=" AND e.starts>=? AND e.starts<?";
                args.add(day.atStartOfDay(ZONE).toEpochSecond());args.add(day.plusDays(d.equals("未来七天")?7:1).atStartOfDay(ZONE).toEpochSecond());
            }
            switch(t){
                case "waiting" -> {sql+=" AND (t.state='waiting' OR (t.state='offered' AND t.expires>?))";args.add(now);}
                case "schedule" -> sql+=" AND t.state IN ('booked','in')";
                case "available" -> {
                    sql+=" AND t.event_id IS NULL AND e.starts>? AND e.deadline>? AND NOT EXISTS(SELECT 1 FROM attendance_rule a WHERE a.event_id=e.id AND a.register_at>?) AND e.capacity>(SELECT COUNT(*) FROM tickets p WHERE p.event_id=e.id AND p.state IN ('booked','in','offered')) AND NOT EXISTS(SELECT 1 FROM tickets b JOIN events x ON x.id=b.event_id WHERE b.student=? AND x.phase='live' AND (b.state IN ('booked','in') OR (b.state='offered' AND b.expires>?)) AND x.starts<e.ends AND x.ends>e.starts)";
                    args.addAll(List.of(now,now,now,uid,now));
                }
            }
            var data=rows(c,sql+" ORDER BY e.starts,e.id LIMIT 4",args.toArray());
            lines.add(label+(data.size()>3?"（前 3 场）":""));
            if(data.isEmpty())lines.add("暂无符合条件的记录");
            for(var row:data.stream().limit(3).toList()){
                int id=((Number)row.get("id")).intValue();
                String note=switch(t){
                    case "schedule" -> "已确认";
                    case "waiting" -> "waiting".equals(row.get("state"))?"候补中":"已获邀请，请及时查看票夹";
                    default -> "余 "+Math.max(0,((Number)row.get("remaining")).intValue())+" 席";
                };
                for(String k:List.of("starts","ends"))row.put(k,Instant.ofEpochSecond(((Number)row.get(k)).longValue()).atZone(ZONE).toLocalDateTime().toString().replace('T',' '));
                lines.add("• "+row.get("starts")+"  "+row.get("title")+" · "+row.get("place")+" · "+note);
                row.remove("state");row.remove("remaining");
                if(facts.size()<6)facts.putIfAbsent(id,row);
            }
            if(t.equals("available"))lines.add("已排除与已确认行程及有效邀请重叠的场次。候选之间未排冲突，资格以报名预览为准。");
        }
        return new Bundle(String.join("\n",lines),new ArrayList<>(facts.values()));
    }
}

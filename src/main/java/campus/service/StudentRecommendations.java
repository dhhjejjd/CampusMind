package campus.service;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.sql.Connection;
import java.time.*;
import java.util.*;
import java.util.regex.*;
import static campus.config.Api.*;

public final class StudentRecommendations {
    public static final ZoneId ZONE=ZoneId.of("Asia/Shanghai");
    private static final Map<String,String> TOPICS=Map.of(
        "运动","运动|体育|跑步|篮球|田径|配速|接力|羽毛球","摄影","摄影|影像|拍摄|相机",
        "阅读","读书|阅读|文学|馆藏|书评","艺术","艺术|音乐|舞蹈|绘画|展览",
        "科技","科技|科学|工程|科普|机器人|编程","公益","公益|志愿");
    private static final Pattern REF=Pattern.compile("第([一二两三四五六1-6])(?:个|场|项)?");
    public record Result(List<Map<String,Object>> facts,ObjectNode filters,String summary){}
    public static boolean follow(String q){
        return q.matches(".*(换成|改成|换到|只看|换个|不限|也可以|也行|为什么|为啥|理由|适合我|今天|明天|后天|周末|上午|下午|晚上|冲突|对比|比较|第[一二三四五六1-6]|这场|那场|刚才那|有没有别的|有余位|有空位|不限名额|今晚|全天).*");
    }
    public static boolean starts(String q){return q.contains("推荐")||q.contains("适合我");}
    public static boolean detail(String q){return REF.matcher(q).find()||q.matches(".*(这场|那场|刚才那|为什么|为啥|理由|对比|比较).*");}
    public static int ordinal(String s){int i="一二三四五六".indexOf(s.replace("两","二"));return i<0?Integer.parseInt(s):i+1;}
    public static String topic(String s){return TOPICS.keySet().stream().sorted().filter(k->Pattern.compile(TOPICS.get(k)).matcher(s).find()).findFirst().orElse("");}
    public static long num(Map<String,Object> r,String k){return ((Number)r.get(k)).longValue();}
    public static boolean overlap(long a,long b,long x,long y){return a<y&&x<b;}
    public static String stamp(long t){return Instant.ofEpochSecond(t).atZone(ZONE).toLocalDateTime().toString().replace('T',' ');}
    private static void filters(ObjectNode f,String q,LocalDate today,List<Map<String,Object>> places){
        String stripped=q;
        for(var row:places)stripped=stripped.replace(row.get("place").toString(),"");
        String interest=topic(stripped);
        if(!interest.isEmpty())f.put("topic",interest);
        if(q.matches(".*(不限主题|主题不限|不限兴趣).*"))f.remove("topic");
        for(var row:places){String place=row.get("place").toString();if(q.contains(place)){f.put("place",place);break;}}
        if(q.matches(".*(不限场馆|场馆不限|不限地点).*"))f.remove("place");
        LocalDate date=null;int days=1;
        if(q.contains("后天"))date=today.plusDays(2);
        else if(q.contains("明天"))date=today.plusDays(1);
        else if(q.contains("今天")||q.contains("今晚"))date=today;
        else if(q.contains("周末")){date=today.plusDays(6-today.getDayOfWeek().getValue());days=2;}
        var iso=Pattern.compile("(?<![0-9])([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])").matcher(q);
        if(iso.find()){try{date=LocalDate.parse(iso.group(1));}catch(DateTimeException e){f.put("date","无效日期");}days=1;}
        if(date!=null){f.put("date",date.toString());f.put("days",days);}
        if(q.contains("不限日期")||q.contains("不限时间")||q.contains("日期不限"))f.remove("date");
        for(String period:List.of("上午","下午","晚上"))if(q.contains(period))f.put("period",period);
        if(q.contains("今晚"))f.put("period","晚上");
        if(q.contains("全天")||q.contains("不限时段")||q.contains("不限时间"))f.remove("period");
        if(q.matches(".*(有余位|有空位|有名额|不用候补|不要候补).*"))f.put("seat",true);
        if(q.matches(".*(含候补|候补也|包括候补|不限名额).*"))f.remove("seat");
    }
    private static boolean matches(ObjectNode f,Map<String,Object> r,String topic,long free){
        if(f.has("topic")&&!f.path("topic").asText().equals(topic))return false;
        if(f.has("place")&&!f.path("place").asText().equals(r.get("place")))return false;
        if(f.path("seat").asBoolean()&&free==0)return false;
        var time=Instant.ofEpochSecond(num(r,"starts")).atZone(ZONE);var date=time.toLocalDate();
        if(f.has("date")){
            if("无效日期".equals(f.path("date").asText()))return false;
            var start=LocalDate.parse(f.path("date").asText());
            if(date.isBefore(start)||!date.isBefore(start.plusDays(f.path("days").asInt(1))))return false;
        }
        int h=time.getHour();
        return switch(f.path("period").asText()){case "上午" -> h<12;case "下午" -> h>=12&&h<18;case "晚上" -> h>=18;default -> true;};
    }
    public record Preference(String interest,int minutes,boolean paused){
        public static Preference read(String interest,String gap,String pause){
            if(!"0".equals(pause))return new Preference("",0,true);
            String valid=interest!=null&&Set.of("羽毛球","讲座","阅读","摄影","音乐","志愿","运动","能源","检索","科技","社团","校园").contains(interest)?interest:"";
            int minutes=gap!=null&&Set.of("0","15","30","60").contains(gap)?Integer.parseInt(gap):0;
            return new Preference(valid,minutes,false);
        }
        public boolean likes(String title){
            if(paused||interest.isEmpty())return false;
            return title.contains(interest)||switch(interest){
                case "能源" -> title.contains("风力");
                case "检索" -> title.contains("馆藏");
                case "音乐" -> title.matches(".*(乐队|演出).*");
                case "社团" -> title.contains("招新");
                case "讲座" -> title.matches(".*(论坛|青年学术).*");
                case "志愿" -> title.matches(".*(公益|环保).*");
                default -> interest.equals(topic(title));
            };
        }
    }
    public static Result query(Connection c,String uid,String q,List<Map<String,Object>> history,long now)throws Exception{
        return query(c,uid,q,history,now,new Preference("",0,false));
    }
    public static Result query(Connection c,String uid,String q,List<Map<String,Object>> history,long now,Preference pref)throws Exception{
        var previous=history.isEmpty()?Map.<String,Object>of():history.get(history.size()-1);
        var saved=previous.get("filters");
        ObjectNode f=follow(q)&&saved instanceof ObjectNode?((ObjectNode)saved).deepCopy():json.createObjectNode();
        List<Integer> references=new ArrayList<>();
        boolean ref=detail(q)&&previous.get("facts") instanceof JsonNode;
        if(ref){
            JsonNode last=(JsonNode)previous.get("facts");var m=REF.matcher(q);
            while(m.find()){int pos=ordinal(m.group(1));if(pos>last.size())return new Result(List.of(),f,"上轮没有第 "+pos+" 场。请从上轮结果中选择。");int id=last.get(pos-1).path("id").asInt();if(!references.contains(id))references.add(id);}
            if(references.isEmpty()&&last.size()==1)references.add(last.get(0).path("id").asInt());
            if(references.isEmpty())return new Result(List.of(),f,"你想看上轮的哪一场？可以输入“为什么推荐第二场”。");
        }else filters(f,q,Instant.ofEpochSecond(now).atZone(ZONE).toLocalDate(),rows(c,"SELECT name AS place FROM campus_venues ORDER BY LENGTH(name) DESC,name"));
        boolean personalized=num(rows(c,"SELECT personalized FROM identities WHERE uid=?",uid).get(0),"personalized")==1;
        var schedule=rows(c,"SELECT e.id,e.starts,e.ends,t.state FROM events e JOIN tickets t ON t.event_id=e.id WHERE t.student=? AND e.phase='live' AND e.ends>? AND (t.state IN ('in','booked') OR (t.state='offered' AND t.expires>?))",uid,now,now);
        var affinity=new HashMap<String,Integer>();
        if(personalized&&!pref.paused()){
            var historyRows=rows(c,"SELECT e.title FROM tickets t JOIN events e ON e.id=t.event_id WHERE t.student=? AND t.state IN ('booked','in') AND e.phase IN ('live','ended') AND "+PublicCatalog.VISIBLE,uid);
            for(var r:historyRows){String tag=topic(r.get("title").toString());if(!tag.isEmpty())affinity.merge(tag,1,Integer::sum);}
        }
        var args=new ArrayList<Object>();args.add(uid);
        String sql="SELECT e.id,e.title,e.place,e.starts,e.ends,e.capacity,e.deadline,COALESCE(a.register_at,0) opens, t.state mine,(SELECT COUNT(*) FROM tickets p WHERE p.event_id=e.id AND p.state IN ('booked','offered','in')) occupied FROM events e LEFT JOIN attendance_rule a ON a.event_id=e.id LEFT JOIN tickets t ON t.event_id=e.id AND t.student=? WHERE "+PublicCatalog.PUBLISHED;
        if(ref){sql+=" AND e.id IN ("+String.join(",",Collections.nCopies(references.size(),"?"))+")";args.addAll(references);}
        else{sql+=" AND e.deadline>? AND COALESCE(a.register_at,0)<=? AND t.id IS NULL";args.add(now);args.add(now);}
        var found=new ArrayList<Map<String,Object>>();
        for(var r:rows(c,sql,args.toArray())){
            int id=(int)num(r,"id");long start=num(r,"starts"),end=num(r,"ends"),free=Math.max(0,num(r,"capacity")-num(r,"occupied"));
            String tag=topic(r.get("title").toString());boolean conflict=schedule.stream().anyMatch(v->num(v,"id")!=id&&overlap(start,end,num(v,"starts"),num(v,"ends")));
            long buffer=pref.minutes()*60L;
            boolean tight=!conflict&&buffer>0&&schedule.stream().anyMatch(v->num(v,"id")!=id&&overlap(start-buffer,end+buffer,num(v,"starts"),num(v,"ends")));
            if(!ref&&(start<=now||conflict||tight||!matches(f,r,tag,free)))continue;
            boolean liked=pref.likes(r.get("title").toString());
            int preference=affinity.getOrDefault(tag,0);var result=new LinkedHashMap<String,Object>();
            for(String k:List.of("id","title","place"))result.put(k,r.get(k));
            result.put("starts",stamp(start));result.put("ends",stamp(end));result.put("epoch",start);result.put("free",free);
            result.put("conflict",conflict||tight);result.put("registered",r.get("mine")!=null);
            result.put("schedule",conflict?"与本人已确认或预留的行程重叠":tight?"转场不足 "+pref.minutes()+" 分钟":buffer>0?"与已确认及预留行程间隔至少 "+pref.minutes()+" 分钟":"与本人已确认或预留的行程无重叠");
            String basis=liked?"符合你保存的兴趣「"+pref.interest()+"」":preference>0?"与本人已报名或到场的 "+preference+" 场"+tag+"活动同主题":f.has("topic")?"符合本轮选择的"+f.path("topic").asText()+"主题":"按当前名额与开始时间排序";
            result.put("reason",basis);result.put("checked",stamp(now));result.put("open",num(r,"opens")<=now&&now<num(r,"deadline"));
            result.put("score",(liked?15:0)+Math.min(4,preference)*3+(free>0?30:0));found.add(result);
        }
        found.sort(ref?Comparator.comparingInt(v->references.indexOf((int)num(v,"id"))):
            Comparator.<Map<String,Object>>comparingLong(v->-num(v,"score")).thenComparingLong(v->num(v,"epoch")).thenComparingLong(v->num(v,"id")));
        var top=found.subList(0,Math.min(6,found.size()));for(var r:top)r.remove("score");
        String summary=ref?(top.size()==references.size()?"已重新核对所选场次的时间、名额和本人行程。":"部分场次已不可见，请重新查询。"):
            top.isEmpty()?"当前条件下没有可推荐的场次。可以换一个日期，或放宽主题、场馆和时段条件。":
            "找到 "+found.size()+" 场报名窗口内且符合行程条件的活动，列出前 "+top.size()+" 场。";
        if(!ref)summary+=pref.paused()?" 本次未使用兴趣、历史偏好或转场设置。":" "+(pref.interest().isEmpty()?"":"优先兴趣："+pref.interest()+"。")+"转场预留 "+pref.minutes()+" 分钟。有余位的场次优先。";
        return new Result(top,f,summary);
    }
}

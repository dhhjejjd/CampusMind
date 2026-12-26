package campus;

import campus.access.Identity;
import campus.booking.Attendance;
import campus.catalog.PublicCatalog;
import campus.event.StudentRecommendations;
import campus.infra.Values;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.net.http.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.Semaphore;
import static campus.infra.HttpSupport.json;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;

/** Read-only work queues. Roles and delegated scopes are resolved from the authenticated session. */
public final class WorkAssistant {
    private static final Map<String,List<String>> TOOLS=Map.of(
        "club",List.of("draft","rejected","pending","live","waiting","detail"),
        "admin",List.of("pending","live","waiting","detail"),
        "gate",List.of("live","arrived","detail"));
    private static final Map<String,String> LABEL=Map.of("draft","待完善草稿","rejected","退回待修改","pending","待审批场次","live","已发布场次","waiting","有候补的场次","arrived","累计签到人数","detail","场次详情");
    private static final Semaphore SLOTS=new Semaphore(2);
    private static final HttpClient HTTP=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private static String simple(String q){
        if(q.matches(".*(退回|驳回|待修改).*"))return "rejected";
        if(q.matches(".*(草稿|未提交|(?:未|没|没有)(?:递交|提交)).*"))return "draft";
        if(q.matches(".*(待审|待批|等审批|待处理的申请|申请.*等.*(?:点头|同意)|还没审完).*"))return "pending";
        if(q.contains("候补"))return "waiting";
        if(q.matches(".*(累计签到|签到人数|到场人数|有人到场|已有签到|已经有人签到).*"))return "arrived";
        if(q.matches(".*(已发布|已授权|可核验|对外招人|负责.*验票).*"))return "live";
        return "";
    }
    private static String infer(String q,List<String> allowed)throws Exception{
        if(!SLOTS.tryAcquire())throw new IOException();
        try{
            var options=new LinkedHashMap<String,String>();
            for(String key:allowed)if(!key.equals("detail"))options.put(LABEL.get(key),key);
            options.put("以上都不适用","unsupported");
            var schema=Map.of("type","object","properties",Map.of("tool",Map.of("type","string","enum",options.keySet())),"required",List.of("tool"),"additionalProperties",false);
            String role=allowed.contains("draft")?"活动组织者":allowed.contains("arrived")?"门口的签到员":"负责审批的校方人员";
            String guide="读懂校园工作人员的口语，把问题映射到最符合的一个中文选项。当前用户是"+role+"。只选类别，不要回答问题。"
                +"草稿是组织者尚未递交的策划；待审批是已经提交正在等学校同意的申请，两者不同。"
                +"已发布表示开放招募、已经上线；对签到员来说，它也表示自己负责验票或值班的场次。"
                +"有候补是有人排队等待空出的席位，与审批没有关系。累计签到人数表示实际上到场进门的人数，不等于报名人数。"
                +"例：想知道哪几个方案还留在编辑箱，选待完善草稿；想查校方还要处理的审批，选待审批场次；"
                +"想看排队递补的活动，选有候补的场次；想了解检票口已通过人数，选累计签到人数。"
                +"只有所需类别超出可用选项、请求实际修改业务、或完全无关时才选以上都不适用。";
            var messages=List.of(Map.of("role","system","content",guide),Map.of("role","user","content","可用选项："+options.keySet()+"。我的问题："+q));
            var body=Map.of("model",StudentChat.MODEL,"messages",messages,"temperature",0,"max_tokens",32,"response_format",Map.of("type","json_schema","json_schema",Map.of("name","work_queue","strict",true,"schema",schema)));
            var r=HTTP.send(StudentChat.modelRequest(body),HttpResponse.BodyHandlers.ofString());if(r.statusCode()!=200)throw new IOException();
            return options.getOrDefault(json.readTree(CloudGateway.content(r.body())).path("tool").asText(),"unsupported");
        }finally{SLOTS.release();}
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        if(!"POST".equals(req.getMethod())){res.setStatus(405);return;}
        try(var c=db(req,"primary")){
            var user=Identity.identify(c,req);var allowed=TOOLS.get(user.role());
            if(allowed==null)throw new SecurityException();
            String q=Objects.toString(req.getParameter("q"),"").strip();
            if(q.isEmpty()||q.length()>300||Identity.CREDENTIAL.matcher(q).find())throw new IllegalArgumentException();
            String tool=simple(q),source="工作台查询";int id=0;
            var reference=java.util.regex.Pattern.compile("第([一二两三四五六1-6])(?:场|个|项)").matcher(q);
            boolean ordinal=reference.find();
            boolean follow=q.matches(".*(这场|该场|这项活动|刚才那场|它的|这个活动|上次那场).*");
            if(ordinal||follow){
                String refs=Objects.toString(req.getParameter("refs"),"");
                if(!refs.matches("[1-9][0-9]{0,8}(,[1-9][0-9]{0,8}){0,5}"))throw new IllegalArgumentException();
                int pos=ordinal?StudentRecommendations.ordinal(reference.group(1)):1;String[] ids=refs.split(",");
                if(!ordinal&&ids.length>1){
                    output(res,Map.of("rows",List.of(),"summary","上次有多场活动，请说明第几场，或点击对应场次的重新核对。","source",source));return;
                }
                if(pos>ids.length)throw new IllegalArgumentException();id=Integer.parseInt(ids[pos-1]);tool="detail";
            }
            if(q.matches(".*(帮我批准|直接批准|替我签到|给我票码|生成.*码|替我发布|导出名单|手机号|学生名单).*"))tool="unsupported";
            String day=q.contains("明天")?"明天":q.contains("今天")?"今天":q.contains("本周")?"本周":"";
            String selectedPlace="";
            String previous=Objects.toString(req.getParameter("previous"),"");
            String lastPlace=Objects.toString(req.getParameter("place"),"");
            String validPlace="";
            for(var v:rows(c,"SELECT name FROM campus_venues ORDER BY LENGTH(name) DESC")){
                String name=v.get("name").toString();
                if(selectedPlace.isEmpty()&&q.contains(name))selectedPlace=name;
                if(name.equals(lastPlace))validPlace=name;
            }
            boolean clearDay=q.matches(".*(不限日期|所有日期|不限时间).*");
            boolean clearPlace=q.matches(".*(不限场馆|全部场馆|所有场馆).*");
            boolean refine=allowed.contains(previous)&&!previous.equals("detail")&&id==0&&
                (clearDay||clearPlace||!day.isEmpty()||!selectedPlace.isEmpty())&&
                (q.replace(day,"").replace(selectedPlace,"").matches("(那|改成|换到|只看|换成|再看|在|不限日期|所有日期|不限时间|不限场馆|全部场馆|所有场馆|的|呢|吧|[，,？? ]+)*"));
            if(refine){
                tool=previous;
                String lastDay=Objects.toString(req.getParameter("day"),"");
                if(day.isEmpty()&&!clearDay&&Set.of("今天","明天","本周").contains(lastDay))day=lastDay;
                if(selectedPlace.isEmpty()&&!clearPlace)selectedPlace=validPlace;
                source="沿用上轮筛选";
            }
            if(tool.isEmpty()){
                tool="unsupported";source="快捷查询";
            }
            if(!allowed.contains(tool)||(tool.equals("detail")&&id==0)){
                output(res,Map.of("rows",List.of(),"summary","可查询："+String.join("、",allowed.stream().filter(k->!k.equals("detail")).map(LABEL::get).toList())+"。办理业务请进入对应工作台。","source",source));return;
            }
            var args=new ArrayList<Object>();String where=PublicCatalog.VISIBLE;
            if(user.role().equals("admin")&&!user.scope().isEmpty()){where+=" AND e.id=?";args.add(Integer.parseInt(user.scope()));}
            if(user.role().equals("club")){where+=" AND e.owner=?";args.add(user.effective());}
            if(user.role().equals("gate")){
                where+=" AND e.phase='live'";
                if(user.scope().isEmpty()){where+=" AND e.gate_user=?";args.add(user.uid());}
                else{where+=" AND e.id=?";args.add(Integer.parseInt(user.scope()));}
            }
            if(id!=0){where+=" AND e.id=?";args.add(id);}
            else{where+=" AND e.phase=?";args.add(Set.of("arrived","waiting").contains(tool)?"live":tool);}
            var today=LocalDate.now(StudentRecommendations.ZONE);
            LocalDate from=switch(day){
                case "明天" -> today.plusDays(1);
                case "今天" -> today;
                case "本周" -> today.minusDays(today.getDayOfWeek().getValue()-1);
                default -> null;
            };
            if(from!=null){
                where+=" AND e.starts<? AND e.ends>?";args.add(from.plusDays(day.equals("本周")?7:1).atStartOfDay(StudentRecommendations.ZONE).toEpochSecond());args.add(from.atStartOfDay(StudentRecommendations.ZONE).toEpochSecond());
            }
            if(!selectedPlace.isEmpty()){where+=" AND e.place=?";args.add(selectedPlace);}
            var list=rows(c,"SELECT e.id,e.title,e.place,e.starts,e.ends,e.phase,COUNT(CASE WHEN t.state='in' THEN 1 END) arrived,COUNT(CASE WHEN t.state='waiting' THEN 1 END) waiting FROM events e LEFT JOIN tickets t ON e.id=t.event_id WHERE "+where+
                " GROUP BY e.id,e.title,e.place,e.starts,e.ends,e.phase"+(tool.equals("waiting")?" HAVING COUNT(CASE WHEN t.state='waiting' THEN 1 END)>0":tool.equals("arrived")&&q.matches(".*(有人到场|已有签到|已经有人签到).*")?" HAVING COUNT(CASE WHEN t.state='in' THEN 1 END)>0":"")+
                " ORDER BY "+(tool.equals("waiting")?"waiting DESC,":tool.equals("arrived")?"arrived DESC,":"")+"e.starts,e.id LIMIT 6",args.toArray());
            long now=Values.now();
            for(var row:list){
                int eventId=((Number)row.get("id")).intValue();
                var match=rows(c,"SELECT * FROM events WHERE id=?",eventId);
                if(match.isEmpty())throw new IllegalArgumentException();
                var e=match.get(0);
                if(user.role().equals("gate")){
                    if(!Attendance.worker(user,e)||!"live".equals(e.get("phase")))throw new SecurityException();
                    var rule=Attendance.rule(c,e);
                    row.put("entrance",rule.entrance());
                    row.put("window",rule.mode().equals("closed")?"已关闭":now<rule.start()?"待开放":now>=rule.stop()?"已截止":"核验中");
                    row.put("start",rule.start());row.put("stop",rule.stop());
                }else{
                    row.put("capacity",e.get("capacity"));
                    if(Set.of("pending","rejected","draft").contains(e.get("phase"))){
                        var notes=rows(c,"SELECT body FROM notices WHERE event_id=? AND student=? AND body LIKE '审批退回：%' ORDER BY id DESC LIMIT 1",eventId,e.get("owner"));
                        if(!notes.isEmpty())row.put("note",notes.get(0).get("body"));
                        var overlap=rows(c,"SELECT id FROM events WHERE id<>? AND place=? AND phase IN ('pending','live') AND starts<? AND ends>? LIMIT 1",eventId,e.get("place"),e.get("ends"),e.get("starts"));
                        row.put("review",Values.number(e,"deadline")<=now?"报名截止时间已过":!overlap.isEmpty()?"存在同场馆时段重叠":"未发现同场馆时段重叠");
                    }
                }
            }
            if(!user.equals(Identity.identify(c,req)))throw new SecurityException();
            output(res,Map.of("rows",list,"tool",tool,"day",day,"place",selectedPlace,"source",source,"summary",(from==null?"":from+" 起"+(day.equals("本周")?"一周":"一天")+" · ")+(selectedPlace.isEmpty()?"":selectedPlace+" · ")+(list.isEmpty()?"当前权限范围内没有匹配场次。":LABEL.get(tool)+"，显示 "+list.size()+" 场（最多六场）。"),"asOf",Instant.now().toString()));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","当前身份无权查看该工作区"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error","请提供有效问题，或从上一轮结果中选择场次"));}
        catch(Exception ex){res.setStatus(503);output(res,Map.of("error","工作台查询暂时不可用"));}
    }
}

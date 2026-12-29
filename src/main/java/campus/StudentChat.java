package campus;

import campus.access.Identity;
import campus.catalog.PublicCatalog;
import campus.event.StudentBooking;
import campus.event.StudentRecommendations;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.*;
import java.net.http.*;
import java.sql.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.Semaphore;
import java.util.regex.Pattern;
import static campus.StudentChatPlanner.answer;
import static campus.StudentChatQueries.ORDINAL;
import static campus.StudentChatQueries.history;
import static campus.infra.HttpSupport.json;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;

/** Shared streaming dialogue. Work plans only propose navigation, never issue approval credentials. */
public final class StudentChat {
    private static final Semaphore CAPACITY=new Semaphore(2);
    private static final Pattern WRITE_CLAIM=Pattern.compile(
        "(?:我|本助手)(?:已经|已|刚刚|成功)(?:(?:完成|办理)?(?:帮你|替你|为你)?|(?:帮你|替你|为你)(?:完成|办理)?)(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改)了?"+
        "|(?:^|[。！？；\\n])\\s*(?:已经?|已|刚刚|成功)(?:(?:完成|办理)?(?:为你|帮你|替你)|(?:为你|帮你|替你)(?:完成|办理)?)(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改)了?"+
        "|(?:^|[。！？；\\n])\\s*(?:我)?(?:帮你|替你|为你)(?:完成|办理)?(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改)了"+
        "|(?:^|[。！？；\\n])\\s*已经?(?:报名|退票|取消报名|签到|提交|审批|批准|删除|修改)了?"+
        "|(?:我|本助手)已经?(?:把|将)(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改).{0,6}(?:完成|办理|提交|取消|修改|删除)(?:好|完)?了?"+
        "|(?:^|[。！？；\\n])\\s*(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改)(?:已经?|已|刚刚|成功)(?:(?:成功)?(?:完成|办理|处理|通过|提交)|成功)了?(?!后|前|时|的|者|情况|条件)"+
        "|(?:^|[。！？；\\n])\\s*(?:已经?|已|刚刚|成功)(?:成功)?(?:完成|办理|处理)(?:了)?(?:报名|退票|取消报名|签到|提交|审批|批准|发布|删除|修改)了?");
    public static final String MODEL=CloudGateway.model;
    private static final String THREADS="SELECT id,title,revision,updated_at FROM student_chat_thread WHERE owner_uid=? ORDER BY updated_at DESC,id";
    public record ReadChoice(String tool,String keyword,String day,int position){}
    public record BatchChoice(String tool,String day){}
    private static final class Problem extends Exception {
        final int status;
        Problem(int status,String message){super(message);this.status=status;}
    }
    private static String owner(Connection c,HttpServletRequest req)throws Exception{
        Identity.User user;
        try{user=Identity.identify(c,req);}catch(SecurityException e){throw new Problem(403,"请重新登录");}
        if(!"student".equals(user.role()))throw new Problem(403,"需要学生身份");
        return user.uid();
    }
    private static String uuid(String s)throws Problem{
        try{return UUID.fromString(s).toString();}catch(Exception e){throw new Problem(400,"对话标识无效");}
    }
    private static int revision(Connection c,String id,String uid)throws Exception{
        var result=rows(c,"SELECT revision FROM student_chat_thread WHERE id=? AND owner_uid=?",id,uid);
        if(result.isEmpty())throw new Problem(404,"找不到这段对话");
        return ((Number)result.get(0).get("revision")).intValue();
    }
    public static HttpRequest modelRequest(Map<String,Object> body)throws Exception{
        return CloudGateway.request(body);
    }
    public static ReadChoice checkedReadPlan(JsonNode selected){
        if(selected==null||!selected.isObject()||selected.size()!=4
                ||!selected.has("tool")||!selected.has("keyword")||!selected.has("day")||!selected.has("position")
                ||!selected.get("tool").isTextual()||!selected.get("keyword").isTextual()
                ||!selected.get("day").isTextual()||!selected.get("position").isInt())return null;
        String tool=selected.get("tool").asText(),keyword=selected.get("keyword").asText(),day=selected.get("day").asText();
        int position=selected.get("position").asInt();
        if(!Set.of("catalog","reference","itinerary","recommend","general","unsupported").contains(tool)
                ||keyword.length()>100||!Set.of("any","today","tomorrow","weekend").contains(day)
                ||position<0||position>6)return null;
        return new ReadChoice(tool,keyword,day,position);
    }
    public static JsonNode checkedPlanNode(JsonNode selected){
        var choice=checkedReadPlan(selected);
        if(choice==null)return null;
        var normalized=json.createObjectNode();
        normalized.put("tool",choice.tool()).put("keyword",choice.keyword()).put("day",choice.day()).put("position",choice.position());
        return normalized;
    }
    public static List<BatchChoice> checkedTasks(JsonNode envelope,Map<String,String> tools,List<String> dates){
        if(envelope==null||!envelope.isObject()||envelope.size()!=1||!envelope.has("tasks"))return null;
        var tasks=envelope.get("tasks");
        if(!tasks.isArray()||tasks.size()<2||tasks.size()>4)return null;
        var allowedDays=Set.copyOf(dates);
        var seen=new HashSet<String>();
        var result=new ArrayList<BatchChoice>();
        for(var task:tasks){
            if(!task.isObject()||task.size()!=2||!task.has("tool")||!task.has("day")
                    ||!task.get("tool").isTextual()||!task.get("day").isTextual())return null;
            String tool=task.get("tool").asText(),day=task.get("day").asText();
            if(!tools.containsKey(tool)||!allowedDays.contains(day)||!seen.add(tool+day))return null;
            result.add(new BatchChoice(tool,day));
        }
        return List.copyOf(result);
    }
    private static JsonNode plan(List<Map<String,Object>> turns, String q) throws Exception {
        var selected = StudentChatPlanner.selectReadTool(turns, q);
        var checked = checkedPlanNode(selected);
        return checked != null ? checked : json.createObjectNode().put("tool","general");
    }
    private static void frame(HttpServletResponse res,String type,Object data)throws IOException{
        var out=res.getWriter();out.println(json.writeValueAsString(Map.of("type",type,"data",data)));out.flush();
    }
    static String campusFactsReply(List<Map<String,Object>> facts){
        if(facts==null||facts.isEmpty())return "没有找到对应记录。";
        var reply=new StringBuilder("本轮查询到 ").append(facts.size()).append(" 条记录：");
        int index=0;
        for(var fact:facts){
            if(index>=6)break;
            reply.append("\n").append(++index).append(". ");
            boolean present=false;
            for(String key:List.of("title","place")){
                String value=safeFact(fact.get(key));
                if(!value.isEmpty()){if(present)reply.append(" · ");reply.append(value);present=true;}
            }
            String starts=safeFact(fact.get("starts")),ends=safeFact(fact.get("ends"));
            if(!starts.isEmpty()){
                if(present)reply.append(" · ");
                reply.append("开始 ").append(starts);
                if(!ends.isEmpty())reply.append("，结束 ").append(ends);
                present=true;
            }
            String state=factState(fact.get("state"));
            if(!state.isEmpty()){if(present)reply.append(" · ");reply.append(state);}
        }
        return reply.toString();
    }
    private static String safeFact(Object raw){
        if(raw==null)return "";
        String value=String.valueOf(raw).replaceAll("[\\p{Cc}\\p{Cf}]"," ").replaceAll("\\s+"," ").strip();
        return value.length()<=160?value:value.substring(0,160)+"…";
    }
    private static String factState(Object raw){
        return switch(safeFact(raw)){
            case "booked","in" -> "已确认";
            case "waiting" -> "候补中";
            case "offered" -> "已获邀请，请及时查看票夹";
            default -> "";
        };
    }
    static boolean claimsWrite(String reply){
        return reply!=null&&WRITE_CLAIM.matcher(reply).find();
    }
    private static StudentChatQueries.Bundle runTasks(Connection c, String uid, String q, HttpServletResponse res)
            throws Exception {
        var tools=Map.of("events","活动查询","schedule","已确认行程","waiting","候补状态","available","可选活动");
        var dates=List.of("不限","今天","明天","后天","未来七天");
        frame(res,"status","正在拆分查询任务");
        var payload = StudentChatPlanner.selectTasks(q, tools, dates);
        var tasks = checkedTasks(payload, tools, dates);
        if (tasks == null) return new StudentChatQueries.Bundle(
            "请分别说明要查的活动、行程或候补及日期。支持今天、明天、后天、未来七天。本次没有办理任何操作。", List.of());
        return StudentChatQueries.run(c, uid, tasks, tools, label -> frame(res, "status", "正在核对 " + label));
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        serve(req,res,false);
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res,boolean unified)throws IOException{
        res.setHeader("Cache-Control","private, no-store");res.setHeader("X-Accel-Buffering","no");
        boolean slot=false;
        try(var c=db(req,"primary")){
            Identity.User principal=Identity.identify(c,req);
            boolean staff=unified&&!"student".equals(principal.role());
            if(staff&&!RoleAgent.ROLES.containsKey(principal.role()))throw new Problem(403,"请先登录工作账号");
            String uid=staff?RoleAgent.owner(principal,req.getHeader("X-Campus-Grant")):owner(c,req),id=req.getParameter("thread");
            if("GET".equals(req.getMethod())){
                if("today".equals(req.getParameter("view"))){
                    if(staff || !"student".equals(principal.role()) || !principal.scope().isEmpty() ||
                        req.getHeader("X-Campus-Grant")!=null)throw new Problem(403,"仅限本人查看");
                    long now=Instant.now().getEpochSecond();
                    var preference=StudentRecommendations.Preference.read("",req.getParameter("gap"),req.getParameter("paused"));
                    var matches=StudentRecommendations.query(c,uid,"推荐今天有余位的活动",List.of(),now,preference);
                    var picks=matches.facts().stream().filter(f->Boolean.TRUE.equals(f.get("open")) &&
                        Boolean.FALSE.equals(f.get("registered")) && Boolean.FALSE.equals(f.get("conflict")) &&
                        StudentRecommendations.num(f,"free")>0).limit(1).toList();
                    output(res,Map.of("now",now,"picks",picks));return;
                }
                if("status".equals(req.getParameter("cloud"))){output(res,CloudGateway.info());return;}
                if(id==null){output(res,Map.of("threads",rows(c,THREADS,uid),"cloud",CloudGateway.info()));return;}
                id=uuid(id);int rev=revision(c,id,uid);output(res,Map.of("revision",rev,"turns",history(c,id)));return;
            }
            if(!"POST".equals(req.getMethod()))throw new Problem(405,"请求方式无效");
            String action=req.getParameter("action");
            if("journey".equals(action)){
                if(req.getAttribute("trace")==null)req.setAttribute("trace",UUID.randomUUID().toString());
                String outcome="failed";
                Map<String,Object> filters;
                try{
                    if(staff||!"student".equals(principal.role())||!principal.scope().isEmpty()||req.getHeader("X-Campus-Grant")!=null)
                        throw new Problem(403,"仅限本人学生账号规划行程");
                    uuid(id);
                    uuid(req.getParameter("requestId"));
                    if(!(CloudGateway.provider+"/"+MODEL).equals(req.getParameter("cloudConsent")))
                        throw new Problem(403,"请先授权本次云端行程解析");
                    String text=JourneyIntent.validate(Objects.toString(req.getParameter("q"),""));
                    if(!CloudGateway.configured())throw new Problem(503,"云端模型未配置");
                    slot=CAPACITY.tryAcquire();
                    if(!slot)throw new Problem(429,"模型正在处理其他问题，请稍后重试");
                    // Release the shared rate-limit lock before any network I/O.
                    c.setAutoCommit(false);
                    try{
                        Identity.limit(c,"journey:"+uid);
                        c.commit();
                    }catch(IllegalArgumentException limited){
                        c.rollback();
                        throw new Problem(429,"请求过于频繁，请稍后重试");
                    }catch(Exception failed){c.rollback();throw failed;}
                    finally{c.setAutoCommit(true);}
                    filters=JourneyIntent.resolve(StudentChatPlanner.HTTP,text);
                    if(!principal.equals(Identity.identify(c,req)))throw new Problem(403,"登录身份已变化");
                    outcome="ok";
                }catch(JourneyIntent.Rejected e){outcome="denied";throw new Problem(e.status,e.getMessage());}
                catch(Problem e){outcome="denied";throw e;}
                catch(HttpTimeoutException e){outcome="timeout";throw new Problem(504,"云端解析超时，可使用手动筛选");}
                catch(InterruptedException e){Thread.currentThread().interrupt();throw new Problem(503,"云端解析已中断");}
                finally{
                    Identity.audit(c,req,principal,"agent.journey","filters",outcome,"行程筛选解析");
                    req.setAttribute("audited",true);
                }
                output(res,filters);return;
            }
            if("renameThread".equals(action)||"deleteThread".equals(action)){
                id=uuid(id);
                boolean deleting="deleteThread".equals(action);
                String title=Objects.toString(req.getParameter("title"),"").strip();
                if(!deleting&&(title.isBlank()||title.length()>80||title.chars().anyMatch(Character::isISOControl)||Identity.CREDENTIAL.matcher(title).find()))
                    throw new Problem(400,"标题限 1 至 80 字，不能包含凭证或换行");
                if(deleting&&!"yes".equals(req.getParameter("confirmed")))throw new Problem(400,"请先确认删除");
                c.setAutoCommit(false);
                try{
                    var h=rows(c,"SELECT revision,updated_at FROM student_chat_thread WHERE id=? AND owner_uid=? FOR UPDATE",id,uid);
                    if(h.isEmpty())throw new Problem(404,"对话不存在");
                    long stamp=((Number)h.get(0).get("updated_at")).longValue();
                    if(!String.valueOf(stamp).equals(req.getParameter("stamp"))||!h.get(0).get("revision").toString().equals(req.getParameter("revision")))
                        throw new Problem(409,"对话已更新，请刷新后重试");
                    if(deleting){
                        change(c,"DELETE FROM student_chat_filter WHERE thread_id=?",id);
                        change(c,"DELETE FROM student_chat_booking WHERE thread_id=? AND owner_uid=?",id,uid);
                        change(c,"DELETE FROM student_chat_turn WHERE thread_id=?",id);
                        change(c,"DELETE FROM student_chat_thread WHERE id=? AND owner_uid=?",id,uid);
                    }else change(c,"UPDATE student_chat_thread SET title=?,updated_at=? WHERE id=? AND owner_uid=?",title,Math.max(stamp+1,System.currentTimeMillis()),id,uid);
                    c.commit();
                }catch(Exception ex){c.rollback();throw ex;}
                output(res,Map.of("ok",true));return;
            }
            if("searchHistory".equals(req.getParameter("action"))){
                String term=Objects.toString(req.getParameter("term"),"").strip();
                if(term.isBlank()||term.length()>80||Identity.CREDENTIAL.matcher(term).find())throw new Problem(400,"请输入 1 至 80 字的搜索内容");
                String sql="SELECT h.id,h.title,h.updated_at,h.revision FROM student_chat_thread h WHERE h.owner_uid=? AND (LOCATE(?,h.title)>0 OR EXISTS(SELECT 1 FROM student_chat_turn t WHERE t.thread_id=h.id AND (LOCATE(?,t.question)>0 OR LOCATE(?,t.reply)>0))) ORDER BY h.updated_at DESC,h.id LIMIT 50";
                output(res,Map.of("threads",rows(c,sql,uid,term,term,term)));return;
            }
            id=uuid(id);String rid=uuid(req.getParameter("requestId"));
            String q=Objects.toString(req.getParameter("q"),"").strip();
            if(q.isEmpty()||q.length()>600||Identity.CREDENTIAL.matcher(q).find())throw new Problem(400,"请输入 1 至 600 字的校园问题，请勿发送凭证");
            if(staff){
                if(action!=null&&!action.isEmpty())throw new Problem(403,"工作会话不支持此操作");
                if(!q.equals(RoleAgent.clean(q)))throw new Problem(400,"请去除个人信息和凭证");
                if(!CloudGateway.configured())throw new Problem(503,"云端模型未配置");
                if(!(CloudGateway.provider+"/"+MODEL).equals(req.getParameter("cloudConsent")))throw new Problem(403,"请先授权本次会话");
            }
            if("identify".equals(req.getParameter("action"))){
                if(!CloudGateway.configured()||!(CloudGateway.provider+"/"+MODEL).equals(req.getParameter("cloudConsent")))throw new Problem(403,"请先授权云端问答");
                String ids=Objects.toString(req.getParameter("listed"),"");
                if(!ids.matches("[1-9][0-9]{0,8}(,[1-9][0-9]{0,8}){0,4}"))throw new Problem(400,"列表无效");
                var choices=new ArrayList<String>();
                for(String item:ids.split(",")){
                    var found=rows(c,"SELECT e.title,e.place,e.starts FROM events e WHERE e.id=? AND "+PublicCatalog.PUBLISHED,Integer.parseInt(item));
                    if(found.size()!=1)throw new Problem(409,"列表已变化");
                    var e=found.get(0);
                    choices.add((choices.size()+1)+". "+e.get("title")+" · "+e.get("place")+" · "+StudentRecommendations.stamp(((Number)e.get("starts")).longValue()));
                }
                slot=CAPACITY.tryAcquire();
                if(!slot)throw new Problem(429,"请稍后重试");
                int position=StudentChatPlanner.resolveListed(q,choices);
                owner(c,req);
                output(res,Map.of("position",position,"model",MODEL));
                return;
            }
            int expected;
            try {
                String rawRevision=req.getParameter("revision");
                if(rawRevision==null||!rawRevision.matches("[0-9]{1,9}"))throw new NumberFormatException();
                expected=Integer.parseInt(rawRevision);
            } catch(NumberFormatException bad) {
                throw new Problem(400,"对话版本无效");
            }
            var thread=rows(c,"SELECT owner_uid FROM student_chat_thread WHERE id=?",id);
            if(thread.isEmpty()){
                if(expected!=0)throw new Problem(409,"请刷新对话");
                try{change(c,"INSERT INTO student_chat_thread VALUES(?,?,?,0,?)",id,uid,q.substring(0,Math.min(70,q.length())),System.currentTimeMillis());}
                catch(SQLException e){if(e.getSQLState()==null||!e.getSQLState().startsWith("23"))throw e;}
            }
            int rev=revision(c,id,uid);var prior=history(c,id);
            res.setContentType("application/x-ndjson;charset=UTF-8");
            for(var t:prior)if(rid.equals(t.get("request_id"))){
                if(!q.equals(t.get("question")))throw new Problem(409,"消息标识已使用");
                frame(res,"done",t);return;
            }
            if(expected!=rev)throw new Problem(409,"对话已更新，请重新载入");
            if(staff){
                slot=CAPACITY.tryAcquire();
                if(!slot)throw new Problem(429,"请稍后重试");
                frame(res,"status","正在核对当前工作身份");
                var snapshot=RoleAgent.snapshot(c,principal);
                var proof=new LinkedHashMap<String,Object>();
                proof.put("workSnapshot",snapshot);
                var suggestion=StudentChatPlanner.reviewPlan(principal,q);
                if(!suggestion.isEmpty())proof.put("reviewPlan",suggestion);
                var evidence=List.of(proof);
                if(!principal.equals(Identity.identify(c,req)))throw new Problem(403,"身份已变化");
                var context=json.createObjectNode().put("tool","work").put("role",RoleAgent.ROLES.get(principal.role())).put("snapshot",json.writeValueAsString(snapshot));
                String responseText;
                if(suggestion.isEmpty())responseText=answer(prior,q,context);
                else{
                    responseText="请先选择"+(principal.role().equals("club")?"要送审的草稿或退回申请":"待发布的申请")+"，核对时间、场地和名额。只有你点击最终确认后，申请状态才会改变。";
                }
                frame(res,"delta",responseText);
                if(!principal.equals(Identity.identify(c,req)))throw new Problem(403,"身份已变化");
                c.setAutoCommit(false);
                try{
                    try(var p=query(c,"UPDATE student_chat_thread SET revision=revision+1,updated_at=? WHERE id=? AND owner_uid=? AND revision=?",System.currentTimeMillis(),id,uid,rev)){
                        if(p.executeUpdate()!=1)throw new Problem(409,"会话已更新，请重新载入");
                    }
                    change(c,"INSERT INTO student_chat_turn VALUES(?,?,?,?,?,?,?)",id,rev+1,rid,q,responseText,json.writeValueAsString(evidence),MODEL);
                    c.commit();
                }catch(Exception e){c.rollback();throw e;}
                frame(res,"done",Map.of("seq",rev+1,"request_id",rid,"question",q,"reply",responseText,"model_name",MODEL,"facts",evidence,"actionCards",List.of()));
                return;
            }
            boolean bookingRequest=StudentBooking.requested(q);
            boolean ongoing=!prior.isEmpty()&&prior.get(prior.size()-1).containsKey("filters");
            boolean multi=!bookingRequest&&q.matches("(?s).*(候补|行程|日程|余位|余票|冲突).*")&&q.matches("(?s).*(再查|再看|然后|顺便|同时|另外|以及|并查|还有哪些|分别|最后).*")&&!q.matches("(?s).*(帮我报名|退票|取消|签到|确认报名|提交|删除|修改).*");
            boolean explicitRecommendation=!multi&&!bookingRequest && !q.matches(".*(退票|取消报名|签到|我的报名记录|我的行程|我的日程).*") &&
                (StudentRecommendations.starts(q)||(ongoing&&StudentRecommendations.follow(q)));
            if(!bookingRequest&&!explicitRecommendation){
                if(!CloudGateway.configured())throw new Problem(503,"尚未配置云端模型");
                if(!(CloudGateway.provider+"/"+MODEL).equals(req.getParameter("cloudConsent")))throw new Problem(403,"请先同意本次会话使用云端模型");
                slot=CAPACITY.tryAcquire();if(!slot)throw new Problem(429,"模型正在处理其他问题，请稍后重试");}
            var booking=bookingRequest?StudentBooking.preview(c,uid,q,prior):null;
            boolean greeting=q.matches("^(你好|你是谁|你叫什么|你能帮我做什么|你能做什么|介绍一下你自己)[？?！!。]*$");
            boolean writing=q.matches("(?s).*(拟一句|写一句|润色|改写|翻译|写一篇|起草|写一段|写文案).*");
            boolean recall=!prior.isEmpty()&&q.matches("(?s).*(刚才|上轮|上一句|上面|之前|前面|刚刚).*")&&q.matches("(?s).*(说过|提到|聊过|说了|原话|复述|代号|哪几个字).*");
            boolean conversation=(writing||recall)&&!q.matches("(?s).*(余位|余票|退票|签到|场次|候补|报名|行程|推荐|地点|几点|查一下|查询|冲突).*");
            var bundle=multi?runTasks(c,uid,q,res):null;
            var plan=multi?json.createObjectNode().put("tool","batch"):(greeting||conversation)?json.createObjectNode().put("tool","general"):bookingRequest||explicitRecommendation?json.createObjectNode().put("tool",bookingRequest?"unsupported":"recommend"):(com.fasterxml.jackson.databind.node.ObjectNode)plan(prior,q);
            if(!prior.isEmpty() && (ORDINAL.matcher(q).find() || q.matches(".*(刚才那|这一场|这场|那一场|它的|该场).*"))){
                plan.put("tool","reference");
                if(!ORDINAL.matcher(q).find())plan.put("position",0);
            }
            if(q.matches(".*(帮我|替我|给我|我要)(报名|退票|签到|取消报名).*"))plan.put("tool","unsupported");
            if(q.matches(".*我的(行程|日程|安排|报名记录).*"))plan.put("tool","itinerary");
            boolean catalogList=!explicitRecommendation&&q.matches(".*(列出|有哪些|列一下|按开始时间排序).*") && !StudentRecommendations.starts(q) &&
                !q.matches(".*(我的|本人|报名记录).*");
            if(catalogList){plan.put("tool","catalog");if(q.contains("校园活动")&&plan.path("keyword").asText().matches("校园|校园活动|活动"))plan.put("keyword","");}
            if(!ongoing&&!prior.isEmpty()&&StudentRecommendations.follow(q)&&!StudentRecommendations.starts(q)&&plan.path("tool").asText().equals("recommend"))
                plan.put("tool","catalog");
            boolean write=q.matches(".*(帮我|替我|我要|给我)(报名|签到|退票|取消报名).*");
            boolean recommend=!multi&&!bookingRequest&&!catalogList&&!write&&(!q.matches(".*(我的行程|我的日程|我的报名记录).*")||q.contains("冲突")) &&
                (StudentRecommendations.starts(q) || (ongoing&&StudentRecommendations.follow(q)) ||
                 (q.contains("冲突")&&ORDINAL.matcher(q).find()) || plan.path("tool").asText().equals("recommend"));
            var recommendation=recommend?StudentRecommendations.query(c,uid,q,prior,Instant.now().getEpochSecond(),StudentRecommendations.Preference.read(req.getParameter("interest"),req.getParameter("gap"),req.getParameter("paused"))):null;
            boolean general=!bookingRequest&&!recommend&&"general".equals(plan.path("tool").asText());
            var result=multi?bundle.facts():general?List.<Map<String,Object>>of():bookingRequest?booking.facts():recommend?recommendation.facts():StudentChatQueries.facts(c,uid,plan,q,prior);
            frame(res,"status",general?"小知正在回答":"已查询校园记录，正在整理回答");
            String reply;
            if(multi){reply=bundle.reply();frame(res,"delta",reply);}
            else if(bookingRequest){
                reply=booking.message();frame(res,"delta",reply);
            }else if(recommend){
                reply=recommendation.summary();
                if(StudentRecommendations.detail(q)&&!result.isEmpty()){
                    var lines=new ArrayList<String>();
                    for(var r:result)lines.add(r.get("title")+"："+r.get("starts")+" 开始，"+r.get("place")+"。"+r.get("reason")+"；"+r.get("schedule")+"。");
                    reply+="\n"+String.join("\n",lines);
                }
                frame(res,"delta",reply);
            }else if(plan.path("tool").asText().equals("unsupported")){
                reply="你可以选择一个场次预览正式席位报名。退票或签到请进入我的行程。";
                frame(res,"delta",reply);
            }else if(!general&&result.isEmpty()){
                reply=plan.path("tool").asText().equals("itinerary")?"当前筛选范围内，你没有即将参加的活动。":"没有找到对应场次。可以换一个日期、场馆，或给出活动名称。";
                frame(res,"delta",reply);
            }else if(general){
                reply=answer(prior,q,plan);
                frame(res,"delta",reply);
            }else{
                // Campus facts are rendered by the server. The model only
                // classifies intent for these read tools, so a title or prior
                // message cannot turn into an invented date, place or policy.
                reply=campusFactsReply(result);
                frame(res,"delta",reply);
            }
            String responder=multi?MODEL+" · 校园联查":bookingRequest?"报名服务":recommend?"校园推荐服务":!general&&(result.isEmpty()||plan.path("tool").asText().equals("unsupported"))?"校园查询":MODEL;
            owner(c,req);c.setAutoCommit(false);
            try{
                try(var p=query(c,"UPDATE student_chat_thread SET revision=revision+1,updated_at=? WHERE id=? AND owner_uid=? AND revision=?",System.currentTimeMillis(),id,uid,rev)){
                    if(p.executeUpdate()!=1)throw new Problem(409,"另一条消息已保存，请重新载入");
                }
                change(c,"INSERT INTO student_chat_turn VALUES(?,?,?,?,?,?,?)",id,rev+1,rid,q,reply,json.writeValueAsString(result),responder);
                // The thread revision serializes previews. A new request retires earlier unconfirmed choices.
                if(bookingRequest)change(c,"UPDATE student_chat_booking SET status='superseded' WHERE thread_id=? AND owner_uid=? AND status='pending' AND expires>?",id,uid,Instant.now().getEpochSecond());
                if(bookingRequest&&booking.event()>0)change(c,"INSERT INTO student_chat_booking VALUES(?,?,?,?,?,?,'pending',0)",id,rev+1,uid,booking.event(),booking.revision(),booking.until());
                if(recommend)change(c,"INSERT INTO student_chat_filter VALUES(?,?,?)",id,rev+1,json.writeValueAsString(recommendation.filters()));
                c.commit();
            }catch(Exception e){c.rollback();throw e;}
            var nextAction = bookingRequest && booking.event()>0 ?
                Map.of("type","confirmBooking","label","核对后报名","requiresConfirmation",true) :
                recommend && !result.isEmpty() ?
                Map.of("type","openRecommendations","label","查看推荐依据","requiresConfirmation",false) :
                plan.path("tool").asText().equals("unsupported") ?
                Map.of("type","openSchedule","label","进入我的行程","requiresConfirmation",false) :
                Map.of("type","none","label","继续提问","requiresConfirmation",false);
            var completed=new LinkedHashMap<String,Object>(Map.of("seq",rev+1,"request_id",rid,"question",q,"reply",reply,"facts",result,"model_name",responder,"nextAction",nextAction));
            completed.put("actionCards",AgentActionCards.build(q,plan,result,recommend));
            if(bookingRequest&&booking.event()>0)completed.put("booking",StudentBooking.view(booking.event(),booking.until(),"pending",0));
            if(recommend)completed.put("filters",recommendation.filters());
            frame(res,"done",completed);
        }catch(Exception e){
            if(e instanceof SecurityException)e=new Problem(403,"请检查当前登录身份");
            if(!(e instanceof Problem)){
                String code=Objects.toString(e.getMessage(),"");
                if(!code.matches("(planner|answer) HTTP [0-9]{3}|invalid tool selection|incomplete|cloud stream interrupted"))code=e.getClass().getSimpleName();
                System.getLogger("campus.chat").log(System.Logger.Level.WARNING,"Chat failed: "+code);
            }
            String message=e instanceof Problem?e.getMessage():"对话未能完成，请检查模型服务后重试";
            if(res.isCommitted())frame(res,"error",message);
            else {res.setStatus(e instanceof Problem?((Problem)e).status:503);output(res,Map.of("error",message));}
        }finally{if(slot)CAPACITY.release();}
    }
}

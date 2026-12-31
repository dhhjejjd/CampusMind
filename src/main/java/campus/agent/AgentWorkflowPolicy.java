package campus.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.*;

/**
 * Pure, fail-closed validation and planning for student workflows.
 * This class never writes data. The service persists only after a separate
 * confirm call and rechecks the relevant business facts under a database lock.
 */
public final class AgentWorkflowPolicy {
    private AgentWorkflowPolicy() {}

    public static final Set<String> KINDS=Set.of("leave","space","eligibility","todo","repair");
    private static final int TITLE_LIMIT=160;
    private static final String TODO_PREFIX="核对并跟进：";
    private static final List<String> VENUE_PICKS=List.of(
        "体育馆","田径场","图书馆总馆","图书馆东馆","讲堂群","南教楼"
    );
    private static final Map<String,String> PICK_BY_VENUE=Map.of(
        "体育馆","VenuePick_Arena","田径场","VenuePick_Track","图书馆总馆","VenuePick_LibraryMain",
        "图书馆东馆","VenuePick_LibraryEast","讲堂群","VenuePick_LectureHalls","南教楼","VenuePick_SouthTeaching"
    );

    public record Validated(String kind,String title,ObjectNode input,LinkedHashMap<String,Object> result,
                            List<Map<String,Object>> citations,List<Map<String,Object>> trace) {}

    private static Map<String,Object> clause(String id,String heading,String article,int year,String text){
        var row=new LinkedHashMap<String,Object>();
        row.put("clauseId",id);row.put("heading",heading);row.put("article",article);
        row.put("year",year);row.put("text",text);
        return row;
    }
    private static final Map<String,Object> STUDENT_19=clause("student-19",
        "普通高等学校学生管理规定","第十九条",2017,
        "学生应当按时参加教育教学计划规定的活动。不能按时参加的，应当事先请假并获得批准。");
    private static final Map<String,Object> LEAVE_21=clause("B053-021",
        "本科生学籍管理规定","第二十一条",2019,
        "学生应当按时参加人才培养方案规定的活动。不能按时参加的，应当根据学生请假管理办法事先请假并获得批准。");
    private static final Map<String,Object> DEFER_23=clause("B053-023",
        "本科生学籍管理规定","第二十三条",2019,
        "学生因病等特殊情况不能参加正常的期末考试，须在考试前提出书面申请并提交相应的证明材料，按规定程序办理相关手续后方可缓考。");
    private static final Map<String,Object> DEFER_24=clause("B053-024",
        "本科生学籍管理规定","第二十四条",2019,
        "学生未申请缓考或申请缓考未被批准，擅自不参加规定时间的考试，按缺考处理。");
    private static final Map<String,Object> DEFER_25=clause("B053-025",
        "本科生学籍管理规定","第二十五条",2019,
        "公共课程补考由教务处协调公共课教学单位安排，其他课程补考由各课程承担单位自行安排。实践环节不能申请缓考，也不安排补考。");
    private static final Map<String,Object> GPA_9=clause("B053-009",
        "本科生学籍管理规定","第九条",2019,
        "每门课程的学分绩点＝学分数×质量绩点。60分以下质量绩点为0；60-64分为1；65-69分为1.5；70-74分为2；75-79分为2.5；80-84分为3；85-89分为3.5；90-94分为4；95-100分为4.5。平均学分绩点＝所修课程学分绩点之和÷同期应修课程学分之和。");
    private static final Map<String,Object> SCHOLAR_6=clause("scholar-6",
        "本专科生国家奖学金评审办法","第六条",2019,
        "申请国家奖学金应满足国籍、守法诚信、品行和综合表现等基本条件，并在学习成绩、创新能力、社会实践、综合素质等方面表现突出。");
    private static final Map<String,Object> SCHOLAR_7=clause("scholar-7",
        "本专科生国家奖学金评审办法","第七条",2019,
        "二年级及以上学生方可申请；学习成绩排名与综合考评成绩排名均位于前10%（含10%）的学生可以申请。未进入前10%但均达到前30%，且在其他方面表现非常突出并提交经学校审核盖章证明材料的，也可申请。");
    private static final Map<String,Object> GRANT_1=clause("grant-1",
        "关于调整高等教育阶段和高中阶段国家奖助学金政策的通知","一、",2024,
        "从2024年起，本专科生国家奖学金奖励标准由每生每年8000元提高到10000元。");
    private static final Map<String,Object> DEGREE_19=clause("degree-19",
        "中华人民共和国学位法","第十九条",2025,
        "接受本科教育，通过规定的课程考核或者修满相应学分，通过毕业论文或者毕业设计等毕业环节审查，是授予学士学位的法定条件之一。");

    public static Validated plan(JsonNode body,long now,Map<String,Object> context){
        if(body==null||!body.isObject())throw new IllegalArgumentException("请求必须是 JSON 对象");
        String kind=requiredText(body,"kind",16);
        return switch(kind){
            case "leave" -> leave(body,now,context);
            case "space" -> space(body,now,context);
            case "eligibility" -> eligibility(body,now);
            case "todo" -> todo(body,now);
            case "repair" -> repair(body,now);
            default -> throw new IllegalArgumentException("不支持的工作流");
        };
    }

    private static void exactFields(JsonNode body,Set<String> required,Set<String> optional){
        var allowed=new HashSet<String>(required);allowed.addAll(optional);
        var names=new HashSet<String>();
        body.fieldNames().forEachRemaining(names::add);
        if(!allowed.containsAll(names)||!names.containsAll(required))
            throw new IllegalArgumentException("字段集合不符合工作流契约");
    }
    private static String requiredText(JsonNode body,String name,int max){
        JsonNode node=body.get(name);
        if(node==null||!node.isTextual())throw new IllegalArgumentException("字段 "+name+" 必须是字符串");
        String value=node.asText().strip();
        if(value.isEmpty()||value.length()>max)throw new IllegalArgumentException("字段 "+name+" 长度不符合要求");
        return value;
    }
    private static String optionalText(JsonNode body,String name,int max){
        JsonNode node=body.get(name);
        if(node==null||node.isNull())return "";
        if(!node.isTextual())throw new IllegalArgumentException("字段 "+name+" 必须是字符串");
        String value=node.asText().strip();
        if(value.length()>max)throw new IllegalArgumentException("字段 "+name+" 过长");
        return value;
    }
    private static String title(String prefix,String value){
        // H2 counts UTF-16 units. Reserve the reminder prefix and never split a surrogate pair.
        String text=prefix+value.strip();
        int end=TITLE_LIMIT-TODO_PREFIX.length();
        if(text.length()<=end)return text;
        if(Character.isHighSurrogate(text.charAt(end-1)))end--;
        return text.substring(0,end);
    }
    static String reminderTitle(String workflowTitle){
        // Older drafts may have been saved without the reserved space.
        return TODO_PREFIX+title("",workflowTitle);
    }
    private static long requiredLong(JsonNode body,String name){
        JsonNode node=body.get(name);
        if(node==null||!node.isIntegralNumber()||!node.canConvertToLong())
            throw new IllegalArgumentException("字段 "+name+" 必须是整数时间戳");
        return node.asLong();
    }
    private static int requiredInt(JsonNode body,String name){
        JsonNode node=body.get(name);
        if(node==null||!node.isIntegralNumber()||!node.canConvertToInt())
            throw new IllegalArgumentException("字段 "+name+" 必须是整数");
        return node.asInt();
    }
    private static double requiredDouble(JsonNode body,String name){
        JsonNode node=body.get(name);
        if(node==null||!node.isNumber()||!Double.isFinite(node.asDouble()))
            throw new IllegalArgumentException("字段 "+name+" 必须是有限数值");
        return node.asDouble();
    }
    private static boolean requiredBoolean(JsonNode body,String name){
        JsonNode node=body.get(name);
        if(node==null||!node.isBoolean())throw new IllegalArgumentException("字段 "+name+" 必须是布尔值");
        return node.asBoolean();
    }
    private static void timeWindow(long start,long end,long now){
        if(start<=now||end<=start||end-start>7*86400L||start>now+366*86400L)
            throw new IllegalArgumentException("时间窗须位于未来一年内且不超过七天");
    }
    private static Map<String,Object> step(String tool,String status,String summary){
        var row=new LinkedHashMap<String,Object>();row.put("tool",tool);row.put("status",status);row.put("summary",summary);return row;
    }
    private static Map<String,Object> check(String id,String label,boolean pass,String detail){
        var row=new LinkedHashMap<String,Object>();row.put("id",id);row.put("label",label);
        row.put("status",pass?"pass":"gap");row.put("detail",detail);return row;
    }

    private static Validated leave(JsonNode body,long now,Map<String,Object> context){
        exactFields(body,Set.of("kind","course","startsAt","endsAt","reason","exam"),Set.of());
        String course=requiredText(body,"course",100),reason=requiredText(body,"reason",16);
        if(!Set.of("illness","other").contains(reason))throw new IllegalArgumentException("请假原因不在白名单内");
        long start=requiredLong(body,"startsAt"),end=requiredLong(body,"endsAt");timeWindow(start,end,now);
        boolean exam=requiredBoolean(body,"exam");
        boolean conflict=Boolean.TRUE.equals(context.get("scheduleConflict"));
        Object conflictRow=context.getOrDefault("scheduleConflictItem",Map.of());
        var input=((ObjectNode)body.deepCopy());
        input.put("course",course);input.put("reason",reason);
        var citations=new ArrayList<Map<String,Object>>();
        citations.add(STUDENT_19);citations.add(LEAVE_21);
        if(exam){citations.add(DEFER_23);citations.add(DEFER_24);citations.add(DEFER_25);}
        var application=new LinkedHashMap<String,Object>();
        application.put("type",exam?"期末考试缓考申请草稿":"学生请假申请草稿");
        application.put("course",course);
        application.put("startsAt",start);application.put("endsAt",end);
        application.put("reason",reason);
        application.put("materials",exam
            ?List.of("书面申请",reason.equals("illness")?"相应病假证明材料":"特殊情况证明材料","学校审核所需的其他材料（以本校通知为准）")
            :List.of("按本校学生请假管理办法准备证明材料（具体清单以本校细则为准）"));
        application.put("approver",exam
            ?"按规定程序提交至学校教务或课程承担单位；现有语料未明确具体接收人，须以本校细则为准"
            :"按学校学生请假管理办法办理；现有语料未明确具体审批人，须以本校细则为准");
        application.put("status","awaiting_confirmation");
        application.put("confirmationBlocked",conflict);
        if(conflict){application.put("blockingConflict",conflictRow);}
        application.put("honestBoundary","确认后只在 CampusMind 内保存申请草稿并创建跟进提醒，不提交至学校正式审批系统，也不代表请假或缓考已经批准。");
        var trace=List.of(
            step("schedule.check",conflict?"blocked":"clear",conflict?"发现同一时段已有有效行程，不能确认":"同一时段未发现有效票务行程冲突"),
            step("policy.retrieve","ok","从冻结制度语料匹配到 "+citations.size()+" 条直接依据"),
            step("application.draft","ready",exam?"已生成缓考申请草稿、材料清单和审批路径提示":"已生成请假申请草稿和材料清单"),
            step("confirmation.gate","pending","等待本人核对并确认")
        );
        return new Validated("leave",title(exam?"缓考申请草稿：":"请假申请草稿：",course),input,
            application,citations,trace);
    }

    private static Validated space(JsonNode body,long now,Map<String,Object> context){
        exactFields(body,Set.of("kind","query","startsAt","endsAt"),Set.of("purpose","preferredVenue"));
        String query=requiredText(body,"query",200),purpose=optionalText(body,"purpose",24);
        if(purpose.isEmpty())purpose=java.util.regex.Pattern.compile("窗口|办事|盖章|证明|咨询").matcher(query).find()?"service_window":"classroom";
        if(!Set.of("classroom","service_window").contains(purpose))throw new IllegalArgumentException("空间用途不在白名单内");
        long start=requiredLong(body,"startsAt"),end=requiredLong(body,"endsAt");timeWindow(start,end,now);
        String preferred=optionalText(body,"preferredVenue",60);
        if(!preferred.isEmpty()&&!PICK_BY_VENUE.containsKey(preferred))throw new IllegalArgumentException("未登记的场馆或路线锚点");
        var blocked=new HashSet<String>();
        Object blockedValue=context.get("blockedVenues");
        if(blockedValue instanceof Collection<?> rows)for(Object row:rows)blocked.add(String.valueOf(row));
        var candidates=new ArrayList<Map<String,Object>>();
        if(purpose.equals("classroom")){
            List<String> venues=new ArrayList<>(VENUE_PICKS);
            venues.sort(Comparator.comparing(v->preferred.isEmpty()||!v.equals(preferred)));
            for(String venue:venues){
                if(blocked.contains(venue))continue;
                candidates.add(spaceCandidate("classroom",venue+"（项目日程初筛）",venue,
                    "campus_venue:"+venue,start,end,"仅核对 CampusMind 内已发布活动与本系统确认记录，不代表学校教务空教室目录。"));
                if(candidates.size()==3)break;
            }
        }else{
            var windows=List.of(
                Map.entry("学生事务演示窗口 A01","讲堂群"),
                Map.entry("教务咨询演示窗口 A02","南教楼"),
                Map.entry("图书馆咨询演示窗口 A03","图书馆总馆")
            );
            windows=windows.stream().sorted(Comparator.comparing(window -> preferred.isEmpty() || !preferred.equals(window.getValue()))).toList();
            for(var window:windows){
                if(blocked.contains(window.getValue()))continue;
                candidates.add(spaceCandidate("service_window",window.getKey(),window.getValue(),
                    "demo_window:"+window.getKey(),start,end,"窗口目录为项目演示目录，不是学校正式窗口列表；确认仅写入 CampusMind 日程。"));
                if(candidates.size()==3)break;
            }
        }
        if(candidates.isEmpty())throw new IllegalArgumentException("该时段没有通过初筛的候选地点");
        var selected=candidates.get(0);
        var input=((ObjectNode)body.deepCopy());
        input.put("query",query);input.put("purpose",purpose);
        if(!preferred.isEmpty())input.put("preferredVenue",preferred);
        var citations=new ArrayList<Map<String,Object>>();
        if(purpose.equals("service_window"))citations.add(clause("demo-window-directory",
            "CampusMind 项目演示目录","非官方目录",2026,
            "办事窗口名称为自动化演示数据，只用于验证自然语言查询、路线联动与确认撤销流程，不是学校正式窗口目录。"));
        var result=new LinkedHashMap<String,Object>();
        result.put("status","awaiting_confirmation");
        result.put("purpose",purpose);
        result.put("candidates",candidates);
        result.put("selected",selected);
        result.put("confirmationBlocked",false);
        result.put("reservationBoundary","确认后仅保存 CampusMind 内的场馆时段占用与个人提醒，不代替学校正式教室、场馆或窗口预约系统。");
        var trace=List.of(
            step("intent.parse","ok","将自然语言识别为"+(purpose.equals("service_window")?"办事窗口":"空闲教室")+"查询"),
            step("availability.scan",blocked.isEmpty()?"clear":"filtered","已核对 CampusMind 日程并返回 "+candidates.size()+" 个候选"),
            step("route.plan","ready","已将候选映射为 VenuePick 并生成 3D 步行路径"),
            step("reminder.gate","pending","等待本人确认预约和日程提醒")
        );
        return new Validated("space",title(purpose.equals("service_window")?"办事窗口与路线：":"空闲教室与路线：",query),input,
            result,citations,trace);
    }

    private static Map<String,Object> spaceCandidate(String type,String label,String venue,String resource,
                                                      long start,long end,String boundary){
        String from=venue.equals("南教楼")?"讲堂群":"南教楼";
        var row=new LinkedHashMap<String,Object>();
        row.put("type",type);row.put("label",label);row.put("venue",venue);
        row.put("venuePick",PICK_BY_VENUE.get(venue));row.put("resourceKey",resource);
        row.put("startsAt",start);row.put("endsAt",end);
        row.put("mapPath","/map?view=3d&from="+encode(from)+"&dest="+encode(venue));
        row.put("route",Map.of("from",from,"to",venue,"mode","walk","renderedBy","VenuePick"));
        row.put("boundary",boundary);
        return row;
    }

    private static String encode(String value){
        return java.net.URLEncoder.encode(value,java.nio.charset.StandardCharsets.UTF_8).replace("+","%20");
    }

    private static Validated eligibility(JsonNode body,long now){
        exactFields(body,Set.of("kind","courses","requiredCredits","grade","rankPercent",
            "comprehensiveRankPercent","exceptionalEvidence","basicConditions"),Set.of());
        JsonNode courses=body.get("courses");
        if(courses==null||!courses.isArray()||courses.isEmpty()||courses.size()>40)
            throw new IllegalArgumentException("课程成绩须为 1 至 40 条");
        double requiredCredits=requiredDouble(body,"requiredCredits");
        if(requiredCredits<=0||requiredCredits>300)throw new IllegalArgumentException("培养方案学分要求不合理");
        int grade=requiredInt(body,"grade");if(grade<1||grade>8)throw new IllegalArgumentException("年级不合理");
        double rank=requiredDouble(body,"rankPercent"),combined=requiredDouble(body,"comprehensiveRankPercent");
        if(rank<=0||rank>100||combined<=0||combined>100)throw new IllegalArgumentException("排名百分比须大于 0 且不超过 100");
        boolean exceptional=requiredBoolean(body,"exceptionalEvidence"),basic=requiredBoolean(body,"basicConditions");
        double credits=0,points=0;
        var normalizedCourses=new ArrayList<Map<String,Object>>();
        for(JsonNode course:courses){
            if(!course.isObject())throw new IllegalArgumentException("课程条目必须是对象");
            var names=new HashSet<String>();course.fieldNames().forEachRemaining(names::add);
            if(!names.equals(Set.of("credits","score")))throw new IllegalArgumentException("课程条目字段不符合契约");
            double credit=requiredDouble(course,"credits"),score=requiredDouble(course,"score");
            if(credit<=0||credit>30||score<0||score>100)throw new IllegalArgumentException("课程学分或成绩超出范围");
            double quality=qualityPoint(score);
            credits+=credit;points+=credit*quality;
            var item=new LinkedHashMap<String,Object>();item.put("credits",credit);item.put("score",score);
            item.put("qualityPoint",quality);item.put("creditPoints",round(credit*quality,4));normalizedCourses.add(item);
        }
        if(credits>400)throw new IllegalArgumentException("课程总学分超出范围");
        double gpa=points/credits;
        boolean top10=rank<=10&&combined<=10;
        boolean top30=rank<=30&&combined<=30;
        boolean rankingPass=top10||(top30&&exceptional);
        boolean applicationPass=basic&&grade>=2&&rankingPass;
        var checks=new ArrayList<Map<String,Object>>();
        checks.add(check("credits","培养方案学分",credits+1e-9>=requiredCredits,
            credits+1e-9>=requiredCredits?"已录入 "+round(credits,2)+" 学分，达到参数化要求 "+requiredCredits+" 学分":
                "还差 "+round(requiredCredits-credits,2)+" 学分，需核对是否漏录课程"));
        checks.add(check("grade","申请年级",grade>=2,grade>=2?"当前为 "+grade+" 年级，达到二年级及以上要求":"当前为 "+grade+" 年级，未达到二年级及以上要求"));
        checks.add(check("ranking","学习成绩与综合考评排名",rankingPass,
            top10?"两项排名均进入前 10%":top30&&exceptional?"两项均进入前 30%，且已声明突出表现材料；仍须学校审核盖章":"至少一项排名未达到对应门槛，或前 30% 分支缺少突出表现证明"));
        checks.add(check("basic","基本条件声明",basic,basic?"已由本人声明满足基本条件，仍需学校审核":"基本条件未全部确认"));
        checks.add(check("school-proof","学校审核与当年名额",false,"自动核算不能代替学校审核盖章、当年名额和正式认定"));
        var gaps=new ArrayList<String>();
        if(credits+1e-9<requiredCredits)gaps.add("补齐或核对培养方案要求的 "+(round(requiredCredits-credits,2))+" 学分");
        if(grade<2)gaps.add("当前年级不符合国家奖学金申请门槛");
        if(!rankingPass)gaps.add(top30?"补交符合规则的突出表现证明并申请学校审核":"提升学习成绩或综合考评排名，并核对当年评审通知");
        if(!basic)gaps.add("先补齐基本条件或向学校资助部门核实");
        gaps.add("向学校提交正式成绩排名、综合考评排名及审核盖章材料");
        var result=new LinkedHashMap<String,Object>();
        result.put("status","awaiting_confirmation");
        result.put("assessment","国家奖学金申请资格初筛（不是获奖或正式资格认定）");
        result.put("calculatedCredits",round(credits,3));result.put("requiredCredits",requiredCredits);
        result.put("totalCreditPoints",round(points,4));result.put("gpa",round(gpa,4));
        result.put("courses",normalizedCourses);result.put("checklist",checks);
        result.put("gaps",gaps);result.put("eligibleForApplication",applicationPass);
        result.put("decisionBoundary","结果取决于本人输入的课程、排名和基本条件；最终资格以学校依据当年通知审核认定为准。");
        result.put("confirmationBlocked",false);
        var citations=List.of(SCHOLAR_6,SCHOLAR_7,GRANT_1,GPA_9,DEGREE_19);
        var input=((ObjectNode)body.deepCopy());
        input.put("courses",com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.arrayNode()
            .addAll(normalizedCourses.stream().map(x->{
                var n=com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
                n.put("credits",((Number)x.get("credits")).doubleValue());n.put("score",((Number)x.get("score")).doubleValue());return n;
            }).toList()));
        var trace=List.of(
            step("profile.validate","ok","已校验 "+courses.size()+" 门课程、年级和两项排名"),
            step("policy.cross-check","ok","跨 5 条制度依据核算学分绩点、排名分支与材料要求"),
            step("eligibility.compute","ready","完成逐条核对与缺口建议"),
            step("receipt.gate","pending","等待本人确认保存自检回执")
        );
        return new Validated("eligibility","学业与资助资格自检",input,result,citations,trace);
    }

    private static long optionalWindow(JsonNode body, long now) {
        if (!body.has("startsAt") && !body.has("endsAt")) return 0;
        if (!body.has("startsAt"))
            throw new IllegalArgumentException("单一提醒时间必须填写 startsAt");
        long start = requiredLong(body, "startsAt");
        if (body.has("endsAt")) timeWindow(start, requiredLong(body, "endsAt"), now);
        else if (start <= now || start > now + 366 * 86400L)
            throw new IllegalArgumentException("提醒时间须位于未来一年内");
        return start;
    }

    private static Validated todo(JsonNode body,long now){
        exactFields(body,Set.of("kind","title"),Set.of("startsAt","endsAt"));
        String text=requiredText(body,"title",140);
        long start = optionalWindow(body, now);
        var input=((ObjectNode)body.deepCopy());
        var result=new LinkedHashMap<String,Object>();
        result.put("status","awaiting_confirmation");result.put("title",text);
        result.put("dueAt",start);result.put("confirmationBlocked",false);
        result.put("boundary","确认只在 CampusMind 内创建个人待办，不会替用户向第三方发送通知或提交事务。");
        var trace=List.of(step("intent.parse","ok","识别为个人待办"),
            step("todo.validate","ok","已校验待办标题与可选时间窗"),
            step("confirmation.gate","pending","等待本人勾选并确认"));
        return new Validated("todo",title("待办：",text),input,result,List.of(),trace);
    }

    private static Validated repair(JsonNode body,long now){
        exactFields(body,Set.of("kind","location","description"),Set.of("startsAt","endsAt"));
        String location=requiredText(body,"location",120),description=requiredText(body,"description",180);
        long start = optionalWindow(body, now);
        var input=((ObjectNode)body.deepCopy());
        var result=new LinkedHashMap<String,Object>();
        result.put("status","awaiting_confirmation");result.put("location",location);
        result.put("description",description);result.put("dueAt",start);result.put("confirmationBlocked",false);
        result.put("boundary","确认只创建 CampusMind 内的报修跟进待办，不会提交至物业或学校报修系统。");
        var trace=List.of(step("intent.parse","ok","识别为报修跟进"),
            step("repair.validate","ok","已校验地点与故障描述"),
            step("confirmation.gate","pending","等待本人勾选并确认"));
        return new Validated("repair",title("报修跟进：",location+" · "+description),input,result,List.of(),trace);
    }

    static double qualityPoint(double score){
        if(score<60)return 0;
        if(score<65)return 1;
        if(score<70)return 1.5;
        if(score<75)return 2;
        if(score<80)return 2.5;
        if(score<85)return 3;
        if(score<90)return 3.5;
        if(score<95)return 4;
        return 4.5;
    }
    private static double round(double value,int scale){
        return BigDecimal.valueOf(value).setScale(scale,RoundingMode.HALF_UP).doubleValue();
    }
}

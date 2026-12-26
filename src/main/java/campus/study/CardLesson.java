package campus.study;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.util.*;

/** Project-authored teaching notes. Deliberately separate from scored tests and private documents. */
public record CardLesson(String key, String section, String question, String quote,
                  String first, String alternate, StudyBank.Item exercise) {
    public static final String TITLE="知行学习手册 · 时间与检索";
    public static final int EDITION=1;
    public static final List<CardLesson> ALL=List.of(
        new CardLesson("boundary","1.1","结束和开始恰好同一刻，算重叠吗？",
            "按含开始、不含结束计时，只有两个时段共同占用了一段正长度的时间，才算重叠。",
            "在交接点，前一段已经结束，后一段刚开始。没有一分钟需要同时做两件事。",
            "用较早的结束时间减去较晚的开始时间。结果为零时，两个时段只在边界接触。",
            new StudyBank.Item("同一台显微镜，甲用到 10:40，乙从 10:40 开始用。甲多用两分钟，乙的安排不变。现在共同占用多久？",
                List.of("没有共同占用","2 分钟","40 分钟"),1,"从 10:40 到 10:42 同时需要这台显微镜。")),
        new CardLesson("containment","1.2","一个时段完全落在另一个时段里，怎样算重叠长度？",
            "一个时段完全被另一个包含时，两段共有的时间就是被包含的那一段。",
            "先找较晚的起点，再找较早的终点。完整包含时，这两个点都在短时段的边界。",
            "在长纸条上叠一张短纸条。短纸条全部落在长纸条内时，重叠部分有多长？",
            new StudyBank.Item("录音室 9:05 至 9:55 被预约，清洁安排在 9:18 至 9:35。共有多少分钟冲突？",
                List.of("17 分钟","13 分钟","50 分钟"),0,"清洁从开始到结束都在预约内，35 减 18 得 17 分钟。")),
        new CardLesson("travel","1.3","两个安排不重叠，就能赶得上吗？",
            "要在下一场开始前或恰好开始时到达，空档至少要覆盖移动、等待和入场所需的全部时间。",
            "把所有路上和入场耗时相加，再跟两场之间的空档比，不能只看步行时间。",
            "从下一场开始时刻倒推，减掉入场、等候和步行时间，得到最迟出发时刻。",
            new StudyBank.Item("16:22 结束排练，16:35 集合。步行 8 分钟，等电梯 3 分钟，入场 4 分钟。立刻出发会怎样？",
                List.of("早到 5 分钟","准时到达","迟到 2 分钟"),2,"空档 13 分钟，路上和入场总共要 15 分钟，差了 2 分钟。")),
        new CardLesson("and","2.1","两个主题必须同时出现，怎样组合检索词？",
            "布尔检索中，AND 要求左右两个条件同时成立，结果取两组记录的交集。",
            "先列出含第一个主题的记录，再去掉其中没有第二个主题的记录。",
            "把两个主题画成两个圆。只拿重叠部分，任一边单独的部分都不要。",
            new StudyBank.Item("8 篇资料谈潮汐，6 篇谈发电，其中 3 篇同时谈两者。检索“潮汐 AND 发电”返回几篇？",
                List.of("11 篇","3 篇","14 篇"),1,"同时包含两个主题的只有这 3 篇。")),
        new CardLesson("or","2.2","想把同义词都纳入检索，怎样避免遗漏？",
            "布尔检索中，OR 要求至少一个条件成立，结果取并集，同一篇记录只计一次。",
            "用 OR 连同义词，命中任一词就保留。两个词都命中的资料也保留一次。",
            "先拿第一组文献，再从第二组里只补上此前没有的记录。",
            new StudyBank.Item("5 篇含“无人机”，4 篇含“无人驾驶航空器”，其中 2 篇两种说法都有。用 OR 连接后有几篇不同资料？",
                List.of("7 篇","9 篇","2 篇"),0,"两组相加后那两篇各多算一次，所以是 5 + 4 − 2 = 7 篇。"))
    );
    public String topic(){return key.equals("and")||key.equals("or")?"literature":key;}
    public static List<CardLesson> forTopic(String topic){
        return ALL.stream().filter(l->l.topic().equals(topic)).toList();
    }
    public String version() throws Exception {
        // Cover every visible phrase and the private answer so silent edits revoke old decisions.
        return Identity.sha(String.join("\u001f",TITLE,""+EDITION,topic(),key,section,question,quote,first,
            alternate,exercise.prompt(),String.join("\u001e",exercise.options()),""+exercise.answer(),exercise.why()));
    }
    public Map<String,Object> preview() throws Exception {
        return Map.of("key",key,"summary",question,"version",version());
    }
    public Map<String,Object> source(){
        return Map.of("title",TITLE,"edition",EDITION,"section",section,"quote",quote);
    }
    public Map<String,Object> problem(){
        return Map.of("prompt",exercise.prompt(),"options",exercise.options());
    }
    public Map<String,Object> feedback(int choice){
        if(choice<0||choice>=exercise.options().size())throw new IllegalArgumentException();
        return Map.of("correct",choice==exercise.answer(),"why",exercise.why());
    }
}

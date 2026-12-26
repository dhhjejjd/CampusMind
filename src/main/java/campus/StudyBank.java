package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import com.fasterxml.jackson.annotation.JsonIgnore;
import java.util.*;

/** Version 194. Keep the seed and round on the server. Preserve this generator for any open attempts. */
public final class StudyBank {
    private StudyBank() {}

    public record Item(String prompt, List<String> options, @JsonIgnore int answer, @JsonIgnore String why) {
        public Item { options = List.copyOf(options); }
    }

    // Independent practice only. Never issue these as scored questions or change a saved attempt.
    public static Map<String,Object> variant(String key,String choice) {
        if (choice!=null && !choice.matches("[0-2]")) throw new IllegalArgumentException("选项无效");
        String records="文献①只有甲，②只有乙，③同时有甲和乙，④两词都没有。";
        List<String> subsets=List.of("只有①和②","只有③","①、②和③");
        Item item=switch (key) {
            case "boundary" -> new Item("同一教室的两节课分别是 14:00–15:00 和 15:00–16:00。只把第二节开始时间提前到 14:59，重叠时长怎样变化？",
                List.of("从 0 分钟变为 1 分钟","仍是 0 分钟","从 1 分钟变为 2 分钟"),0,
                "原本两节课只在 15:00 交接。提前后，14:59 到 15:00 这一分钟两节课都要占用。");
            case "containment" -> new Item("值班时间为 14:00–15:00。把原本在值班后的十分钟面谈移到 14:25–14:35。现在两项安排重叠多久？",
                List.of("0 分钟","10 分钟","60 分钟"),1,
                "面谈从开始到结束都在值班时段内，重叠部分就是这十分钟。");
            case "travel" -> new Item("15:00 下课，下一节在另一栋楼，步行恰好需要 12 分钟。若把下一节从 15:12 提前到 15:00，下课即出发会怎样？",
                List.of("两节课重叠 12 分钟","仍能准时到达","两节课不重叠，但会迟到 12 分钟"),2,
                "两节课在 15:00 交接，可用路程时间变为零。走到下一栋楼时已是 15:12。");
            case "and" -> new Item(records+"把“甲 OR 乙”改为“甲 AND 乙”，现在能检出哪些文献？",
                subsets,1,"AND 要求两个词同时出现。只有③符合，①和②都缺少一个词。");
            case "or" -> new Item(records+"把“甲 AND 乙”改为“甲 OR 乙”，现在能检出哪些文献？",
                subsets,2,"OR 要求至少出现一个词。①和②各有一个，③两个都有，也符合。");
            default -> throw new IllegalArgumentException("未知练习");
        };
        if (choice==null) return Map.of("prompt",item.prompt(),"options",item.options());
        return Map.of("prompt",item.prompt(),"options",item.options(),"answer",item.answer(),"why",item.why());
    }

    public static List<String> prompts(String topic) {
        return switch (topic) {
            case "boundary" -> List.of("你能画出两个首尾相接的时段吗？",
                "交接那一刻分别属于哪一段？", "把后一段提前一分钟，你的判断会怎么变？");
            case "containment" -> List.of("你能在一条时间轴上画出一长一短两段安排吗？",
                "能从短的那段里挑个时刻，看看另一段在做什么吗？", "调换两项安排的叙述顺序，会改变判断吗？");
            case "travel" -> List.of("先不考虑路程，两项安排的时间关系怎样？",
                "你准备怎样算出可以用来赶路的时间？", "如果路程比预计多一分钟，你会怎样核对？");
            case "literature" -> List.of("哪些词必须出现，哪些词可以互相替代？",
                "你能用括号把需要先判断的部分圈出来吗？", "能举一篇只满足部分条件的文献，检验你的写法吗？");
            case "other" -> List.of("你想独立完成什么任务？",
                "你能说说最后一个有把握的步骤吗？", "换成自己编的简单例子，你准备先试哪一步？");
            default -> throw new IllegalArgumentException("未知疑点");
        };
    }

    public static List<Item> questions(String topic, String seed, int round) {
        if (round != 1 && round != 2) throw new IllegalArgumentException("未知卷别");
        if ("other".equals(topic)) return List.of();
        UUID id = UUID.fromString(seed);
        long key = id.getMostSignificantBits() ^ Long.rotateLeft(id.getLeastSignificantBits(), 17);
        Random rng = new Random(key ^ (round * 0x9e3779b97f4a7c15L));
        int base = (round - 1) * 4;
        if ("literature".equals(topic)) {
            return List.of(expression(rng, LABELS.get(base + rng.nextInt(2))),
                matches(rng, LABELS.get(base + 2 + rng.nextInt(2))));
        }
        var cases = new ArrayList<>(List.of("boundary", "containment", "travel", "partial"));
        if ("partial".equals(topic) || !cases.remove(topic)) throw new IllegalArgumentException("未知疑点");
        String second = cases.get(rng.nextInt(cases.size()));
        boolean reverse = rng.nextBoolean();
        return List.of(schedule(rng, SCENES.get(base + rng.nextInt(2)), reverse ? second : topic, round),
            schedule(rng, SCENES.get(base + 2 + rng.nextInt(2)), reverse ? topic : second, round));
    }

    private static Item item(Random rng, String prompt, List<String> options, int correct, String why) {
        var shuffled = new ArrayList<>(options);
        Collections.shuffle(shuffled, rng);
        return new Item(prompt, shuffled, shuffled.indexOf(options.get(correct)), why);
    }

    private record Scene(String first, String second) {}
    private static final List<Scene> SCENES = List.of(
        new Scene("电台录音", "朗读训练"), new Scene("社团面试", "摄影讲评"),
        new Scene("迎新培训", "志愿值班"), new Scene("模型制作", "画室写生"),
        new Scene("校报校对", "采访演练"), new Scene("合唱排练", "舞台走位"),
        new Scene("观星讲座", "仪器调试"), new Scene("木工体验", "陶艺示范"));
    private static final List<String> TIMING = List.of("有重叠，不能全程参加", "无重叠，不能全程参加", "无重叠，能全程参加");

    private static String clock(int minutes) {
        return String.format(Locale.ROOT, "%02d:%02d", minutes / 60, minutes % 60);
    }

    private static Item schedule(Random rng, Scene scene, String kind, int round) {
        int a = (round == 1 ? 8 : 13) * 60 + 5 * rng.nextInt(48);
        int b = a + 40 + rng.nextInt(8) * 5;
        int duration = 10 + rng.nextInt(3) * 5;
        int walk = 0;
        int c = switch (kind) {
            case "boundary" -> {
                walk = rng.nextBoolean() ? 0 : 2 + rng.nextInt(8);
                yield b;
            }
            case "containment" -> a + 5 + rng.nextInt(b - a - duration - 5);
            case "partial" -> b - 1 - rng.nextInt(duration - 1);
            case "travel" -> {
                walk = 4 + rng.nextInt(9);
                yield b + walk + rng.nextInt(5) - 2;
            }
            default -> throw new IllegalArgumentException("未知情境");
        };
        int d = c + duration;
        int overlap = Math.min(b, d) - Math.max(a, c);
        int gap = c - b;
        String prompt = scene.first + " " + clock(a) + "–" + clock(b) + "，" + scene.second + " " + clock(c) + "–" + clock(d)
            + "。转场需 " + walk + " 分钟，不另加缓冲。时段含开始、不含结束。两项都需本人到场，不能同时做。时间有重叠吗？能全程参加两项吗？";
        String why = overlap > 0
            ? (d < b ? "第二项完全落在第一项内。" : "") + "两项共同占用 " + overlap + " 分钟，不能全程参加两项。"
            : (gap == 0 ? "两段仅在端点相接，没有重叠。" : "两段没有重叠。") + "间隔 " + gap
                + " 分钟，转场需 " + walk + " 分钟，" + (gap < walk ? "来不及。" : gap == walk ? "恰好赶上。" : "能赶上。");
        return item(rng, prompt, TIMING, overlap > 0 ? 0 : gap < walk ? 1 : 2, why);
    }

    private record Tags(String x, String y, String z) {
        List<String> expressions() {
            return List.of("("+x+" OR "+y+") AND "+z, x+" OR ("+y+" AND "+z+")",
                "("+x+" AND "+y+") OR "+z, x+" AND ("+y+" OR "+z+")");
        }
        List<String> needs() {
            return List.of("必须含"+z+"，并且"+x+"和"+y+"至少含一个",
                "含"+x+"即可，或同时含"+y+"和"+z, "同时含"+x+"和"+y+"，或含"+z+"即可",
                "必须含"+x+"，并且"+y+"和"+z+"至少含一个");
        }
    }
    private static final List<Tags> LABELS = List.of(
        new Tags("湖泊","河流","水质"), new Tags("戏剧","舞蹈","教育"),
        new Tags("骑行","步行","通勤"), new Tags("棉花","大豆","灌溉"),
        new Tags("书店","图书馆","阅读"), new Tags("湿地","森林","鸟类"),
        new Tags("建筑","道路","降温"), new Tags("陶器","石器","考古"));

    private static Item expression(Random rng, Tags tags) {
        int correct = rng.nextInt(4);
        String need = tags.needs().get(correct);
        return item(rng, "标签精确匹配，OR 允许两项同时满足。要求" + need + "。哪个检索式在所有标签组合下都符合要求？",
            tags.expressions(), correct, tags.expressions().get(correct) + " 对应的条件是“" + need + "”。先算括号内的条件，再判断外层条件。");
    }

    private static Item matches(Random rng, Tags tags) {
        // Four distinct truth sets for the four expressions above, even after permuting record IDs.
        var rows = new ArrayList<>(List.of(tags.x, tags.x+"、"+tags.z, tags.y+"、"+tags.z, tags.z));
        Collections.shuffle(rows, rng);
        StringJoiner records = new StringJoiner("；");
        var hits = List.of(new StringJoiner("、"), new StringJoiner("、"), new StringJoiner("、"), new StringJoiner("、"));
        for (int i = 0; i < rows.size(); i++) {
            String id = Integer.toString(i + 1);
            records.add(id + "号 " + rows.get(i));
            var row = List.of(rows.get(i).split("、"));
            boolean x = row.contains(tags.x), y = row.contains(tags.y), z = row.contains(tags.z);
            if ((x || y) && z) hits.get(0).add(id);
            if (x || (y && z)) hits.get(1).add(id);
            if ((x && y) || z) hits.get(2).add(id);
            if (x && (y || z)) hits.get(3).add(id);
        }
        int correct = rng.nextInt(4);
        return item(rng, "模拟库按标签精确匹配，OR 允许两项同时满足。" + records + "。检索式 "
                + tags.expressions().get(correct) + " 命中的全部编号是哪一组？",
            hits.stream().map(StringJoiner::toString).toList(), correct,
            "逐条核对，" + tags.needs().get(correct) + "。符合条件的编号为 " + hits.get(correct) + "。");
    }
}

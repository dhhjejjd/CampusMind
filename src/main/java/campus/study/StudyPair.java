package campus.study;

import java.util.*;
import static campus.infra.Values.number;

/** Edition 2. Generate both forms from a single situation. The follow-up seed only changes the second start or operator. */
public final class StudyPair {
    public static List<StudyBank.Item> bank(Map<String,Object> row,int round){
        if(row.containsKey("edition")&&number(row,"edition")==2)
            return StudyPair.questions(row,round);
        return StudyBank.questions(row.get("topic").toString(),row.get(round==1?"initial_seed":"follow_seed").toString(),round);
    }

    private StudyPair(){}
    private record Pair(StudyBank.Item first,StudyBank.Item next,String change){}
    private static Random seed(Object value){
        UUID id=UUID.fromString(value.toString());
        return new Random(id.getMostSignificantBits()^Long.rotateLeft(id.getLeastSignificantBits(),17));
    }
    private static List<Pair> pairs(Map<String,Object> row){
        var rng=seed(row.get("initial_seed"));
        var follow=seed(row.get("follow_seed"));
        String topic=row.get("topic").toString();
        if(topic.equals("literature"))return List.of(search(rng,false),search(rng,true));
        var kinds=new ArrayList<>(List.of("boundary","containment","travel"));
        if(!kinds.remove(topic))throw new IllegalArgumentException("未知主题");
        return List.of(schedule(rng,follow,topic,"读书会","采访"),
            schedule(rng,follow,kinds.get(rng.nextInt(kinds.size())),"志愿值班","画室写生"));
    }
    public static List<StudyBank.Item> questions(Map<String,Object> row,int round){
        if(round!=1&&round!=2)throw new IllegalArgumentException("轮次无效");
        return pairs(row).stream().map(p->round==1?p.first:p.next).toList();
    }
    public static List<String> changes(Map<String,Object> row){
        if(row.get("next_at")==null)return List.of();
        if(number(row,"edition")==2)return pairs(row).stream().map(Pair::change).toList();
        // Historical edition 1 used independently seeded situations. Do not imply that just one condition changed.
        var before=StudyPair.bank(row,1);
        var after=StudyPair.bank(row,2);
        return List.of(legacy(before.get(0),after.get(0)),legacy(before.get(1),after.get(1)));
    }
    private static String legacy(StudyBank.Item before,StudyBank.Item after){
        return "旧版复测使用不同情境。上次："+before.why()+" 这次："+after.why();
    }
    private static String clock(int minute){
        return String.format(Locale.ROOT,"%02d:%02d",minute/60,minute%60);
    }
    private static final List<String> TIMES=List.of("有重叠，不能全程参加","无重叠，不能全程参加","无重叠，能全程参加");
    private record Schedule(String one,String two,int begin,int end,int duration,int walk,List<String> options){
        StudyBank.Item item(int start){
            int overlap=Math.min(end,start+duration)-start,gap=start-end;
            String prompt=one+" "+clock(begin)+"–"+clock(end)+"，"+two+" "+clock(start)+"–"+clock(start+duration)
                +"。转场需 "+walk+" 分钟，不另加缓冲。时段含开始、不含结束。两项都需本人到场，不能同时做。时间有重叠吗？能全程参加两项吗？";
            String why=overlap>0?"两项共同占用 "+overlap+" 分钟，无法全程参加。":
                (gap==0?"两段只在端点相接。":"两段不重叠。")+"间隔 "+gap+" 分钟，转场需 "+walk+" 分钟，"+(gap<walk?"来不及。":"能赶上。");
            return new StudyBank.Item(prompt,options,options.indexOf(TIMES.get(overlap>0?0:gap<walk?1:2)),why);
        }
    }
    private static Pair schedule(Random rng,Random follow,String kind,String one,String two){
        int a=480+rng.nextInt(60)*5,b=a+45+rng.nextInt(6)*5,duration=10+5*rng.nextInt(3);
        int walk=kind.equals("travel")?5+rng.nextInt(8):0;
        int start=switch(kind){
            case "boundary" -> b;
            case "containment" -> a+5+rng.nextInt(b-a-duration-5);
            default -> b+walk+rng.nextInt(5)-2;
        };
        int moved=switch(kind){
            case "boundary" -> b+(follow.nextBoolean()?1:-1)*(1+follow.nextInt(4));
            case "containment" -> b-follow.nextInt(4);
            default -> b+walk+(start<b+walk?follow.nextInt(3):-1-follow.nextInt(3));
        };
        var options=new ArrayList<>(TIMES);
        Collections.shuffle(options,rng);
        var scene=new Schedule(one,two,a,b,duration,walk,options);
        var first=scene.item(start);
        var next=scene.item(moved);
        return new Pair(first,next,"只把"+two+"的开始时间从 "+clock(start)+" 移到 "+clock(moved)
            +"，时长和转场时间不变。上次："+first.why()+" 这次："+next.why());
    }

    private static final List<List<String>> TERMS=List.of(List.of("湖泊","河流","水质"),List.of("戏剧","舞蹈","教育"),
        List.of("骑行","步行","通勤"),List.of("棉花","大豆","灌溉"));
    private static Pair search(Random rng,boolean nested){
        var words=TERMS.get((nested?2:0)+rng.nextInt(2));
        String x=words.get(0),y=words.get(1),z=words.get(2);
        var records=new ArrayList<>(List.of(x+"、"+z,y+"、"+z,x+"、"+y+"、"+z,x+"、"+y,z));
        Collections.shuffle(records,rng);
        var list=new StringJoiner("；");
        var both=new StringJoiner("、");var either=new StringJoiner("、");var single=new StringJoiner("、");
        for(int i=0;i<records.size();i++){
            String id=String.valueOf(i+1);
            list.add(id+"号 "+records.get(i));
            var labels=List.of(records.get(i).split("、"));
            if(nested&&!labels.contains(z))continue;
            boolean left=labels.contains(x),right=labels.contains(y);
            if(left&&right)both.add(id);
            if(left||right)either.add(id);
            if(left!=right)single.add(id);
        }
        var options=new ArrayList<>(List.of(both.toString(),either.toString(),single.toString()));
        Collections.shuffle(options,rng);
        String prompt="标签精确匹配，OR 允许同时命中。"+list+"。检索式 ";
        String suffix=(nested?") AND "+z:"")+" 命中的全部编号是哪一组？";
        String required=nested?"先保留含"+z+"的记录。":"";
        var and=new StudyBank.Item(prompt+(nested?"(":"")+x+" AND "+y+suffix,options,options.indexOf(both.toString()),
            required+"必须同时含"+x+"和"+y+"，命中 "+both+" 号。");
        var or=new StudyBank.Item(prompt+(nested?"(":"")+x+" OR "+y+suffix,options,options.indexOf(either.toString()),
            required+"含"+x+"和"+y+"中的至少一个就符合，命中 "+either+" 号。");
        boolean narrow=rng.nextBoolean();
        return new Pair(narrow?or:and,narrow?and:or,"只把"+x+"与"+y+"之间的 "+(narrow?"OR 改成 AND":"AND 改成 OR")
            +"，其余条件不变。"+single+" 号只含这两个词中的一个，因此"+(narrow?"不再命中。":"新增命中。"));
    }
}

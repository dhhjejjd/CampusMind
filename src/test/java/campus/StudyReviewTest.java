package campus;

import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.study.StudyBank;
import campus.study.StudyPair;
import campus.venue.*;
import campus.web.*;
import java.nio.file.*;
import java.sql.DriverManager;
import java.util.*;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class StudyReviewTest {
    static Map<String,Object> row(String topic,int seed){
        var r=new HashMap<String,Object>();
        r.put("id","example");r.put("topic",topic);r.put("edition",2);
        r.put("initial_seed",new UUID(7,seed).toString());r.put("follow_seed",new UUID(13,seed+5).toString());
        return r;
    }

    private static final Pattern PERIOD=Pattern.compile("(\\d{2}):(\\d{2})");
    private static int[] times(StudyBank.Item item){
        var minutes=PERIOD.matcher(item.prompt()).results()
            .mapToInt(m->Integer.parseInt(m.group(1))*60+Integer.parseInt(m.group(2))).toArray();
        assertEquals(4,minutes.length);
        var duration=Pattern.compile("转场需 (\\d+) 分钟").matcher(item.prompt());
        assertTrue(duration.find());
        int walk=Integer.parseInt(duration.group(1));
        var occupied=new BitSet();
        occupied.set(minutes[0],minutes[1]);
        boolean clash=!occupied.get(minutes[2],minutes[3]).isEmpty();
        String expected=clash?"有重叠，不能全程参加":minutes[2]-minutes[1]<walk?"无重叠，不能全程参加":"无重叠，能全程参加";
        assertEquals(expected,item.options().get(item.answer()));
        return minutes;
    }

    @Test void onlySecondIntervalMovesAndItsLengthIsFixed(){
        for(String topic:List.of("boundary","travel","containment")){
            for(int sample=0;sample<96;sample++){
                var data=row(topic,sample);
                var before=StudyLab.bank(data,1);
                var after=StudyLab.bank(data,2);
                assertEquals(2,before.size());
                assertEquals(2,after.size());
                for(int i=0;i<2;i++){
                    var a=before.get(i);var b=after.get(i);
                    var first=times(a);var next=times(b);
                    assertEquals(first[0],next[0]);assertEquals(first[1],next[1]);
                    assertNotEquals(first[2],next[2]);
                    assertEquals(first[3]-first[2],next[3]-next[2]);
                    assertEquals(PERIOD.matcher(a.prompt()).replaceAll(""),PERIOD.matcher(b.prompt()).replaceAll(""));
                    assertEquals(a.options(),b.options());
                }
            }
        }
    }

    private static void verifyTerms(StudyBank.Item item) {
        var query=Pattern.compile("检索式 \\(?([^ ]+) (AND|OR) ([^ )]+)(?:\\) AND ([^ ]+))? 命中").matcher(item.prompt());
        assertTrue(query.find(),item.prompt());
        var records=Pattern.compile("(\\d)号 ([^；。]+)").matcher(item.prompt());
        var found=new StringJoiner("、");
        while(records.find()){
            var labels=Set.of(records.group(2).split("、"));
            boolean x=labels.contains(query.group(1)),y=labels.contains(query.group(3));
            if(query.group(4)!=null&&!labels.contains(query.group(4)))continue;
            if("AND".equals(query.group(2))?x&&y:x||y)found.add(records.group(1));
        }
        assertEquals(3,new HashSet<>(item.options()).size());
        assertEquals(found.toString(),item.options().get(item.answer()));
    }

    @Test void oneOperatorChangesWithoutChangingLabelsOrRecordOrder(){
        for(int i=0;i<64;i++){
            var data=row("literature",i);
            for(int item=0;item<2;item++){
                var first=StudyLab.bank(data,1).get(item);var next=StudyLab.bank(data,2).get(item);
                verifyTerms(first);verifyTerms(next);
                assertEquals(first.options(),next.options());
                assertNotEquals(first.answer(),next.answer());
                assertEquals(first.prompt().replace(" AND "," OR "),next.prompt().replace(" AND "," OR "));
                assertEquals(item==0?0:1,next.prompt().split("\\) AND ").length-1);
            }
        }
    }

    @Test void feedbackOnlyAfterCompletionAndOldEditionsKeepTheirForms(){
        var data=row("travel",1);
        data.put("first_at",12345L);data.put("first_a",1);data.put("first_b",1);
        assertTrue(StudyPair.changes(data).isEmpty());
        long start=12345+20*3600,stop=12345+28*3600;
        assertEquals("waiting",StudyLab.view(data,start-1).get("stage"));
        assertEquals("ready",StudyLab.view(data,start).get("stage"));
        assertFalse(StudyLab.view(data,stop-1).containsKey("result"));
        assertEquals("missed",StudyLab.view(data,stop).get("stage"));
        data.put("next_at",start);data.put("next_a",1);data.put("next_b",0);
        assertEquals(2,StudyPair.changes(data).size());
        data.put("edition",1);
        assertEquals(StudyBank.questions("travel",data.get("initial_seed").toString(),1),StudyLab.bank(data,1));
        assertEquals(StudyBank.questions("travel",data.get("follow_seed").toString(),2),StudyLab.bank(data,2));
        assertTrue(StudyPair.changes(data).stream().allMatch(s->s.startsWith("旧版")));
    }

    @Test void allHintChoicesAreDistinctAndFreeOfIdentifiersOrQuestionData(){
        for(var topic:StudyHelp.TOPICS){
            var options=StudyReview.choices(topic);
            assertEquals(3,new HashSet<>(options).size());
            assertTrue(options.stream().noneMatch(s->s.matches(".*[0-9@].*")||s.contains("答案")));
        }
        assertThrows(IllegalArgumentException.class,()->StudyReview.choices("custom"));
    }

    @Test void erasureCascadesOnlyForOwnerAndDDLCanBeReplayed()throws Exception{
        try(var c=DriverManager.getConnection("jdbc:h2:mem:;MODE=MySQL;DATABASE_TO_LOWER=TRUE")){
            change(c,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(String file:List.of("src/main/webapp/WEB-INF/study-help.sql","lab/study-help.sql"))
                for(String ddl:Files.readString(Path.of(file)).split(";"))if(!ddl.isBlank())change(c,ddl);
            for(String u:List.of("alice","bob")){
                change(c,"INSERT INTO study_receipt(booking,student,checked_at) VALUES(?,?,2)",u,u);
                change(c,"INSERT INTO study_probe(id,student,context_id,topic,edition,created,initial_seed,follow_seed) VALUES(?,?,?,'boundary',2,1,?,?)",u,u,u,u,u);
                change(c,"INSERT INTO study_appeal(id,probe_id,round_no,item_no,reason,state,created) VALUES(?,?,1,0,'wrong','pending',1)",u,u);
                change(c,"INSERT INTO study_hint(id,review_id,student,topic,choice_no,state,authorized) VALUES(?,?,?,'boundary',1,'pending',1)",u,u,u);
            }
            StudyLab.erase(c,"alice");
            for(String table:List.of("study_appeal","study_receipt","study_probe","study_hint")){
                var remaining=rows(c,"SELECT * FROM "+table);
                assertEquals(1,remaining.size());
                assertTrue(remaining.get(0).toString().contains("bob"));
            }
        }
    }
}

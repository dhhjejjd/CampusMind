package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class StudyWindowTest {
    @Test void clocksAndDisclosure() throws Exception{
        var row=new HashMap<String,Object>();
        for(String key:List.of("id","initial_seed","follow_seed"))row.put(key,UUID.randomUUID().toString());
        row.put("topic","literature");
        assertFalse(StudyLab.view(row,0).containsKey("result"));
        row.put("first_at",100L);row.put("first_a",0);row.put("first_b",1);
        var waiting=StudyLab.view(row,100L+20*3600-1);
        assertEquals("waiting",waiting.get("stage"));
        var next=StudyLab.view(row,100L+20*3600);
        assertEquals("ready",next.get("stage"));assertEquals(2,next.get("round"));
        assertEquals(next,StudyLab.view(row,100L+28*3600-1));
        assertFalse(next.containsKey("result"));
        assertNotEquals(waiting.get("questions"),next.get("questions"));
        for(var key:List.of("initial_seed","follow_seed"))assertFalse(Api.json.writeValueAsString(next).contains(row.get(key).toString()));
        assertEquals(List.of(),StudyLab.view(row,100L+28*3600).get("questions"));
        row.put("next_at",100L+20*3600);row.put("next_a",1);row.put("next_b",0);
        assertEquals("complete",StudyLab.view(row,100L+28*3600).get("stage"));
    }
}

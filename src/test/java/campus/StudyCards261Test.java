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

class StudyCards261Test {
    @Test void halfOpenDeadline(){
        assertTrue(StudyCards.current(100,120,900));
        assertTrue(StudyCards.current(899,120,900));
        assertFalse(StudyCards.current(900,120,900));
        assertFalse(StudyCards.current(901,120,900));
        assertTrue(StudyCards.current(1019,120,1800));
        assertFalse(StudyCards.current(1020,120,1800));
        assertFalse(StudyCards.current(1021,120,1800));
    }
    @Test void catalogIsSeparateFromIndependentPractice()throws Exception{
        var keys=Set.of("boundary","containment","travel","and","or");
        assertEquals(5,CardLesson.ALL.size());
        assertEquals(2,CardLesson.forTopic("literature").size());
        assertEquals(List.of(),CardLesson.forTopic("other"));
        var versions=new HashSet<String>();
        var sections=new HashSet<String>();
        var prompts=new HashSet<String>();
        for(var lesson:CardLesson.ALL){
            assertTrue(keys.contains(lesson.key()));
            assertTrue(versions.add(lesson.version()));
            assertTrue(sections.add(lesson.section()));
            assertTrue(prompts.add(lesson.exercise().prompt()));
            assertNotEquals(lesson.alternate(),lesson.first());
            assertEquals(Set.of("prompt","options"),lesson.problem().keySet());
            assertEquals(Set.of("summary","version","key"),lesson.preview().keySet());
            assertEquals(Set.of("title","edition","section","quote"),lesson.source().keySet());
            for(int i=0;i<3;i++)assertEquals(i==lesson.exercise().answer(),lesson.feedback(i).get("correct"));
            assertThrows(IllegalArgumentException.class,()->lesson.feedback(3));
            assertThrows(IllegalArgumentException.class,()->lesson.feedback(-1));
            for(var key:keys)assertNotEquals(lesson.exercise().prompt(),StudyBank.variant(key,null).get("prompt"));
            var newQuote=new CardLesson(lesson.key(),lesson.section(),lesson.question(),lesson.quote()+"。",lesson.first(),lesson.alternate(),lesson.exercise());
            assertNotEquals(lesson.version(),newQuote.version());
        }
    }
}

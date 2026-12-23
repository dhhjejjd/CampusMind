package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import campus.service.StudyMemory.Schedule;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class StudyMemoryTest {
    @Test void correctBeforeDeadlineNeverMovesReviewAndDeadlineIsInclusive() {
        var retry = StudyMemory.nextReview(null, false, 100);
        assertEquals(new Schedule(0, 700), retry);
        assertEquals(retry, StudyMemory.nextReview(retry, true, 699));
        assertEquals(new Schedule(1, 87100), StudyMemory.nextReview(retry, true, 700));
    }

    @Test void scheduleSaturatesAndIncorrectAnswerResetsEvenWhenEarly() {
        long at = 2_200_000_000L;
        Schedule schedule = null;
        for (int stage = 1; stage <= 7; stage++) {
            int days = new int[]{1, 3, 7, 14, 30, 30, 30}[stage - 1];
            schedule = StudyMemory.nextReview(schedule, true, at);
            assertEquals(new Schedule(Math.min(stage, 5), at + 86400L * days), schedule);
            at = schedule.due();
        }
        assertEquals(new Schedule(0, at + 599), StudyMemory.nextReview(schedule, false, at - 1));
    }
}

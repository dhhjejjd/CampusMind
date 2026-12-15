package campus;

import org.junit.jupiter.api.Test;
import java.nio.file.*;
import java.sql.DriverManager;
import static org.junit.jupiter.api.Assertions.*;

class StudyEraseTest {
    @Test void noDdlAndOnlyDeleteOneStudentsHistory() throws Exception {
        try(var c=DriverManager.getConnection("jdbc:h2:mem:erase192;MODE=MySQL;DATABASE_TO_LOWER=TRUE")){
            StudyHelp.erase(c,"alice");
            Api.change(c,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(String ddl:Files.readString(Path.of("src/main/webapp/WEB-INF/study-help.sql")).split(";"))
                if(!ddl.isBlank())Api.change(c,ddl);
            Api.change(c,"CREATE TABLE calendar_lock(id INT PRIMARY KEY)");
            Api.change(c,"INSERT INTO calendar_lock VALUES(1)");
            for(String user:new String[]{"alice","bob"}){
                Api.change(c,"INSERT INTO study_request(id,student,topic,channel,created,expires) VALUES(?,?,'other','peer',1,2)",user,user);
                Api.change(c,"INSERT INTO study_replay VALUES(?,?)",user,user);
            }
            c.setAutoCommit(false);
            StudyHelp.erase(c,"alice");
            c.rollback();
            assertEquals(2,Api.rows(c,"SELECT * FROM study_replay").size());
            StudyHelp.erase(c,"alice");
            c.commit();
            assertEquals("bob",Api.rows(c,"SELECT * FROM study_request").get(0).get("student"));
            assertEquals(1,Api.rows(c,"SELECT * FROM study_request").size());
            assertEquals(1,Api.rows(c,"SELECT * FROM study_replay").size());
        }
    }
}

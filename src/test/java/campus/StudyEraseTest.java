package campus;

import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.study.StudyInput;
import campus.venue.*;
import campus.web.*;
import java.nio.file.*;
import java.sql.DriverManager;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class StudyEraseTest {
    @Test void removeOneMemoryKeepsOtherConceptsAndRejectsStaleRevision() throws Exception {
        String url="jdbc:h2:mem:removeOne296;MODE=MySQL;DATABASE_TO_LOWER=TRUE";
        try(var c=DriverManager.getConnection(url)){
            Api.change(c,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(String ddl:Files.readString(Path.of("src/main/webapp/WEB-INF/study-help.sql")).split(";")) if(!ddl.isBlank())Api.change(c,ddl);
            Api.change(c,"CREATE TABLE identities(uid VARCHAR(64) PRIMARY KEY)"); Api.change(c,"INSERT INTO identities VALUES('a')");
            c.setAutoCommit(false); String empty=StudyHelp.revision(c,"a");
            StudyHelp.updateMemory(c,"a",empty,"travel","0",100); String rev=StudyHelp.revision(c,"a");
            StudyHelp.updateMemory(c,"a",rev,"or","2",100); rev=StudyHelp.revision(c,"a");
            final String stale=rev;
            var after=StudyHelp.removeMemory(c,"a",rev,"travel",100);
            assertEquals(1,((java.util.List<?>)after.get("items")).size());
            assertThrows(StudyInput.Changed.class,()->StudyHelp.removeMemory(c,"a",stale,"or",100));
            assertThrows(SecurityException.class,()->StudyHelp.checkMemoryOwner("forgetOne",null,"a"));
            var current=StudyHelp.revision(c,"a");
            assertEquals(current,StudyHelp.removeMemory(c,"a",current,"travel",101).get("revision"));
            assertThrows(IllegalArgumentException.class,()->StudyHelp.removeMemory(c,"a",current,"literature",101));
            assertTrue(((java.util.List<?>)StudyHelp.removeMemory(c,"a",current,"or",101).get("items")).isEmpty());
            c.rollback();
        }
    }
    @Test void competingDevicesMustRefreshBeforeSecondWrite() throws Exception {
        String url="jdbc:h2:mem:twoDevices285;MODE=MySQL;DATABASE_TO_LOWER=TRUE;LOCK_TIMEOUT=5000";
        try(var anchor=DriverManager.getConnection(url)){
            Api.change(anchor,"CREATE TABLE identities(uid VARCHAR(64) PRIMARY KEY)");
            Api.change(anchor,"INSERT INTO identities VALUES('student')");
            Api.change(anchor,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(String ddl:Files.readString(Path.of("src/main/webapp/WEB-INF/study-help.sql")).split(";"))
                if(!ddl.isBlank())Api.change(anchor,ddl);
            var pool=java.util.concurrent.Executors.newFixedThreadPool(2);
            try{
                for(int round=0;round<2;round++){
                    var start=new java.util.concurrent.CyclicBarrier(2);
                    String version=StudyHelp.revision(anchor,"student");
                    var writes=new java.util.ArrayList<java.util.concurrent.Future<Boolean>>();
                    for(String key:new String[]{"travel",round==0?"or":null}){
                        writes.add(pool.submit(()->{
                            try(var c=DriverManager.getConnection(url)){
                                c.setTransactionIsolation(java.sql.Connection.TRANSACTION_READ_COMMITTED);
                                c.setAutoCommit(false);
                                start.await(5,java.util.concurrent.TimeUnit.SECONDS);
                                StudyHelp.lockStudent(c,"student");
                                try{
                                    StudyHelp.updateMemory(c,"student",version,key,key==null?null:"2",100);
                                    c.commit();
                                    return true;
                                }catch(StudyInput.Changed stale){
                                    c.rollback();
                                    return false;
                                }
                            }
                        }));
                    }
                    boolean first=writes.get(0).get(10,java.util.concurrent.TimeUnit.SECONDS);
                    boolean second=writes.get(1).get(10,java.util.concurrent.TimeUnit.SECONDS);
                    assertNotEquals(first,second);
                    assertNotEquals(version,StudyHelp.revision(anchor,"student"));
                    var entries=Api.rows(anchor,"SELECT concept FROM study_memory");
                    if(round==0)assertEquals(1,entries.size());
                    else assertEquals(second,entries.isEmpty());
                }
            }finally{pool.shutdownNow();}
        }
    }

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

    @Test void explicitPracticeSurvivesSessionAndRejectsDelayedSaveAfterClear() throws Exception {
        String url="jdbc:h2:mem:review284;MODE=MySQL;DATABASE_TO_LOWER=TRUE";
        try(var anchor=DriverManager.getConnection(url)){
            Api.change(anchor,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(int pass=0;pass<2;pass++)
                for(String ddl:Files.readString(Path.of("src/main/webapp/WEB-INF/study-help.sql")).split(";"))
                    if(!ddl.isBlank())Api.change(anchor,ddl);
            Api.change(anchor,"CREATE TABLE calendar_lock(id INT PRIMARY KEY)");
            Api.change(anchor,"INSERT INTO calendar_lock VALUES(1)");
            String emptyA=StudyHelp.revision(anchor,"a"),emptyB=StudyHelp.revision(anchor,"b");
            assertNotEquals(emptyA,emptyB);
            for(String action:java.util.List.of("variant","memory","remember","forget","forgetOne")){
                assertThrows(SecurityException.class,()->StudyHelp.checkMemoryOwner(action,"a","b"));
                StudyHelp.checkMemoryOwner(action,"a","a");
                if(!action.equals("variant"))assertThrows(SecurityException.class,()->StudyHelp.checkMemoryOwner(action,null,"a"));
            }
            assertThrows(StudyInput.Changed.class,()->StudyHelp.updateMemory(anchor,"b",emptyA,"travel","2",0));
            String version;
            try(var c=DriverManager.getConnection(url)){
                c.setAutoCommit(false);
                assertThrows(IllegalArgumentException.class,()->StudyHelp.updateMemory(c,"a",emptyA,"invalid","0",1));
                StudyHelp.updateMemory(c,"a",emptyA,"travel","0",10);
                version=StudyHelp.revision(c,"a");
                assertThrows(StudyInput.Changed.class,()->StudyHelp.updateMemory(c,"a",emptyA,"travel","0",10));
                c.commit();
            }
            try(var c=DriverManager.getConnection(url)){
                c.setAutoCommit(false);
                assertEquals(version,StudyHelp.revision(c,"a"));
                assertEquals(java.util.List.of(),StudyHelp.memory(c,"b",10).get("items"));
                StudyHelp.updateMemory(c,"b",emptyB,"or","2",10);
                StudyHelp.updateMemory(c,"a",version,"travel","2",609);
                assertEquals(610L,Api.rows(c,"SELECT due_at FROM study_memory WHERE student='a'").get(0).get("due_at"));
                long now=610;
                for(int d:new int[]{1,3,7,14,30,30}){
                    StudyHelp.updateMemory(c,"a",StudyHelp.revision(c,"a"),"travel","2",now);
                    now+=d*86400;
                    assertEquals(now,Api.rows(c,"SELECT due_at FROM study_memory WHERE student='a'").get(0).get("due_at"));
                }
                StudyHelp.updateMemory(c,"a",StudyHelp.revision(c,"a"),"boundary","1",now-1000);
                assertEquals("boundary",Api.rows(c,"SELECT concept FROM study_memory WHERE student='a' ORDER BY due_at").get(0).get("concept"));
                c.commit();
                String before=StudyHelp.revision(c,"a");
                StudyHelp.updateMemory(c,"a",before,null,null,now);
                c.rollback();
                assertEquals(before,StudyHelp.revision(c,"a"));
                StudyHelp.updateMemory(c,"a",before,null,null,now);
                c.commit();
                assertEquals(java.util.List.of(),StudyHelp.memory(c,"a",now).get("items"));
                assertThrows(StudyInput.Changed.class,()->StudyHelp.updateMemory(c,"a",before,"travel","2",100));
                assertThrows(StudyInput.Changed.class,()->StudyHelp.updateMemory(c,"a",emptyA,"travel","2",100));
                StudyHelp.erase(c,"a");
                assertEquals(emptyA,StudyHelp.revision(c,"a"));
                assertEquals(1,Api.rows(c,"SELECT * FROM study_memory WHERE student='b'").size());
                StudyHelp.erase(c,"b");
                assertTrue(Api.rows(c,"SELECT * FROM study_memory").isEmpty());
            }
        }
    }
}

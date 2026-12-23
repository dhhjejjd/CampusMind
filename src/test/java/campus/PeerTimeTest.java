package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class PeerTimeTest {
    @Test void revokeOnlyActiveRecords() throws Exception {
        try(var c=java.sql.DriverManager.getConnection("jdbc:h2:mem:peer193;MODE=MySQL;DATABASE_TO_LOWER=TRUE")){
            Api.change(c,"CREATE TABLE events(id INT PRIMARY KEY)");
            for(String ddl:java.nio.file.Files.readString(java.nio.file.Path.of("src/main/webapp/WEB-INF/study-help.sql")).split(";"))
                if(!ddl.isBlank())Api.change(c,ddl);
            Api.change(c,"INSERT INTO peer_skill VALUES('topic','a','travel','approved',1,NULL)");
            Api.change(c,"INSERT INTO peer_slot VALUES('old','topic',100,3,0),('next','topic',1500,3,0)");
            Api.change(c,"INSERT INTO peer_booking VALUES('one','old','b','d','accepted',1,1),('two','next','c','d','held',1000,1),('three','next','e','d','held',1001,1),('four','next','f','d','accepted',1,1)");
            org.junit.jupiter.api.Assertions.assertTrue(PeerStudy.serverTime(c)>0);
            PeerStudy.cancelDemand(c,"d",1000);
            assertEquals(2,Api.rows(c,"SELECT id FROM peer_booking WHERE state='cancelled'").size());
            assertEquals(2,Api.rows(c,"SELECT id FROM peer_booking WHERE id IN ('one','two') AND state<>'cancelled'").size());
        }
    }
    @Test void sevenDaysNotFourteen(){
        var sixBeforeSixAfter=new java.util.ArrayList<Long>();
        for(int i=1;i<=6;i++){
            sixBeforeSixAfter.add(-500000L+900L*i);
            sixBeforeSixAfter.add(500000L+900L*i);
        }
        assertEquals(true,PeerStudy.allowedLoad(sixBeforeSixAfter,0));
        var twelve=java.util.stream.LongStream.range(0,12).map(i->i*900).boxed().toList();
        assertEquals(false,PeerStudy.allowedLoad(twelve,604799));
        assertEquals(true,PeerStudy.allowedLoad(twelve,604800));
    }
    @Test void deadlinesAreExclusive(){
        assertEquals("held",PeerStudy.status("held",1200,1120,1119));
        assertEquals("expired",PeerStudy.status("held",1200,1120,1120));
        assertEquals("accepted",PeerStudy.status("accepted",1200,1120,2099));
        assertEquals("ended",PeerStudy.status("accepted",1200,1120,2100));
        assertEquals("cancelled",PeerStudy.status("cancelled",1200,1120,2100));
    }
}

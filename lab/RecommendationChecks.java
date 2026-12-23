package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.sql.*;
import java.util.*;

/** Isolated fixture for the production read tool. No application database is opened. */
public class RecommendationChecks {
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);System.out.println("PASS "+label);}
    public static void main(String[] args)throws Exception{
        try(var c=DriverManager.getConnection("jdbc:h2:mem:recommend;MODE=MySQL;DATABASE_TO_LOWER=TRUE","sa","");var s=c.createStatement()){
            s.execute("CREATE TABLE events(id INT PRIMARY KEY,title VARCHAR(160),place VARCHAR(80),starts BIGINT,ends BIGINT,deadline BIGINT,capacity INT,phase VARCHAR(12))");
            s.execute("CREATE TABLE tickets(id INT PRIMARY KEY,event_id INT,student VARCHAR(64),state VARCHAR(16),expires BIGINT)");
            s.execute("CREATE TABLE identities(uid VARCHAR(64),personalized INT)");
            s.execute("CREATE TABLE attendance_rule(event_id INT,register_at BIGINT)");
            s.execute("INSERT INTO identities VALUES('a',1),('b',0)");
            s.execute("INSERT INTO events VALUES(1,'田径训练','操场',200,300,190,8,'live'),(2,'运动体验','体育馆',299,350,180,8,'live'),(3,'羽毛球训练','体育馆',300,370,200,8,'live'),(4,'阅读会','东馆',160,180,150,1,'live'),(5,'待开放','东馆',400,450,380,5,'live')");
            s.execute("INSERT INTO attendance_rule VALUES(5,110)");
            s.execute("INSERT INTO tickets VALUES(1,1,'a','booked',0),(2,4,'someone','booked',0)");
            var recommended=StudentRecommendations.query(c,"a","推荐适合我的活动",List.of(),100);
            check(recommended.facts().size()==2,"omit own ticket, overlapping event and unopened registration");
            check(recommended.facts().get(0).get("id").equals(3),"end equals start is compatible and sport ranks first");
            check(recommended.facts().get(0).get("reason").toString().contains("同主题"),"opt-in preference is grounded in own ticket");
            var prior=List.<Map<String,Object>>of(Map.of("facts",Api.json.valueToTree(List.of(Map.of("id",2))),"filters",Api.json.createObjectNode()));
            var ref=StudentRecommendations.query(c,"a","第一场和我的行程有冲突吗",prior,100);
            check(ref.facts().get(0).get("schedule").toString().contains("行程重叠"),"referenced overlap is explicitly identified");
            check(StudentRecommendations.query(c,"a","推荐有余位的活动",List.of(),100).facts().size()==1,"seat filter excludes the full event");
            s.execute("UPDATE identities SET personalized=0 WHERE uid='a'");
            check(StudentRecommendations.query(c,"a","推荐适合我的活动",List.of(),100).facts().stream().noneMatch(r->r.get("reason").toString().contains("同主题")),"opt-out removes history-derived ranking reasons");
            check(StudentRecommendations.query(c,"b","推荐适合我的活动",List.of(),100).facts().stream().anyMatch(r->r.get("id").equals(2)),"other student's booking does not create a conflict");
            s.execute("UPDATE tickets SET state='offered',expires=99 WHERE id=1");
            check(StudentRecommendations.query(c,"a","推荐适合我的活动",List.of(),100).facts().stream().anyMatch(r->r.get("id").equals(2)),"expired invitation no longer blocks schedule");
        }
    }
}

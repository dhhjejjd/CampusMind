package campus;

import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import java.sql.DriverManager;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.neo4j.driver.AuthTokens;
import org.neo4j.driver.GraphDatabase;
import static org.junit.jupiter.api.Assertions.*;

class VenueGraphTest {
    @Test
    @EnabledIfEnvironmentVariable(named="CAMPUS_EMPTY_GRAPH_TEST_PORT", matches="[0-9]+")
    void graphUsesOnlyRegisteredVenues() throws Exception {
        String endpoint = "bolt://127.0.0.1:" + System.getenv("CAMPUS_EMPTY_GRAPH_TEST_PORT");
        try (var graph = GraphDatabase.driver(endpoint, AuthTokens.none());
             var session = graph.session();
             var c = DriverManager.getConnection("jdbc:h2:mem:venue_graph;MODE=MySQL;DATABASE_TO_LOWER=TRUE");
             var sql = c.createStatement()) {
            assertEquals(0,session.run("MATCH (n) RETURN count(n)").single().get(0).asInt(),
                    "This test requires an empty disposable graph");
            for (String ddl : List.of("CREATE TABLE calendar_lock(id INT)", "INSERT INTO calendar_lock VALUES(1)",
                    "CREATE TABLE campus_venues(name VARCHAR PRIMARY KEY)",
                    "CREATE TABLE events(id INT,title VARCHAR,place VARCHAR,phase VARCHAR)",
                    "CREATE TABLE tickets(student VARCHAR,event_id INT,state VARCHAR)",
                    "CREATE TABLE identities(uid VARCHAR,status VARCHAR,personalized INT)")) sql.execute(ddl);
            sql.execute("INSERT INTO campus_venues VALUES('讲堂群'),('新增登记场馆')");
            sql.execute("INSERT INTO events VALUES(1,'讲座','讲堂群','live'),(2,'历史活动','未登记的测试地点','live'),(3,'研讨','新增登记场馆','live')");
            sql.execute("INSERT INTO identities VALUES('student','active',1)");
            sql.execute("INSERT INTO tickets VALUES('student',1,'booked'),('student',2,'booked')");
            session.run("CREATE (:Activity {id:2,campusManaged:true})").consume();
            CampusRelay.syncGraph(c,session,VenueDirectory.RETIRED::contains);
            CampusRelay.syncGraph(c,session,VenueDirectory.RETIRED::contains);
            assertEquals(List.of("讲堂群","新增登记场馆"),session.run(
                    "MATCH (a:Activity) RETURN a.place ORDER BY a.id").list(r->r.get(0).asString()));
            assertEquals(List.of(1),session.run("MATCH (:Student)-[:JOINED]->(a:Activity) RETURN a.id")
                    .list(r->r.get(0).asInt()));
        }
    }
}

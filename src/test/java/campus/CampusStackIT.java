package campus;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.*;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.*;
import static org.junit.jupiter.api.Assertions.*;

@Testcontainers
class CampusStackIT {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final HttpClient HTTP = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(4)).build();
    private static final String BASE = System.getenv().getOrDefault("CAMPUS_URL","http://127.0.0.1:18880");
    private static final Map<String,String> sessions = new HashMap<>();

    @Container
    static final GenericContainer<?> observer = new GenericContainer<>("mysql:8.4")
        .withNetworkMode(System.getenv().getOrDefault("CAMPUS_TEST_NETWORK","zhixing_campus_default"))
        .withEnv("MYSQL_PWD",Objects.requireNonNull(System.getenv("CAMPUS_DB_PASSWORD")))
        .withCommand("sleep","infinity");

    private static HttpResponse<String> request(String method,String path,String user,String body) throws Exception {
        var b=HttpRequest.newBuilder(URI.create(BASE+path)).timeout(Duration.ofSeconds(25));
        if(user!=null)b.header("Authorization","Bearer "+sessions.get(user));
        if(body!=null)b.header("Content-Type","application/x-www-form-urlencoded");
        return HTTP.send(b.method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());
    }

    private static JsonNode success(HttpResponse<String> response) throws Exception {
        assertTrue(response.statusCode()/100==2,"unexpected status "+response.statusCode());
        return JSON.readTree(response.body());
    }

    @BeforeAll static void login() throws Exception {
        var passwords=JSON.readTree(Files.readString(Path.of(System.getenv("CAMPUS_TEST_CREDENTIALS"))));
        for(String user:List.of("club","admin","s001","s002")){
            String pw=URLEncoder.encode(passwords.required(user).asText(),StandardCharsets.UTF_8);
            sessions.put(user,success(request("POST","/api/auth/login",null,"user="+user+"&password="+pw)).required("token").asText());
        }
    }

    String sql(String host,String statement) throws Exception {
        var result=observer.execInContainer("mysql","-h",host,"-uapp","-N","-B","campus","-e",statement);
        assertEquals(0,result.getExitCode(),"independent database observation failed");
        return result.getStdout().strip();
    }

    long published() throws Exception {
        String key="IT-"+UUID.randomUUID();
        long id=success(request("POST","/api/create?id=1","club","title="+key+"&place="+key+"&capacity=1")).required("id").asLong();
        success(request("POST","/api/submit?id="+id,"club",""));
        success(request("POST","/api/approve?id="+id,"admin",""));
        return id;
    }

    @Test void capacityOneSurvivesConcurrentRepeatedBooking() throws Exception {
        long id=published();
        var pool=Executors.newFixedThreadPool(8);
        var start=new CountDownLatch(1);
        try {
            List<Future<Integer>> futures=new ArrayList<>();
            for(int i=0;i<8;i++){
                String student=i%2==0?"s001":"s002";
                futures.add(pool.submit(()->{start.await();return request("POST","/api/join?id="+id,student,"").statusCode();}));
            }
            start.countDown();
            for(var result:futures)assertEquals(200,result.get(30,TimeUnit.SECONDS));
        } finally {pool.shutdownNow();}
        assertEquals("2\t1\t1",sql("primary","SELECT COUNT(*), SUM(state='booked'), SUM(state='waiting') FROM tickets WHERE event_id="+id));
    }

    @Test void committedWritesAppearOnSeparateReadOnlyReplica() throws Exception {
        long id=published();
        assertEquals("0",sql("primary","SELECT @@read_only"));
        assertEquals("1",sql("replica","SELECT @@read_only"));
        assertNotEquals(sql("primary","SELECT @@server_uuid"),sql("replica","SELECT @@server_uuid"));
        long deadline=System.nanoTime()+Duration.ofSeconds(30).toNanos();
        while(System.nanoTime()<deadline){
            var response=request("GET","/api/history",null,null);
            assertEquals("replica",response.headers().firstValue("X-Read-Source").orElse(""));
            for(var row:success(response))if(row.get("id").asLong()==id){
                assertEquals("live",sql("replica","SELECT phase FROM events WHERE id="+id));
                return;
            }
            Thread.sleep(200);
        }
        fail("replication deadline");
    }

    @Test void documentAndFaceAreBoundToSessionOwner() throws Exception {
        String doc="/ai/users/s001/scopes/course/documents/"+UUID.randomUUID();
        assertEquals(202,request("PUT",doc+"?format=txt","s001","private course material").statusCode());
        success(request("GET",doc,"s001",null));
        assertEquals(403,request("GET",doc,"s002",null).statusCode());
        assertEquals(403,request("DELETE",doc,"s002",null).statusCode());
        assertEquals(404,request("GET",doc.replace("/course/","/other/"),"s001",null).statusCode());
        success(request("GET","/ai/users/s001/face","s001",null));
        assertEquals(403,request("GET","/ai/users/s001/face","s002",null).statusCode());
        assertEquals(403,request("POST","/ai/users/s001/face/verify","s002","no image").statusCode());
        assertEquals(401,request("GET","/ai/users/s001/face",null,null).statusCode());
        assertEquals(202,request("DELETE",doc,"s001",null).statusCode());
    }
}

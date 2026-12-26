package app.campusmind.mobile;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import static java.nio.charset.StandardCharsets.UTF_8;
import java.util.*;
import org.json.*;

/** Real Api and HelpApi, with a loopback server that accepts only the expected command. */
public final class Lesson255Test {
    private final HttpServer server;
    private final HelpApi api;
    private volatile String user = "fixture", role = "student", effective = "fixture";
    private volatile Map<String,String> expected;
    private volatile JSONObject reply;
    private volatile int reads, posts, status = 200, providerStatus = 200;
    private volatile Runnable beforeReply = () -> {};
    private volatile String chatPath = "", provider = "synthetic", modelName = "offline";

    private Lesson255Test() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", this::respond);
        server.start();
        api = new HelpApi(new Api("http://127.0.0.1:" + server.getAddress().getPort()), user);
    }

    private static void require(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private void respond(HttpExchange x) throws IOException {
        try (x) {
            var path = x.getRequestURI().toString();
            var method = x.getRequestMethod();
            JSONObject result;
            if ("/api/auth/me".equals(path) && "GET".equals(method)) {
                reads++;
                result = new JSONObject().put("user",user).put("effective",effective).put("role",role);
            } else if (!chatPath.isEmpty() && (chatPath+"?cloud=status").equals(path) && "GET".equals(method)) {
                result = new JSONObject().put("configured",true).put("provider",provider).put("model",modelName);
            } else if ("/api/demand".equals(path) && "POST".equals(method)) {
                posts++;
                require(new String(x.getRequestBody().readAllBytes(), UTF_8).equals("action=read&rid=" + demandId));
                result = new JSONObject().put("rid", demandId).put("topic", "travel")
                        .put("shared", false).put("solved", false).put("events", new JSONArray());
            } else if (("/api/study-help".equals(path) || (!chatPath.isEmpty() && chatPath.equals(path))) && "POST".equals(method)) {
                posts++;
                var fields = new HashMap<String,String>();
                for (var field : new String(x.getRequestBody().readAllBytes(),UTF_8).split("&")) {
                    var pair = field.split("=",2);
                    require(fields.put(pair[0],URLDecoder.decode(pair[1],UTF_8)) == null);
                }
                require(fields.equals(expected));
                expected = null;
                beforeReply.run();
                result = reply;
            } else throw new AssertionError(path);
            String body = result.toString();
            if (!chatPath.isEmpty() && path.equals(chatPath))
                body = "{\"type\":\"status\"}\n" + new JSONObject().put("type","done").put("data",result) + "\n";
            byte[] bytes = body.getBytes(UTF_8);
            x.getResponseHeaders().set("Connection","close");
            x.sendResponseHeaders("POST".equals(method)?status:path.equals(chatPath+"?cloud=status")?providerStatus:200,bytes.length);
            x.getResponseBody().write(bytes);
        }
    }

    private void expect(JSONObject data, Map<String,String> body) {
        require(expected == null);
        reply = data;
        expected = body;
    }

    private JSONObject contrast(String text, JSONObject response, boolean once) throws Exception {
        expect(response, Map.of("action","contrast","text",text,"consent",once?"1":"0"));
        return api.contrast(()->true,text,once);
    }

    private JSONArray compare(JSONArray rows) throws Exception {
        var output = new JSONArray();
        for (int i=0; i<rows.length(); i++) {
            var row = rows.getJSONObject(i);
            var pair = contrast(row.getString("text"),row.getJSONObject("response"),false);
            var lesson = new HelpApi.Lesson();
            require(lesson.suggest(lesson.revision(),pair,false));
            var result = new JSONObject().put("mode",pair.getString("mode")).put("question",pair.getString("question"));
            if ("manual".equals(result.get("mode"))) {
                HelpApiTest.expect(IllegalStateException.class,()->lesson.select("yes"));
            } else {
                result.put("candidates",pair.getJSONArray("candidates"))
                      .put("uncertainty",pair.getString("uncertainty")).put("clarify",pair.optBoolean("clarify"));
                for (var direction : List.of("yes","no")) {
                    lesson.select(direction);
                    result.put(direction,lesson.key).put(direction+"Topic",lesson.selectedTopic);
                    lesson.select("unsure");
                    require(lesson.unsure && lesson.selectedTopic.isEmpty() && lesson.key.isEmpty());
                }
            }
            output.put(result);
        }
        require(rows.length()==120 && reads==120 && posts==120);
        return output;
    }

    private void paths(JSONObject bank) throws Exception {
        int count = 0;
        for (boolean cloud : List.of(false,true))
        for (var route : List.of("manual","accept","reject"))
        for (var key : List.of("boundary","containment","travel","and","or")) {
            var lesson = new HelpApi.Lesson();
            var item = bank.getJSONObject(key);
            var broad = HelpApi.topic(key);
            boolean manual = route.equals("manual");
            boolean reject = route.equals("reject");
            { // A local abstention must still expose manual selection.
                var from = manual ? "unclear" : reject ? (broad.equals("literature")?"containment":"or") : key;
                var fixture = bank.getJSONObject(from);
                require(!lesson.begin(true) && lesson.begin(false));
                String input = fixture.getString("text");
                var local = contrast(input,fixture.getJSONObject("local"),false);
                require(lesson.suggest(lesson.revision(),local,false) && lesson.maySupplement);
                if (cloud) {
                    require(lesson.begin(true) && !lesson.begin(true));
                    var pair = contrast(input,fixture.getJSONObject("outage"),true);
                    require(lesson.suggest(lesson.revision(),pair,true) && !lesson.maySupplement);
                }
                require(lesson.key.isEmpty());
                if (!manual) lesson.select(from);
                if (reject) {
                    require(!lesson.selectedTopic.equals(broad));
                    lesson.clear();
                    require(lesson.key.isEmpty() && lesson.contrast==null);
                }
            }
            if (manual || reject) {
                lesson.choose("other");
                require(lesson.key.isEmpty());
                lesson.clear();
                lesson.choose(broad);
                if (broad.equals("literature")) {
                    require(lesson.key.isEmpty());
                    lesson.choose(key);
                }
            }
            require(key.equals(lesson.key) && broad.equals(lesson.selectedTopic));
            expect(item.getJSONObject("issue"),Map.of("action","variant","key",key));
            var question = api.variant(()->true,key,null,null);
            require(lesson.accept(lesson.revision(),null,question) && lesson.attempt==null);
            var correct = item.getJSONObject("answers").getJSONObject("0").getInt("answer");
            int choice = reject ? (correct+1)%3 : correct;
            expect(item.getJSONObject("answers").getJSONObject(""+choice),
                   Map.of("action","variant","key",key,"choice",""+choice));
            var response = api.variant(()->true,key,choice,question);
            long before = lesson.revision();
            require(lesson.accept(before,choice,response) && lesson.attempt==choice);
            require(!lesson.accept(before,choice,response) && response.getInt("answer")==correct);
            lesson.clear();
            require(!lesson.accept(before,choice,response) && lesson.attempt==null && lesson.exercise==null);
            count++;
        }
        require(count==30 && posts==225 && reads==225 && expected==null);
    }

    private void guards(JSONObject bank) throws Exception {
        var item = bank.getJSONObject("containment");
        var pair = item.getJSONObject("local");
        var issue = item.getJSONObject("issue");
        String text = item.getString("text");
        var lesson = new HelpApi.Lesson();
        long before = lesson.revision();
        lesson.clear();
        require(!lesson.suggest(before,pair,false));
        require(lesson.suggest(lesson.revision(),pair,false) && lesson.maySupplement);
        lesson.clear();
        require(!lesson.begin(true));
        lesson.choose("boundary");
        require(!lesson.fallback(before,400) && lesson.key.equals("boundary"));
        lesson.choose("travel");
        before = lesson.revision();
        lesson.choose("and");
        require(!lesson.accept(before,null,issue));
        var cloud = new JSONObject(pair.toString()).put("mode","cloud").put("clarify",true);
        HelpApiTest.expect(IOException.class,()->HelpApi.checkContrast(cloud,text,false));
        require(contrast(text,cloud,true).getBoolean("clarify"));
        require("rule".equals(contrast(text,pair,false).getString("mode")));
        var invalid = new JSONObject(pair.toString());
        invalid.getJSONArray("candidates").getJSONObject(0).put("topic","other");
        HelpApiTest.expect(IOException.class,()->HelpApi.checkContrast(invalid,text,false));
        HelpApiTest.expect(IOException.class,()->HelpApi.checkContrast(pair,"不含原文",false));
        var grade = item.getJSONObject("answers").getJSONObject("0");
        HelpApiTest.expect(IOException.class,()->HelpApi.checkVariant(grade,null));
        for (var key : List.of("prompt","why"))
            HelpApiTest.expect(IOException.class,()->HelpApi.checkVariant(new JSONObject(grade.toString()).put(key,"　"),issue));
        for (int out : List.of(-1,3))
            HelpApiTest.expect(IOException.class,()->HelpApi.checkVariant(new JSONObject(grade.toString()).put("answer",out),issue));
        for (var option : List.of("　",issue.getJSONArray("options").getString(1))) {
            var bad = new JSONObject(issue.toString());
            bad.getJSONArray("options").put(0,option);
            HelpApiTest.expect(IOException.class,()->HelpApi.checkVariant(bad,null));
        }
        HelpApiTest.expect(IOException.class,()->HelpApi.checkContrast(new JSONObject(pair.toString()).put("question","　"),text,false));
        HelpApiTest.expect(IOException.class,()->HelpApi.checkVariant(grade,bank.getJSONObject("travel").getJSONObject("issue")));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.variant(()->true,"other",null,null));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.variant(()->true,"and",-1,issue));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.variant(()->true,"and",3,issue));
        HelpApiTest.expect(InterruptedIOException.class,()->api.contrast(()->false,text,false));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.contrast(()->true," ",true));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.contrast(()->true,"　",true));
        HelpApiTest.expect(IllegalArgumentException.class,()->api.contrast(()->true,"字".repeat(501),false));
        contrast(text+"字".repeat(500-text.length()),pair,false);
        for (var code : List.of(400,404,405,501)) {
            status = code;
            int beforeReject = posts;
            lesson.choose("containment");
            long analyzing = lesson.revision();
            try {
                contrast(text,pair,false);
                throw new AssertionError("legacy contrast unexpectedly accepted");
            } catch (Api.Rejected e) {
                require(e.status==code && lesson.fallback(analyzing,e.status) && lesson.selectedTopic.isEmpty());
            }
            lesson.choose("containment");
            require(lesson.accept(lesson.revision(),null,issue));
            long pending = lesson.revision();
            expect(grade,Map.of("action","variant","key","containment","choice","0"));
            try {
                api.variant(()->true,"containment",0,issue);
                throw new AssertionError("legacy variant unexpectedly accepted");
            } catch (Api.Rejected e) {
                require(e.status==code && lesson.fallback(pending,e.status) && lesson.selectedTopic.isEmpty());
                require(lesson.exercise==null && lesson.attempt==null && !lesson.accept(pending,0,grade));
            }
            lesson.choose("and");
            require(!lesson.fallback(lesson.revision(),429) && lesson.key.equals("and"));
            require(posts==beforeReject+2 && expected==null);
        }
        for (var code : List.of(400,401,403,404,405,429,501)) {
            status=code;
            int n=posts;
            long pending=lesson.revision();
            beforeReply=()->lesson.choose("travel");
            try {
                contrast(text,pair,false);
                throw new AssertionError("expected HTTP rejection");
            } catch (SecurityException rejected) {
                require((code==401||code==403) && !(rejected instanceof Api.RequestUnavailable));
            } catch (Api.Rejected rejected) {
                require(code==rejected.status && code!=401 && code!=403 && !lesson.fallback(pending,code));
            } finally {
                beforeReply=()->{};
            }
            require(lesson.key.equals("travel") && posts==n+1 && expected==null);
        }
        status = 200;
        int sent = posts;
        for (String name : List.of("gate","club","admin","system","operations","reviewer","auditor")) {
            role = name;
            HelpApiTest.expect(SecurityException.class,()->api.contrast(()->true,text,false));
        }
        role = "student";
        effective = "another";
        HelpApiTest.expect(SecurityException.class,()->api.variant(()->true,"travel",null,null));
        user = effective;
        HelpApiTest.expect(SecurityException.class,()->api.contrast(()->true,text,true));
        require(posts==sent);
        user = effective = "fixture";
        String id = UUID.randomUUID().toString();
        expect(new JSONObject().put("id",id).put("topic","literature").put("channel","peer")
               .put("created",10).put("expires",30),
               Map.of("action","request","id",id,"channel","peer","topic","literature","consent","1"));
        api.request(()->true,id,"literature","peer");
        expect(new JSONObject().put("mode","manual").put("question","手选").put("topic","other").put("evidence",""),
               Map.of("action","diagnose","text",text,"consent","1"));
        api.diagnose(()->true,text);
        require(expected==null && posts==sent+2);
    }

    private static void stream() throws Exception {
        String done = "{\"type\":\"done\",\"data\":{\"seq\":1}}";
        String status = "{\"type\":\"status\"}\r\n";
        String first = status.repeat(4);
        require(Api.readChat(new java.io.StringReader(first+done)).getInt("seq")==1);
        HelpApiTest.expect(IOException.class,()->Api.readChat(new java.io.StringReader(first)));
        HelpApiTest.expect(IOException.class,()->Api.readChat(new java.io.StringReader("{\"type\":\"error\"}\n"+done)));
        require(Api.readChat(new java.io.StringReader(done+" \t\r\n")).getInt("seq")==1);
        require(Api.readChat(new java.io.StringReader(done+"\n"+done+"\n")).getInt("seq")==1);
        require(Api.readChat(new java.io.StringReader(done+"\n{\"type\":\"error\"}\n")).getInt("seq")==1);
        for (String tail : List.of("garbage",done," // end","\u0000bad"))
            HelpApiTest.expect(IOException.class,()->Api.readChat(new java.io.StringReader(done+tail+"\n")));
        String prefix="{\"type\":\"delta\",\"data\":\"", suffix="\"}\n";
        String big=prefix+"字".repeat(1_000_000-prefix.length()-suffix.length())+suffix;
        String head=big.repeat(4)+prefix+"字".repeat(1_000_000-prefix.length()-suffix.length()-done.length()-1);
        String valid=head+suffix+done+"\n";
        require(valid.length()==5_000_000 && Api.readChat(new java.io.StringReader(valid)).getInt("seq")==1);
        HelpApiTest.expect(IOException.class,()->Api.readChat(new java.io.StringReader(head+"字"+suffix+done+"\n")));
        HelpApiTest.expect(IOException.class,()->Api.readChat(new java.io.StringReader("x".repeat(5_000_001))));
    }

    private void chat() throws Exception {
        var invalid = new JSONObject().put("role","student").put("user",15).put("effective",15);
        require(!ChatTurn.supported(invalid));
        require(!ChatTurn.supported(invalid.put("user",JSONObject.NULL).put("effective",JSONObject.NULL)));
        var client = new Api("http://127.0.0.1:"+server.getAddress().getPort());
        var me = new JSONObject().put("user",user).put("effective",effective);
        for (String staff : List.of("student","gate","club","admin","system","auditor")) {
            role = staff;
            chatPath = staff.equals("student") ? "/api/student-chat" : "/api/agent/chat/stream";
            String id = UUID.randomUUID().toString();
            var turn = new ChatTurn(me.put("role",role),id,"3","　合成问题　");
            require("合成问题".equals(turn.question));
            HelpApiTest.expect(IllegalArgumentException.class,()->new ChatTurn(me,id,"3","　"));
            HelpApiTest.expect(IllegalArgumentException.class,()->new ChatTurn(me,id,"3","字".repeat(601)));
            int before = posts;
            for (int code : List.of(404,405,501)) {
                providerStatus=code;
                require(turn.provider(client).isEmpty() && posts==before);
            }
            providerStatus=200;
            provider="　";
            HelpApiTest.expect(IOException.class,()->turn.provider(client));
            provider="synthetic";
            modelName="　";
            HelpApiTest.expect(IOException.class,()->turn.provider(client));
            modelName="offline";
            HelpApiTest.expect(IllegalArgumentException.class,()->turn.send(client,"　",()->true));
            require(posts==before);
            var model = turn.provider(client);
            require(turn.current(me,id,"3") && !turn.current(me,id,"4") && !turn.current(me,"different","3"));
            require(model.equals("synthetic/offline"));
            var other = new JSONObject(me.toString()).put("user","elsewhere").put("effective","elsewhere");
            var changedRole = new JSONObject(me.toString()).put("role",staff.equals("student")?"club":"student");
            require(ChatTurn.supported(other) && ChatTurn.supported(changedRole));
            require(!turn.current(other,id,"3") && !turn.current(changedRole,id,"3"));
            var answer = new JSONObject().put("seq",4).put("reply","合成回复").put("question","合成问题")
                    .put("request_id",turn.id);
            expect(answer,Map.of("cloudConsent",model,"thread",id,"revision","3","q","合成问题","requestId",turn.id));
            require(turn.matches(turn.send(client,model,()->true)) && expected==null);
            for (var field : List.of("seq","reply","request_id","question"))
                require(!turn.matches(new JSONObject(answer.toString()).put(field,JSONObject.NULL)));
            for (var seq : List.of(0,3,5,4.5,"4"))
                require(!turn.matches(new JSONObject(answer.toString()).put("seq",seq)));
            require(!turn.matches(new JSONObject(answer.toString()).put("reply",42)));
            require(!turn.matches(new JSONObject(answer.toString()).put("reply","　")));
            require(!turn.matches(new JSONObject(answer.toString()).put("question","其他问题")));
            require(!turn.matches(new JSONObject(answer.toString()).put("request_id",UUID.randomUUID().toString())));
            int sent = posts;
            HelpApiTest.expect(InterruptedIOException.class,()->turn.send(client,model,()->false));
            user=effective="different";
            HelpApiTest.expect(SecurityException.class,()->turn.send(client,model,()->true));
            user=effective="fixture";
            role="changed";
            HelpApiTest.expect(SecurityException.class,()->turn.send(client,model,()->true));
            require(posts==sent);
        }
        require(!ChatTurn.supported(me.put("role","unknown")));
        require(!ChatTurn.supported(me.put("role","student").put("effective","another")));
    }

    private final String demandId = UUID.randomUUID().toString();

    private void demandContract() throws Exception {
        int before = posts;
        require(api.demand(() -> true, "read", demandId).getString("rid").equals(demandId));
        status = 403;
        HelpApiTest.expect(Api.RequestUnavailable.class, () -> api.demand(() -> true, "read", demandId));
        status = 401;
        try {
            api.demand(() -> true, "read", demandId);
            throw new AssertionError("expected sign-in failure");
        } catch (SecurityException expired) {
            require(!(expired instanceof Api.RequestUnavailable));
        } finally {
            status = 200;
        }
        require(posts == before + 3);
    }

    public static void main(String[] args) throws Exception {
        var data = new JSONObject(new String(System.in.readAllBytes(),UTF_8));
        var check = new Lesson255Test();
        try {
            var output = check.compare(data.getJSONArray("corpus"));
            check.paths(data.getJSONObject("practice"));
            check.guards(data.getJSONObject("practice"));
            check.demandContract();
            check.chat();
            stream();
            System.out.write(output.toString().getBytes(UTF_8));
        } finally {
            check.server.stop(0);
        }
    }
}

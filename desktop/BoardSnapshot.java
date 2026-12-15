import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.time.Duration;

/** Export and reopen a public board snapshot for offline course review. */
public class BoardSnapshot {
    public static void main(String[] args) throws Exception {
        if(args.length!=2)throw new IllegalArgumentException("Usage: BoardSnapshot <base-url> <output.json>");
        var mapper=new ObjectMapper();
        var client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
        var req=HttpRequest.newBuilder(URI.create(args[0]+"/api/state")).timeout(Duration.ofSeconds(8)).build();
        var res=client.send(req,HttpResponse.BodyHandlers.ofString());
        if(res.statusCode()!=200)throw new IllegalStateException("HTTP "+res.statusCode());
        var state=mapper.readTree(res.body());
        if(!state.path("events").isArray())throw new IllegalStateException("Missing events");
        ObjectNode report=mapper.createObjectNode();report.set("updated",state.required("updated"));
        var events=report.putArray("events");
        for(var e:state.path("events")){
            var row=events.addObject();
            for(String key:new String[]{"id","title","place","booked","waiting","arrived"})row.set(key,e.required(key));
        }
        var dest=Path.of(args[1]).toAbsolutePath();
        var tmp=Files.createTempFile(dest.getParent(),"board-",".json");
        try{
            mapper.writerWithDefaultPrettyPrinter().writeValue(tmp.toFile(),report);
            if(!mapper.readTree(tmp.toFile()).equals(report))throw new IllegalStateException("Snapshot mismatch");
            Files.move(tmp,dest,StandardCopyOption.REPLACE_EXISTING);
        }finally{Files.deleteIfExists(tmp);}
        System.out.println("Jackson file round trip OK, events="+events.size());
    }
}

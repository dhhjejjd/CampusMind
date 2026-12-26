package campus.venue;

import campus.*;
import static campus.Api.*;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import jakarta.servlet.http.*;
import org.springframework.web.bind.annotation.*;
import com.fasterxml.jackson.databind.*;
import com.fasterxml.jackson.core.JsonParser;
import java.util.*;
import static campus.Workflow.require;

@RestController
public class RoundController {
    private final RoundService service;
    public RoundController(RoundService service) { this.service=service; }

    private void headers(HttpServletResponse res) {
        res.setHeader("Cache-Control","private, no-store");
        res.setHeader("X-Read-Source","primary");
    }

    @GetMapping("/api/rounds")
    public Map<String,Object> view(HttpServletRequest req,HttpServletResponse res) throws Exception {
        headers(res);
        String id=req.getParameter("id");
        require(id!=null && id.matches("[1-9][0-9]{0,9}") && req.getParameterValues("id").length==1,"请选择活动");
        return service.view(req,Integer.parseInt(id));
    }

    @PostMapping(value="/api/rounds",consumes="application/json")
    public Map<String,Object> submit(HttpServletRequest req,HttpServletResponse res,
            @org.springframework.security.core.annotation.AuthenticationPrincipal Identity.User actor) throws Exception {
        Api.allow(actor!=null && actor.scope().isEmpty() && ("club".equals(actor.role()) || "student".equals(actor.role())));
        headers(res);
        return service.submit(req,RoundCommand.parse(req.getInputStream().readNBytes(8193)));
    }
}

/** Strictly per-action. The server, never the requester, selects the recipients and ticket IDs. */
record RoundCommand(int eventId,String action,String planId,long version,Invite invite) {
    record Invite(String requestId,long revision,String snapshot,int desks,int extra,
                  List<String> devices,long split,long replyUntil) {}
    static final String DEVICE="PC-[A-Z0-9_-]{1,48}";
    private static final ObjectMapper JSON=new ObjectMapper().enable(JsonParser.Feature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);

    static RoundCommand parse(byte[] data) {
        require(data.length<=8192,"请求过长");
        JsonNode n;
        try { n=JSON.readTree(data); }
        catch(java.io.IOException e) { throw new IllegalArgumentException("请求格式有误"); }
        require(n!=null && n.isObject(),"请求格式有误");
        int id=(int)positive(n,"eventId",Integer.MAX_VALUE);
        String action=n.path("action").textValue();
        require(action!=null,"请选择操作");
        if ("invite".equals(action)) {
            require(n.size()==10 && n.path("devices").isArray(),"请完整填写安排");
            int desks=(int)positive(n,"desks",48), extra=(int)positive(n,"extra",48);
            var keys=new TreeSet<String>();
            for(var item:n.get("devices")) {
                require(item.isTextual() && item.textValue().matches(DEVICE) && keys.add(item.textValue()),"工位编号有误");
            }
            require(keys.size()==Math.max(desks,extra),"请按所需数量选择工位");
            String snapshot=n.path("snapshot").textValue();
            require(snapshot!=null && snapshot.matches("[0-9a-f]{64}"),"请先预演");
            return new RoundCommand(id,action,null,0,new Invite(uuid(n,"requestId"),positive(n,"revision",Long.MAX_VALUE),
                    snapshot,desks,extra,List.copyOf(keys),positive(n,"split",Long.MAX_VALUE),positive(n,"replyUntil",Long.MAX_VALUE)));
        }
        boolean hostAction="withdraw".equals(action) || "confirm".equals(action);
        require((hostAction || "agree".equals(action) || "decline".equals(action))
                && n.size()==(hostAction?4:3),"操作有误");
        return new RoundCommand(id,action,uuid(n,"planId"),hostAction?positive(n,"version",Long.MAX_VALUE):0,null);
    }

    private static long positive(JsonNode n,String field,long max) {
        var value=n.path(field);
        require(value.isIntegralNumber() && value.canConvertToLong() && value.longValue()>0 && value.longValue()<=max,"数值有误");
        return value.longValue();
    }
    private static String uuid(JsonNode n,String field) {
        String s=n.path(field).textValue();
        require(s!=null && UUID.fromString(s).toString().equals(s),"请求编号有误");
        return s;
    }
}

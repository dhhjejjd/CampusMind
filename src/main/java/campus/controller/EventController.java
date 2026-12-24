package campus.controller;



import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import jakarta.servlet.http.*;
import java.io.*;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import org.apache.commons.lang3.StringUtils;
import static campus.config.Api.*;


@RestController
public class EventController {
    private final BoardReads boardReads=new BoardReads(BoardReads.Kind.Board,System::nanoTime);
    private final BoardReads stateReads=new BoardReads(BoardReads.Kind.State,System::nanoTime);
    private final EventQueries queries;
    private final EventCommands commands;
    private final CampusRelay relay;
    EventController(EventQueries queries,EventCommands commands,CampusRelay relay){
        this.queries=queries;
        this.commands=commands;
        this.relay=relay;
    }
    @ModelAttribute
    void bind(@org.springframework.security.core.annotation.AuthenticationPrincipal Identity.User user,
              HttpServletRequest req,HttpServletResponse res)throws IOException{
        Identity.active.set(user==null?Identity.PUBLIC:user);
        req.setAttribute("eventApi",true);
        req.setCharacterEncoding("UTF-8");
        res.setHeader("X-Content-Type-Options","nosniff");
    }
    private int id(HttpServletRequest req){
        try{return Integer.parseInt(StringUtils.defaultIfBlank(req.getParameter("id"),"1"));}
        catch(NumberFormatException ex){throw new IllegalArgumentException("无效场次");}
    }
    @RequestMapping(value="/api/auth/{action}",method={RequestMethod.GET,RequestMethod.POST})
    void auth(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
        if(action.equals("me")){
            var actor=Identity.active.get()!=null?Identity.active.get():Identity.PUBLIC;
            if(actor.uid().isEmpty())throw new SecurityException();
            output(res,Map.of("user",actor.uid(),"effective",actor.effective(),"role",actor.role()));return;
        }
        try(var c=db("primary")){
            if(Set.of("card","profile","close").contains(action))PersonalCard.localUpgrade(c);
            c.setAutoCommit(false);
            var result=Identity.handle(c,req,action,Identity.active.get());
            c.commit();
            output(res,result);
        }
    }
    @PostMapping(value="/api/ai-budget",consumes="application/json")
    void aiBudget(HttpServletRequest req,HttpServletResponse res)throws Exception{
        String bucket=Objects.toString(Api.json.readTree(req.getInputStream()).path("bucket").asText(""),"");
        if(!bucket.matches("[a-f0-9]{64}"))throw new IllegalArgumentException("invalid bucket");
        long count;
        try(var c=db("primary")){
            try(var q=Api.query(c,"UPDATE ai_budget SET count=count+1 WHERE bucket=? AND minute=UNIX_TIMESTAMP() DIV 60",bucket)){
                if(q.executeUpdate()==0)Api.change(c,"INSERT INTO ai_budget(bucket,minute,count) VALUES(?,UNIX_TIMESTAMP() DIV 60,1)",bucket);
            }
            count=rows(c,"SELECT count FROM ai_budget WHERE bucket=? AND minute=UNIX_TIMESTAMP() DIV 60",bucket).get(0).get("count") instanceof Number n?n.longValue():0;
        }
        output(res,Map.of("count",count));
    }
    @PostMapping("/api/attendance/{action}")
    void attendance(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
        Attendance.serve(req,res,action,id(req));
    }
    @GetMapping("/api/accounts")
    void accounts(HttpServletResponse res)throws Exception{output(res,List.of());}

    @GetMapping("/api/rehearsal")
    void rehearsal(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.rehearsal(Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueImpact")
    void venueImpact(HttpServletRequest req,HttpServletResponse res)throws Exception{
        res.setHeader("Cache-Control","private, no-store");
        Workflow.require(req.getParameter("id")!=null&&!req.getParameter("id").isBlank(),"请选择活动");
        queries.venueImpact(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueCompare")
    void venueCompare(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueCompare(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueRoster")
    void venueRoster(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueRoster(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueDirectory")
    void venueDirectory(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueDirectory(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/board")
    void board(HttpServletRequest req,HttpServletResponse res)throws Exception{
        int event=id(req);
        var principal=Identity.active.get();
        boardReads.read(res, () -> queries.board(event,principal,req,res));
    }

    @GetMapping("/api/state")
    void state(HttpServletRequest req,HttpServletResponse res)throws Exception{
        if(Identity.active.get().effective().isEmpty()){board(req,res);return;}
        int event=id(req);
        var principal=Identity.active.get();
        stateReads.read(res, () -> queries.state(event,principal,req,res));
    }

    @GetMapping("/api/detail")
    void detail(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.detail(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/export")
    void export(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.export(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/recommend")
    void recommend(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.recommend(id(req),Identity.active.get(),req,res);
    }

    @PostMapping("/api/{action:venueSave|venuePreview|cleanup|chatJoin|chatDismiss|venueSubmit|venueRequest|venueApprove|venueRemind|create|submit|approve|reject|withdraw|end|edit|move|checkin|seen|read|ack}")
    void write(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
        // H2 bootstrap may commit DDL. Complete it before entering the draft transaction.
        if (LOCAL && action.equals("create") && NoticePlan.parse(req, Identity.active.get()) != null) {
            try (var c = db("primary")) { PrepCanvas.schema(c, req); }
        }
        var result=commands.execute("/"+action,id(req),Identity.active.get(),req);
        // The Spring transaction has committed before any success response or notification.
        if(req.getAttribute("pendingAudit")!=null)req.setAttribute("audited",true);
        if(req.getAttribute("changedEvent") instanceof Integer event){
            if(Set.of("edit","move","approve","venueApprove").contains(action))relay.refreshDetail(event);
        }
        output(res,result);
    }
    @PostMapping("/api/syncGraph")
    void syncGraph(HttpServletResponse res)throws Exception{
        allow(Identity.active.get().role().equals("admin"));
        relay.syncGraph();
        output(res,Map.of("ok",true));
    }
    @ExceptionHandler(Exception.class)
    void error(Exception ex,HttpServletRequest req,HttpServletResponse res)throws IOException{
        if(res.isCommitted())throw new IOException(ex);
        res.resetBuffer();
        if(ex instanceof PersonalCard.Stale){
            res.setStatus(409);
            output(res,Map.of("error","资料已在其他页面修改，请重新读取后再保存"));
        }else if(ex instanceof RehearsalSnapshot.Changed){
            res.setStatus(409);
            output(res,Map.of("error",ex.getMessage()));
        }else if(ex instanceof VenueImpact.Changed){
            res.setStatus(409);
            output(res,Map.of("error","活动或场馆版本已更新，请重新模拟"));
        }else if(ex instanceof SecurityException){
            res.setStatus(req.getHeader("Authorization")==null?401:403);
            output(res,Map.of("error","当前身份无此权限"));
        }else if(ex instanceof IllegalArgumentException){
            res.setStatus(400);
            output(res,Map.of("error",String.valueOf(ex.getMessage())));
        }else{
            var trace=Objects.toString(req.getAttribute("trace"),"");
            log.error("request "+trace,ex);
            res.setStatus(503);
            output(res,Map.of("error","服务暂不可用","trace",trace));
        }
    }
    public static void finish(HttpServletRequest req,HttpServletResponse res,String trace){
        try{var u=Identity.active.get();String route=req.getRequestURI().substring(req.getContextPath().length()+4);if(req.getAttribute("audited")==null && ((req.getMethod().equals("POST") && (!route.startsWith("/auth/")||res.getStatus()>=400))||Set.of("/export","/venueRoster","/venueImpact").contains(route))){try(var c=db("primary")){String resource=Objects.toString(req.getParameter("id"),"");if(!resource.matches("[0-9]{1,12}"))resource="";if(req.getAttribute("claimedUser")!=null)resource=req.getAttribute("claimedUser").toString();Identity.audit(c,req,u==null?Identity.PUBLIC:u,route,resource,res.getStatus()<400?"ok":"denied","HTTP "+res.getStatus()+(req.getAttribute("exportPurpose")==null?"":" purpose="+req.getAttribute("exportPurpose")));}}}catch(Exception ex){log.warn("audit unavailable trace={}",trace);}Identity.active.remove();
    }
}

package campus.web;

import campus.Attendance;
import campus.EventQueries;
import campus.Identity;
import campus.User;
import campus.Workflow;
import campus.infra.CampusRelay;
import campus.event.BoardReads;
import campus.event.EventCommands;
import campus.event.Kind;
import campus.venue.PrepCanvas;
import campus.venue.RehearsalSnapshot;
import campus.venue.VenueImpact;
import campus.community.NoticePlan;
import campus.community.PersonalCard;
import campus.community.Stale;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.servlet.http.*;
import java.io.*;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import org.apache.commons.lang3.StringUtils;
import static campus.Api.*;


@RestController
public class EventController {
    private final BoardReads boardReads=new BoardReads(BoardReads.Kind.Board,System::nanoTime);
    private final BoardReads stateReads=new BoardReads(BoardReads.Kind.State,System::nanoTime);
    private final EventQueries queries;
    private final EventCommands commands;
    private final CampusRelay relay;
    public EventController(EventQueries queries,EventCommands commands,CampusRelay relay){
        this.queries=queries;
        this.commands=commands;
        this.relay=relay;
    }
    @ModelAttribute
    public void bind(@org.springframework.security.core.annotation.AuthenticationPrincipal Identity.User user,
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
    public void auth(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
        try(var c=db("primary")){
            if(Set.of("card","profile","close").contains(action))PersonalCard.localUpgrade(c);
            c.setAutoCommit(false);
            var result=Identity.handle(c,req,action,Identity.active.get());
            c.commit();
            output(res,result);
        }
    }
    @PostMapping("/api/attendance/{action}")
    public void attendance(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
        Attendance.serve(req,res,action,id(req));
    }
    @GetMapping("/api/accounts")
    public void accounts(HttpServletResponse res)throws Exception{output(res,List.of());}

    @GetMapping("/api/rehearsal")
    public void rehearsal(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.rehearsal(Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueImpact")
    public void venueImpact(HttpServletRequest req,HttpServletResponse res)throws Exception{
        res.setHeader("Cache-Control","private, no-store");
        Workflow.require(req.getParameter("id")!=null&&!req.getParameter("id").isBlank(),"请选择活动");
        queries.venueImpact(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueCompare")
    public void venueCompare(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueCompare(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueRoster")
    public void venueRoster(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueRoster(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/venueDirectory")
    public void venueDirectory(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.venueDirectory(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/board")
    public void board(HttpServletRequest req,HttpServletResponse res)throws Exception{
        int event=id(req);
        var principal=Identity.active.get();
        boardReads.read(res, () -> queries.board(event,principal,req,res));
    }

    @GetMapping("/api/state")
    public void state(HttpServletRequest req,HttpServletResponse res)throws Exception{
        if(Identity.active.get().effective().isEmpty()){board(req,res);return;}
        int event=id(req);
        var principal=Identity.active.get();
        stateReads.read(res, () -> queries.state(event,principal,req,res));
    }

    @GetMapping("/api/detail")
    public void detail(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.detail(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/export")
    public void export(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.export(id(req),Identity.active.get(),req,res);
    }

    @GetMapping("/api/recommend")
    public void recommend(HttpServletRequest req,HttpServletResponse res)throws Exception{
        queries.recommend(id(req),Identity.active.get(),req,res);
    }

    @PostMapping("/api/{action:venueSave|venuePreview|cleanup|chatJoin|chatDismiss|venueSubmit|venueRequest|venueApprove|venueRemind|create|submit|approve|reject|withdraw|end|edit|move|checkin|seen|read|ack}")
    public void write(@PathVariable("action") String action,HttpServletRequest req,HttpServletResponse res)throws Exception{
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
    public void syncGraph(HttpServletResponse res)throws Exception{
        allow(Identity.active.get().role().equals("admin"));
        relay.syncGraph();
        output(res,Map.of("ok",true));
    }
    @ExceptionHandler(Exception.class)
    public void error(Exception ex,HttpServletRequest req,HttpServletResponse res)throws IOException{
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

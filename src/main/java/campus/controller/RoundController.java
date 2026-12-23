package campus.controller;



import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import jakarta.servlet.http.*;
import org.springframework.web.bind.annotation.*;
import com.fasterxml.jackson.databind.*;
import com.fasterxml.jackson.core.JsonParser;
import java.util.*;
import static campus.service.Workflow.require;

@RestController
public class RoundController {
    private final RoundService service;
    RoundController(RoundService service) { this.service=service; }

    private void headers(HttpServletResponse res) {
        res.setHeader("Cache-Control","private, no-store");
        res.setHeader("X-Read-Source","primary");
    }

    @GetMapping("/api/rounds")
    Map<String,Object> view(HttpServletRequest req,HttpServletResponse res) throws Exception {
        headers(res);
        String id=req.getParameter("id");
        require(id!=null && id.matches("[1-9][0-9]{0,9}") && req.getParameterValues("id").length==1,"请选择活动");
        return service.view(req,Integer.parseInt(id));
    }

    @PostMapping(value="/api/rounds",consumes="application/json")
    Map<String,Object> submit(HttpServletRequest req,HttpServletResponse res,
            @org.springframework.security.core.annotation.AuthenticationPrincipal Identity.User actor) throws Exception {
        Api.allow(actor!=null && actor.scope().isEmpty() && ("club".equals(actor.role()) || "student".equals(actor.role())));
        headers(res);
        return service.submit(req,RoundCommand.parse(req.getInputStream().readNBytes(8193)));
    }
}

/** Strictly per-action. The server, never the requester, selects the recipients and ticket IDs. */

package campus.access;

import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.Jdbc.db;
import static campus.infra.RuntimeSettings.log;

public final class RequestAudit {
    private RequestAudit() {}
    public static void finish(HttpServletRequest req,HttpServletResponse res,String trace){
        try{var u=Identity.active.get();String route=req.getRequestURI().substring(req.getContextPath().length()+4);if(req.getAttribute("audited")==null && ((req.getMethod().equals("POST") && (!route.startsWith("/auth/")||res.getStatus()>=400))||Set.of("/export","/venueRoster","/venueImpact").contains(route))){try(var c=db(req,"primary")){String resource=Objects.toString(req.getParameter("id"),"");if(!resource.matches("[0-9]{1,12}"))resource="";if(req.getAttribute("claimedUser")!=null)resource=req.getAttribute("claimedUser").toString();Identity.audit(c,req,u==null?Identity.PUBLIC:u,route,resource,res.getStatus()<400?"ok":"denied","HTTP "+res.getStatus()+(req.getAttribute("exportPurpose")==null?"":" purpose="+req.getAttribute("exportPurpose")));}}}catch(Exception ex){log.warn("audit unavailable trace={}",trace);}Identity.active.remove();
    }
}

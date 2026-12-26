package campus.community;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;
import jakarta.servlet.http.*;
import java.util.*;
import java.io.IOException;

/** Keep only a tab nonce in JS storage. The session cookie is restricted to this POST endpoint. */
public final class StudentResume {
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        String nonce=req.getHeader("X-Campus-Tab");
        if(!"POST".equals(req.getMethod())||nonce==null||!nonce.matches("[0-9a-f-]{36}")){res.setStatus(403);return;}
        String name="campusChat"+nonce.replace("-","");
        try(var c=Api.db("primary")){
            String auth=req.getHeader("Authorization");
            if(auth!=null){
                if(!Identity.identify(c,req).role().equals("student")){res.setStatus(403);return;}
                var cookie=new Cookie(name,auth.substring(7));cookie.setHttpOnly(true);cookie.setSecure(req.isSecure());
                cookie.setPath(req.getContextPath()+"/student-resume.jsp");cookie.setAttribute("SameSite","Strict");res.addCookie(cookie);
                Api.output(res,Map.of("ok",true));return;
            }
            var cookies=req.getCookies();
            if(cookies!=null)for(var cookie:cookies)if(cookie.getName().equals(name)){
                String token=cookie.getValue();
                var wrapper=new HttpServletRequestWrapper(req){public String getHeader(String n){return "Authorization".equalsIgnoreCase(n)?"Bearer "+token:super.getHeader(n);}};
                var u=Identity.identify(c,wrapper);
                if(u.role().equals("student")){Api.output(res,Map.of("token",token,"user",u.uid(),"role",u.role()));return;}
            }
            res.setStatus(403);
        }catch(Exception e){res.setStatus(403);}
    }
}

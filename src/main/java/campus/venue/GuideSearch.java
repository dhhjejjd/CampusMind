package campus.venue;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.time.*;
import java.util.*;

public final class GuideSearch{
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        if(!req.getMethod().equals("POST")){res.setStatus(405);Api.output(res,Map.of("error","请使用检索表单"));return;}
        String query=Objects.toString(req.getParameter("q"),"").strip();
        if(query.isEmpty()||query.length()>120){res.setStatus(400);Api.output(res,Map.of("error","请输入 1 至 120 字的问题"));return;}
        try(var c=Api.db("primary");var input=req.getServletContext().getResourceAsStream("/WEB-INF/guides.json")){
            var user=Identity.identify(c,req);
            var today=LocalDate.now(ZoneId.of("Asia/Shanghai"));
            var hits=new ArrayList<Map<String,Object>>();
            for(JsonNode doc:Api.json.readTree(input)){
                String role=doc.path("access").asText();
                if(!role.equals("all")&&!role.equals(user.role()))continue;
                if(today.isBefore(LocalDate.parse(doc.get("from").asText()))||!today.isBefore(LocalDate.parse(doc.get("until").asText())))continue;
                int matches=0;
                for(var term:doc.get("terms"))if(query.contains(term.asText()))matches++;
                if(matches==0)continue;
                var row=new LinkedHashMap<String,Object>();
                for(String field:List.of("id","title","text","source","version","from","until","basis"))row.put(field,doc.get(field).asText());
                row.put("matches",matches);hits.add(row);
            }
            hits.sort(Comparator.comparingInt((Map<String,Object> item)->(int)item.get("matches")).reversed());
            Api.output(res,Map.of("results",hits.stream().limit(3).toList(),"asOf",today.toString()));
        }catch(SecurityException ex){res.setStatus(403);Api.output(res,Map.of("error","身份已失效，请重新登录"));}
        catch(Exception ex){res.setStatus(503);Api.output(res,Map.of("error","暂时无法读取已核实指南"));}
    }
}

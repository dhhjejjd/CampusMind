package campus;

import campus.access.Identity;
import campus.infra.HttpSupport;
import jakarta.servlet.http.*;
import java.io.*;
import java.util.*;
import static campus.infra.Jdbc.db;

public final class BuildInfo {
 public static void read(HttpServletRequest r,HttpServletResponse out)throws IOException{
  out.setHeader("Cache-Control","private,no-store");
  out.setContentType("application/json;charset=UTF-8");
  try(var c=db(r,"primary")){
   var u=Identity.identify(c,r);
   if(!Set.of("system","admin").contains(u.role()))throw new SecurityException();
   Properties p=new Properties();
   try(var f=r.getServletContext().getResourceAsStream("/WEB-INF/release.properties")){
    if(f!=null)p.load(f);
   }
   HttpSupport.output(out,Map.of("cloud",CloudGateway.info(),"node",System.getProperty("campus.node","local"),"build",p.getProperty("build","132"),"ui",p.getProperty("ui",""),"sha256",p.getProperty("sha256","")));
  }catch(SecurityException e){out.setStatus(403);HttpSupport.output(out,Map.of("error","access denied"));}
  catch(Exception e){out.setStatus(503);HttpSupport.output(out,Map.of("error","unavailable"));}
 }
}

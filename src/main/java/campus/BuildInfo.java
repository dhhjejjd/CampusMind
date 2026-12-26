package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;

import jakarta.servlet.http.*;
import java.util.*;
import java.io.*;
public final class BuildInfo {
 public static void read(HttpServletRequest r,HttpServletResponse out)throws IOException{
  try(var c=Api.db("primary")){
   var u=Identity.identify(c,r);
   if(!Set.of("system","admin").contains(u.role()))throw new SecurityException();
   Properties p=new Properties();
   try(var f=r.getServletContext().getResourceAsStream("/WEB-INF/release.properties")){
    if(f!=null)p.load(f);
   }
   Api.output(out,Map.of("cloud",CloudGateway.info(),"node",System.getProperty("campus.node","local"),"build",p.getProperty("build","132"),"ui",p.getProperty("ui",""),"sha256",p.getProperty("sha256","")));
  }catch(SecurityException e){out.setStatus(403);Api.output(out,Map.of("error","access denied"));}
  catch(Exception e){out.setStatus(503);Api.output(out,Map.of("error","unavailable"));}
 }
}
package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import jakarta.servlet.http.*;
import java.io.*;
import java.rmi.registry.*;
import java.sql.*;
import java.util.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.common.base.Preconditions;
import org.apache.commons.lang3.StringUtils;
import org.apache.logging.log4j.*;

@org.springframework.stereotype.Service
public class Api {
  private static volatile DynamicRoutingDataSource pools;
  public Api(javax.sql.DataSource dataSource){pools=(DynamicRoutingDataSource)dataSource;}
  public static final Logger log=LogManager.getLogger(Api.class);
  public static final ObjectMapper json=new ObjectMapper();
  public static final boolean LOCAL=Boolean.getBoolean("campus.local");
  public static String setting(String key){
    String value=System.getenv(key);
    if(value!=null&&!value.isBlank())return value;
    try(var in=java.nio.file.Files.newInputStream(java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","campus.properties"))){
      var props=new Properties();props.load(in);return Objects.requireNonNull(props.getProperty(key),"Missing runtime setting "+key);
    }catch(IOException e){throw new IllegalStateException("Missing runtime setting "+key);}
  }
  public static java.sql.Connection db(String host) throws SQLException {
    return pools.getDataSource(host.equals("replica") ? "slave" : "primary").getConnection();
  }
  public static PreparedStatement query(java.sql.Connection c,String sql,Object... params)throws SQLException {
    PreparedStatement p=c.prepareStatement(sql);
    for(int i=0;i<params.length;i++)p.setObject(i+1,params[i]);
    return p;
  }
  public static List<Map<String,Object>> rows(java.sql.Connection c,String sql,Object... args)throws SQLException {
    try(var p=query(c,sql,args);var r=p.executeQuery()){
      var list=new ArrayList<Map<String,Object>>();
      while(r.next()){var item=new LinkedHashMap<String,Object>();for(int i=1;i<=r.getMetaData().getColumnCount();i++)item.put(r.getMetaData().getColumnLabel(i),r.getObject(i));list.add(item);}
      return list;
    }
  }
  public static void change(java.sql.Connection c,String sql,Object... args)throws SQLException {
    try(var p=query(c,sql,args)){p.executeUpdate();}
  }
  public static void allow(boolean ok){if(!ok)throw new SecurityException();}
  public static void registrationStates(Map<String,Object> snapshot){
    long now=Workflow.now();
    for(var item:(List<Map<String,Object>>)snapshot.get("events")){
      long opens=Workflow.number(item,"register_at");
      String state="closed";
      if("live".equals(item.get("phase")) && now<Workflow.number(item,"deadline"))
        state=now<opens?"scheduled":"open";
      item.put("registration_state",state);

    }
  }
  public static void output(HttpServletResponse r,Object data)throws IOException{r.setContentType("application/json;charset=UTF-8");json.writeValue(r.getOutputStream(),data);}
  public static void requireEligible(String who)throws Exception{var rules=(Eligibility.Rules)LocateRegistry.getRegistry(System.getProperty("campus.rmi","eligibility"),Integer.getInteger("campus.rmiPort",1099),new Eligibility.TimedSockets()).lookup("rules");Workflow.require(rules.eligible(who),"报名资格不符");}
  public static String field(HttpServletRequest req,String name,int limit){String v=StringUtils.trimToEmpty(req.getParameter(name));Preconditions.checkArgument(!v.isEmpty() && v.length()<=limit,"请检查输入字段 "+name);return v;}
}

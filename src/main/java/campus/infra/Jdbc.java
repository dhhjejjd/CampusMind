package campus.infra;

import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.*;
import java.util.*;
import org.springframework.web.context.support.WebApplicationContextUtils;

/** Connections belong to this web application. Transaction owners always pass their connection through. */
@org.springframework.stereotype.Component
public final class Jdbc {
  private final DynamicRoutingDataSource pools;

  public Jdbc(javax.sql.DataSource pools) {
    this.pools = (DynamicRoutingDataSource) pools;
  }

  public Connection open(String host) throws SQLException {
    String source = switch (host) {
      case "primary" -> "primary";
      case "replica" -> "slave";
      default -> throw new IllegalArgumentException("Unknown database role");
    };
    return pools.getDataSource(source).getConnection();
  }

  public static Connection db(HttpServletRequest request, String host) throws SQLException {
    return WebApplicationContextUtils.getRequiredWebApplicationContext(request.getServletContext())
        .getBean(Jdbc.class).open(host);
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
  public static void scheduleLock(Connection c)throws SQLException {rows(c,"SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE");}
}

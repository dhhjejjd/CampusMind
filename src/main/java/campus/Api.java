package campus;

import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.Values;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;

/** Legacy Java callers. New handlers use the owning infrastructure services directly. */
public final class Api {
  private Api() {}
  public static final com.fasterxml.jackson.databind.ObjectMapper json = HttpSupport.json;
  public static List<Map<String,Object>> rows(Connection c,String sql,Object... args) throws SQLException {
    return Jdbc.rows(c,sql,args);
  }
  public static void change(Connection c,String sql,Object... args) throws SQLException {
    Jdbc.change(c,sql,args);
  }
  public static void registrationStates(Map<String,Object> snapshot){
    long now=Values.now();
    for(var item:(List<Map<String,Object>>)snapshot.get("events")){
      long opens=Values.number(item,"register_at");
      String state="closed";
      if("live".equals(item.get("phase")) && now<Values.number(item,"deadline"))
        state=now<opens?"scheduled":"open";
      item.put("registration_state",state);

    }
  }
}

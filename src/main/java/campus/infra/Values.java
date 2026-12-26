package campus.infra;

import jakarta.servlet.http.HttpServletRequest;
import java.util.Map;

public final class Values {
  private Values() {}
  public static long now(){return System.currentTimeMillis()/1000;}
  public static void require(boolean valid,String message){if(!valid)throw new IllegalArgumentException(message);}
  public static long number(Map<String,Object> row,String key){return ((Number)row.get(key)).longValue();}
  public static long param(HttpServletRequest r,String key,long fallback){String value=r.getParameter(key);return value==null||value.isBlank()?fallback:Long.parseLong(value);}
}

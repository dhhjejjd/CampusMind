package campus.infra;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.common.base.Preconditions;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.apache.commons.lang3.StringUtils;

public final class HttpSupport {
  private HttpSupport() {}
  public static final ObjectMapper json=new ObjectMapper();
  public static void allow(boolean ok){if(!ok)throw new SecurityException();}
  public static void output(HttpServletResponse r,Object data)throws IOException{r.setContentType("application/json;charset=UTF-8");json.writeValue(r.getOutputStream(),data);}
  public static String field(HttpServletRequest req,String name,int limit){String v=StringUtils.trimToEmpty(req.getParameter(name));Preconditions.checkArgument(!v.isEmpty() && v.length()<=limit,"请检查输入字段 "+name);return v;}
}

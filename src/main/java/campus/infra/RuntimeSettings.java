package campus.infra;

import java.io.IOException;
import java.util.*;
import org.apache.logging.log4j.*;

/** Process settings shared by the portable and clustered profiles. */
public final class RuntimeSettings {
  private RuntimeSettings() {}
  public static final Logger log=LogManager.getLogger("campus");
  public static final boolean LOCAL=Boolean.getBoolean("campus.local");
  public static String setting(String key){
    String value=System.getenv(key);
    if(value!=null&&!value.isBlank())return value;
    try(var in=java.nio.file.Files.newInputStream(java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","campus.properties"))){
      var props=new Properties();props.load(in);return Objects.requireNonNull(props.getProperty(key),"Missing runtime setting "+key);
    }catch(IOException e){throw new IllegalStateException("Missing runtime setting "+key);}
  }
}

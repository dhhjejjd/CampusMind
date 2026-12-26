package campus.study;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.Jdbc.change;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.Values.require;

/** Shared request, role and conflict rules for study features. */
public final class StudyInput {
    private StudyInput() {}
    public static final Set<String> TOPICS = Set.of("boundary","containment","travel","literature","other");
    private static boolean ready;

    public static synchronized void schema(Connection c,HttpServletRequest r) throws Exception {
        if (!LOCAL || ready) return;
        try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/study-help.sql")){
            String ddl=new String(in.readAllBytes(),StandardCharsets.UTF_8);
            for(String statement:ddl.split(";"))if(!statement.isBlank())change(c,statement);
        }
        ready=true;
    }
    public static final class Changed extends RuntimeException {
        public Changed(String message){super(message);}
    }
    public static void fields(HttpServletRequest r,String... names){
        require(r.getParameterMap().keySet().equals(Set.of(names))
                && r.getParameterMap().values().stream().allMatch(v->v.length==1),"请检查提交内容");
    }
    public static Identity.User student(Connection c,HttpServletRequest r) throws Exception {
        var u=Identity.identify(c,r);
        allow(u.role().equals("student") && u.scope().isEmpty() && u.uid().equals(u.effective())
                && r.getHeader("X-Campus-Grant")==null);
        return u;
    }
    public static String uuid(HttpServletRequest r,String key){
        String id=field(r,key,36);
        require(id.equalsIgnoreCase(UUID.fromString(id).toString()),"请重新打开页面");
        return id.toLowerCase(Locale.ROOT);
    }

}

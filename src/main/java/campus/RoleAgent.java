package campus;

import campus.access.Identity;
import campus.booking.Attendance;
import campus.catalog.PublicCatalog;
import campus.event.StudentRecommendations;
import campus.infra.Values;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.Connection;
import java.util.*;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.rows;

public final class RoleAgent {
    public static final Map<String,String> ROLES=Map.of(
        "club","社团负责人","gate","签到员","admin","校方管理员","system","系统运维","auditor","审计员");
    public static String owner(Identity.User user,String grant)throws Exception{
        if(!ROLES.containsKey(user.role())||user.uid().isBlank())throw new SecurityException();
        String key=json.writeValueAsString(List.of(user.uid(),user.role(),user.effective(),user.scope(),Objects.toString(grant,"")));
        return "~work:"+HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(key.getBytes(StandardCharsets.UTF_8)),0,28);
    }
    public static String clean(String text){
        return text.replaceAll("(?i)(?:bearer\\s+|sk-|eyJ)[a-zA-Z0-9_.-]{6,}|[a-zA-Z0-9_-]{32,}|[\\w.+-]+@[\\w.-]+|(?<![0-9])[0-9]{8,}(?![0-9])","[已隐藏]")
            .replaceAll("(?i)(密码|口令|密钥|票码|验证码|身份证号|手机号|学号|token|password|api[_ -]?key)\\s*[:：=]\\s*\\S+","[已隐藏]");
    }
    public static Map<String,Object> snapshot(Connection c,Identity.User user)throws Exception{
        String role=user.role();
        long now=Values.now();
        var data=new LinkedHashMap<String,Object>();
        data.put("核对时间",StudentRecommendations.stamp(now));
        if(role.equals("system")){
            var rt=Runtime.getRuntime();
            data.put("当前节点JVM堆已用MiB",(rt.totalMemory()-rt.freeMemory())/1048576);
            data.put("当前节点JVM堆上限MiB",rt.maxMemory()/1048576);
            data.put("当前节点运行秒数",java.lang.management.ManagementFactory.getRuntimeMXBean().getUptime()/1000);
            data.put("主库连接",c.isValid(2)?"可用":"待检查");
        }else if(role.equals("auditor")){
            var row=rows(c,"SELECT COUNT(*) AS total,COUNT(DISTINCT action) AS kinds,COUNT(DISTINCT actor) AS actors FROM auth_audit WHERE at_time>=? AND at_time<=?",now-86400,now).get(0);
            data.put("近24小时审计记录数",row.get("total"));
            data.put("操作类别数",row.get("kinds"));
            data.put("不同操作者数",row.get("actors"));
        }else if(role.equals("gate")){
            var args=new ArrayList<Object>();args.add(now);
            String where=" WHERE "+PublicCatalog.PUBLISHED+" AND e.ends>? AND ";
            if(user.scope().isEmpty()){where+="e.gate_user=?";args.add(user.uid());}
            else{where+="e.id=?";args.add(Integer.parseInt(user.scope()));}
            int open=0,later=0,arrived=0;
            for(var e:rows(c,"SELECT e.* FROM events e"+where,args.toArray())){
                if(!Attendance.worker(user,e))continue;
                var r=Attendance.rule(c,e);
                if(r.mode().equals("closed")||now>=r.stop())continue;
                if(now>=r.start())open++;else later++;
                arrived+=((Number)rows(c,"SELECT COUNT(*) AS total FROM tickets WHERE event_id=? AND state='in'",e.get("id")).get(0).get("total")).intValue();
            }
            data.put("当前可核验场次",open);data.put("待开放场次",later);data.put("上述场次累计签到人次",arrived);
        }else{
            String where=PublicCatalog.VISIBLE;
            var args=new ArrayList<Object>();
            if(role.equals("club")){where+=" AND e.owner=?";args.add(user.effective());}
            else if(!user.scope().isEmpty()){where+=" AND e.id=?";args.add(Integer.parseInt(user.scope()));}
            var labels=role.equals("club")?Map.of("pending","待审核","draft","草稿","rejected","退回修改"):Map.of("pending","待审核");
            for(String label:labels.values())data.put(label,0);
            int expired=0,soon=0;
            for(var e:rows(c,"SELECT e.phase,e.starts,e.deadline FROM events e WHERE "+where+(role.equals("club")?" AND e.phase IN ('pending','draft','rejected')":" AND e.phase='pending'"),args.toArray())){
                String label=labels.get(e.get("phase"));
                data.put(label,(int)data.get(label)+1);
                long start=((Number)e.get("starts")).longValue();
                if(((Number)e.get("deadline")).longValue()<=now)expired++;
                if(start>now&&start<=now+259200)soon++;
            }
            data.put("其中报名截止时间已过",expired);data.put("其中三天内开始",soon);
        }
        return data;
    }
}

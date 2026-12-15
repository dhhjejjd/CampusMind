import java.nio.file.*;
import java.sql.*;
import java.time.*;
import java.util.*;

/** Explicit local opt-in only. Requires the loopback H2 from local_run.py. */
public final class Demo183 {
    static PreparedStatement sql(Connection c,String query,Object... args)throws SQLException{
        var p=c.prepareStatement(query);
        for(int i=0;i<args.length;i++)p.setObject(i+1,args[i]);
        return p;
    }
    static boolean exists(Connection c,String q,Object...args)throws SQLException{
        try(var p=sql(c,q,args);var r=p.executeQuery()){return r.next();}
    }
    static void run(Connection c,boolean save,List<String> lines)throws Exception{
        try(var s=c.createStatement()){
            boolean has=exists(c,"SELECT 1 FROM information_schema.tables WHERE table_name='sample183'");
            if(save&&!has)s.execute("CREATE TABLE sample183(event_id INT PRIMARY KEY, title VARCHAR(160) NOT NULL UNIQUE, intro VARCHAR(300) NOT NULL)");
            c.setAutoCommit(false);
            int created=0,kept=0;
            if(!exists(c,"SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE"))throw new IllegalStateException("not a local campus fixture");
            ZoneId zone=ZoneId.of("Asia/Shanghai");
            long now=Instant.now().getEpochSecond();
            var day=Instant.ofEpochSecond(now).atZone(zone).toLocalDate();
            var titles=new HashSet<String>();
            for(String line:lines){
                String[] f=line.split("\t",-1);
                if(f.length!=7||!titles.add(f[5]))throw new IllegalArgumentException("invalid catalog");
                String place=f[3],title=f[5];int cap=Integer.parseInt(f[4]);
                if((has&&exists(c,"SELECT 1 FROM sample183 WHERE title=?",title))||exists(c,"SELECT 1 FROM events WHERE title=?",title)){
                    kept++;continue;
                }
                if(!exists(c,"SELECT 1 FROM campus_venues WHERE name=? AND availability='open' AND seats>=?",place,cap))
                    throw new IllegalStateException("unavailable venue "+place);
                long start=day.plusDays(Integer.parseInt(f[0])).atTime(LocalTime.parse(f[1])).atZone(zone).toEpochSecond();
                long duration=Integer.parseInt(f[2])*60L;
                int attempts=0;
                while(start<now+3600||exists(c,"SELECT 1 FROM events WHERE phase IN ('live','pending') AND place=? AND starts<? AND ends>?",place,start+duration,start)||
                      exists(c,"SELECT 1 FROM event_resource WHERE kind='venue' AND resource_key=? AND starts<? AND ends>?",place,start+duration,start)){
                    if(++attempts>14)throw new IllegalStateException("no slot "+place);
                    start+=86400;
                }
                String owner=titles.size()%2==1?"club":"club2";
                try(var p=c.prepareStatement("INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds) SELECT ?,?,?,'live',?,gate_id,?,?,?,600 FROM club_gates WHERE club_id=?",Statement.RETURN_GENERATED_KEYS)){
                    Object[] args={title,place,cap,owner,start,start+duration,start-600,owner};
                    for(int i=0;i<args.length;i++)p.setObject(i+1,args[i]);
                    if(!save){created++;continue;}
                    if(p.executeUpdate()!=1)throw new IllegalStateException("gate not unique");
                    try(var keys=p.getGeneratedKeys()){
                        if(!keys.next())throw new IllegalStateException();
                        try(var q=sql(c,"INSERT INTO sample183 VALUES(?,?,?)",keys.getInt(1),title,f[6])){q.executeUpdate();}
                    }
                }
                created++;
            }
            if(save)c.commit();else c.rollback();
            System.out.println((save?"inserted":"planned")+"="+created+" existing="+kept);
        }catch(Exception e){if(!c.getAutoCommit())c.rollback();throw e;}
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=2||!Set.of("--apply","--check","--self-test").contains(args[1]))throw new IllegalArgumentException("port --check|--apply, or 0 --self-test");
        int port=Integer.parseInt(args[0]);
        var rows=Files.readAllLines(Path.of("lab/activities183.tsv"));
        if(port==0&&args[1].equals("--self-test")){
            try(var c=DriverManager.getConnection("jdbc:h2:mem:demo;MODE=MySQL;DATABASE_TO_LOWER=TRUE","sa","");
                var s=c.createStatement()){
                for(String path:List.of("local-schema.sql","lab/change-schema.sql","lab/attendance.sql","lab/student-chat.sql","lab/spring-phase2.sql","lab/shifts.sql","lab/preparation.sql","lab/forum.sql","lab/venue-migration.sql"))
                    s.execute("RUNSCRIPT FROM '"+path+"'");
                s.execute("INSERT INTO club_gates VALUES('club','gate'),('club2','gate2')");
                run(c,true,rows);run(c,true,rows);
                if(!exists(c,"SELECT 1 FROM sample183 a JOIN events e ON e.id=a.event_id HAVING COUNT(*)=24 AND COUNT(DISTINCT e.place)=10")||
                   exists(c,"SELECT 1 FROM sample183 s JOIN events a ON a.id=s.event_id JOIN events b ON b.id<>a.id AND b.phase='live' AND b.place=a.place AND a.starts<b.ends AND b.starts<a.ends"))
                    throw new IllegalStateException("catalog coverage");
                System.out.println("PASS 24 unique sessions across ten places, no overlapping venues");
            }
            return;
        }
        if(port<=1024||port>65535||args[1].equals("--self-test"))throw new IllegalArgumentException();
        try(var c=DriverManager.getConnection("jdbc:h2:tcp://127.0.0.1:"+port+"/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE;IFEXISTS=TRUE","sa","")){
            run(c,args[1].equals("--apply"),rows);
        }
    }
}
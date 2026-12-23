package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.sql.*;
import java.time.*;
import java.util.concurrent.*;
public class AlertTest153 {
 static String url="jdbc:h2:mem:alerts;MODE=MySQL;DATABASE_TO_LOWER=TRUE";
 static int count(Statement s)throws Exception{
  try(var rs=s.executeQuery("select count(*) from notices")){rs.next();return rs.getInt(1);}
 }
 static void run(long t)throws Exception{
  try(var c=DriverManager.getConnection(url)){c.setAutoCommit(false);AssistantAlerts.execute(c,"student",t);c.commit();}
 }
 public static void main(String[] args)throws Exception{
  try(var c=DriverManager.getConnection(url);var st=c.createStatement()){
   AssistantAlerts.init(c);
   st.execute("create table attendance_rule(event_id int,register_at bigint);create table tickets(event_id int,student varchar,state varchar,expires bigint);create table events(id int,title varchar,place varchar,starts bigint,ends bigint,deadline bigint,capacity int,phase varchar);create table notices(event_id int,student varchar,body varchar)");
   long t=Instant.parse("2026-12-14T00:00:00Z").getEpochSecond();
   st.execute("insert into assistant_alert values('student',30,'能源',1,8,1,0,1)");
   st.execute("insert into events values(1,'阅读','图书馆总馆',"+(t+1800)+","+(t+3600)+","+t+",10,'live'),(2,'能源','南教楼',"+(t+4800)+","+(t+5500)+","+(t+4000)+",10,'live'),(3,'能源冲突','讲堂群',"+(t+2400)+","+(t+3450)+","+(t+2300)+",10,'live')");
   st.execute("insert into tickets values(1,'student','booked',0)");
   run(t-1);assert count(st)==0;
   ExecutorService pool=Executors.newFixedThreadPool(2);
   try{var a=pool.submit(()->{run(t);return 1;});var b=pool.submit(()->{run(t);return 1;});a.get();b.get();}finally{pool.shutdown();}
   assert count(st)==2:count(st);
   run(t+1);assert count(st)==2;
   st.execute("update assistant_alert set paused=1;update events set starts=starts+604800,ends=ends+604800,deadline=deadline+604800;delete from tickets");
   run(t+604800);assert count(st)==2;
   st.execute("update assistant_alert set paused=0,topic=''");
   run(t+604800);assert count(st)==3;
   run(t+604860);assert count(st)==3;
   System.out.println("PASS quiet, 08:00, two workers, overlap, coalescing, pause, new week, ticket cancellation");
  }
 }
}

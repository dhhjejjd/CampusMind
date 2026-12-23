package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.sql.*;
import java.util.*;
public class Ranking152 {
 static List<Integer> ids(Connection c,String interest,String gap,String pause)throws Exception{
  return StudentRecommendations.query(c,"test","推荐活动",List.of(),1000,StudentRecommendations.Preference.read(interest,gap,pause)).facts().stream().map(m->((Number)m.get("id")).intValue()).toList();
 }
 public static void main(String[] args)throws Exception{
  try(var c=DriverManager.getConnection("jdbc:h2:mem:rank;MODE=MySQL;DATABASE_TO_LOWER=TRUE");var st=c.createStatement()){
   st.execute("create table campus_venues(name varchar);create table identities(uid varchar,personalized int);insert into identities values('test',1);create table attendance_rule(event_id int,register_at bigint);create table tickets(id int,event_id int,student varchar,state varchar,expires bigint);create table events(id int,title varchar,place varchar,starts bigint,ends bigint,deadline bigint,capacity int,phase varchar)");
   st.execute("insert into events values(1,'阅读','图书馆总馆',3800,3900,3000,10,'live'),(2,'能源','南教楼',4800,4900,4000,10,'live'),(3,'音乐','讲堂群',3799,3999,3100,10,'live'),(4,'体育','体育馆',1300,2000,1200,10,'live'),(5,'摄影','讲堂群',1700,2100,1500,10,'live')");
   st.execute("insert into tickets values(1,4,'test','offered',1200)");
   assert ids(c,"能源","30","0").equals(List.of(2,1));
   assert ids(c,"阅读","30","0").equals(List.of(1,2));
   assert ids(c,"能源","30","1").equals(List.of(3,1,2));
   st.execute("insert into events values(6,'阅读','图书馆东馆',100,300,90,10,'ended');insert into tickets values(2,6,'test','in',0)");
   assert ids(c,"","0","0").equals(List.of(1,3,2));
   assert ids(c,"能源","30","1").equals(List.of(3,1,2));
   st.execute("update identities set personalized=0");
   assert ids(c,"","0","0").equals(List.of(3,1,2));
   System.out.println("PASS interest reversal, 1799/1800s boundary, overlap, history, pause, opt-out");
  }
 }
}

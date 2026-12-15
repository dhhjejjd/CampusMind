package campus;

import java.sql.*;
import java.util.*;
import jakarta.servlet.http.HttpServletRequest;
import static campus.Api.*;

final class Workflow {
  static long now(){return System.currentTimeMillis()/1000;}
  static boolean club(String who){return Accounts.role(who).equals("club");}
  static void require(boolean valid,String message){if(!valid)throw new IllegalArgumentException(message);}
  static long number(Map<String,Object> row,String key){return ((Number)row.get(key)).longValue();}
  static long param(HttpServletRequest r,String key,long fallback){String value=r.getParameter(key);return value==null||value.isBlank()?fallback:Long.parseLong(value);}
  static Map<String,Object> event(Connection c,int id) throws SQLException {
    var result=rows(c,"SELECT * FROM events WHERE id=? FOR UPDATE",id);
    require(!result.isEmpty(),"场次不存在");return result.get(0);
  }
  static long occupied(Connection c,int id) throws SQLException {
    return number(rows(c,"SELECT COUNT(*) n FROM tickets WHERE event_id=? AND state IN ('offered','booked','in')",id).get(0),"n");
  }
  static void scheduleLock(Connection c)throws SQLException {rows(c,"SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE");}
  static void conflict(Connection c,int id,String place,long begin,long end)throws SQLException{
    require(begin<end,"开始时间必须早于结束时间");
    var busy=rows(c,"SELECT title,starts,ends FROM events WHERE id<>? AND place=? AND phase='live' AND starts<? AND ends>? ORDER BY starts LIMIT 1",id,place,end,begin);
    var resources=rows(c,"SELECT 1 FROM event_resource other WHERE other.event_id<>? AND other.starts<? AND other.ends>? AND ((other.kind='venue' AND other.resource_key=?) OR EXISTS(SELECT 1 FROM event_resource mine WHERE mine.event_id=? AND mine.kind<>'venue' AND mine.kind=other.kind AND mine.resource_key=other.resource_key)) LIMIT 1",id,end,begin,place,id);
    require(resources.isEmpty(),"场馆、设备或岗位已被占用");
    if(id>0)require(rows(c,"SELECT 1 FROM event_resource r JOIN event_shift s ON s.student=r.resource_key "+
        "WHERE r.event_id=? AND r.kind='duty' AND s.event_id<>? AND s.stage IN ('pending','accepted') "+
        "AND s.starts<? AND s.ends>? LIMIT 1",id,id,end,begin).isEmpty(),"岗位人员在该时段另有排班");
    if(!busy.isEmpty()){var e=busy.get(0);throw new IllegalArgumentException("场地冲突："+e.get("title")+" "+java.time.Instant.ofEpochSecond(number(e,"starts"))+" 至 "+java.time.Instant.ofEpochSecond(number(e,"ends")));}
  }
  static void notify(Connection c,int id,String text)throws SQLException{
    change(c,"INSERT INTO notices(event_id,student,body) SELECT event_id,student,? FROM tickets WHERE event_id=?",text,id);
  }
  // Caller holds the event row lock through ticket release and promotion.
  static void releaseMembership(Connection c,int id,String uid,boolean closing) throws SQLException {
    var teams=rows(c,"SELECT t.id,t.leader FROM project_team t JOIN project_member m ON m.team=t.id WHERE m.event_id=? AND m.student=?",id,uid);
    if(teams.isEmpty())return;
    var team=teams.get(0).get("id");
    boolean leader=uid.equals(teams.get(0).get("leader"));
    require(!leader||closing,"请先在项目组队中解散队伍，再取消报名");
    change(c,"INSERT INTO notices(event_id,student,body) SELECT event_id,student,? FROM project_member WHERE team=? AND student<>?",
        leader?"队长注销账号，队伍已解散。":"有队员取消报名，请重新核对队伍人数。",team,uid);
    if(leader)change(c,"DELETE FROM project_team WHERE id=?",team);
    else{
      change(c,"DELETE FROM project_member WHERE team=? AND student=?",team,uid);
      change(c,"UPDATE project_team SET stage='forming',revision=revision+1 WHERE id=?",team);
    }
  }
  static void fill(Connection c,Map<String,Object> e)throws SQLException{
    int id=(int)number(e,"id");if(!"live".equals(e.get("phase"))||now()>=number(e,"ends"))return;
    long free=number(e,"capacity")-occupied(c,id);
    if(free<=0)return;
    for(var t:rows(c,"SELECT id,student FROM tickets WHERE event_id=? AND state='waiting' ORDER BY id LIMIT "+free,id)){
      long seconds=number(e,"offer_seconds");
      try(var update=query(c,"UPDATE tickets SET state=?,expires=? WHERE id=? AND state='waiting'",seconds>0?"offered":"booked",seconds>0?Math.min(number(e,"ends"),now()+seconds):0,t.get("id"))){
        if(update.executeUpdate()!=1)continue;
      }
      change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",id,t.get("student"),seconds>0?"有席位可确认，请在截止前确认。":"候补成功，已获得入场票。");
    }
  }
  static void expire(Connection c,Map<String,Object> e)throws SQLException{
    int id=(int)number(e,"id");
    var old=rows(c,"SELECT id,student FROM tickets WHERE event_id=? AND state='offered' AND expires<=?",id,now());
    if(old.isEmpty())return;
    for(var t:old){
      change(c,"DELETE FROM tickets WHERE id=?",t.get("id"));
      change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",id,t.get("student"),"递补确认已过期，可重新排队。");
    }
    fill(c,e);change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'offer_expired')",id);
  }
  // Caller holds the calendar lock. Both a regular activity and a split use the same validation and gate.
  static int createDraft(Connection c,String who,String title,String place,long cap,long start,long end,long deadline,long seconds)throws Exception{
      allow(club(who));
      validate(cap,deadline,start,end,seconds);VenueDirectory.validateCapacity(c,place,cap);conflict(c,0,place,start,end);
      try(var p=c.prepareStatement("INSERT INTO events(title,place,capacity,owner,gate_user,starts,ends,deadline,offer_seconds) VALUES(?,?,?,?,?,?,?,?,?)",Statement.RETURN_GENERATED_KEYS)){
        Object[] vals={title,place,cap,who,rows(c,"SELECT gate_id FROM club_gates WHERE club_id=?",who).stream().findFirst().orElseThrow(()->new IllegalArgumentException("社团尚未配置签到工作台")).get("gate_id"),start,end,deadline,seconds};for(int i=0;i<vals.length;i++)p.setObject(i+1,vals[i]);p.executeUpdate();
        try(var keys=p.getGeneratedKeys()){keys.next();return keys.getInt(1);}
      }
    }
  static int apply(Connection c,HttpServletRequest r,String op,String who,int id)throws Exception{
    if(Set.of("/create","/edit","/approve","/submit","/move","/end","/withdraw").contains(op))scheduleLock(c);
    if(op.equals("/create")){
      allow(club(who));long cap=param(r,"capacity",30),start=param(r,"starts",now()+3600),end=param(r,"ends",start+3600),deadline=param(r,"deadline",start),seconds=param(r,"offer_seconds",0);
      return createDraft(c,who,field(r,"title",160),field(r,"place",120),cap,start,end,deadline,seconds);
    }
    var e=event(c,id);String phase=e.get("phase").toString();boolean owner=who.equals(e.get("owner")),admin=Accounts.role(who).equals("admin");
    TicketActions selection=null;
    if(op.equals("/cancel")||op.equals("/confirm")){
      allow(Accounts.role(who).equals("student"));
      selection=TicketActions.lock(c,who,id,r,op.equals("/confirm"));
    }
    expire(c,e);
    if(r.getParameter("intent")!=null){
        if(Set.of("/submit","/approve").contains(op)){
            var actor=Identity.identify(c,r);
            allow(actor.scope().isEmpty()&&actor.uid().equals(who)&&actor.role().equals(op.equals("/approve")?"admin":"club"));
            require(param(r,"revision",-1)==number(e,"revision")&&number(e,"deadline")>now(),"申请已变化或报名已截止，请重新核对");
        }
        if(selection!=null) {
          Identity.consume(c,field(r,"intent",64),op.substring(1),who,id,selection.intentRevision(),selection.ticketId());
        } else {
          var mine=rows(c,"SELECT id FROM tickets WHERE event_id=? AND student=?",id,who);
          Identity.consume(c,field(r,"intent",64),op.substring(1),who,id,number(e,"revision"),mine.isEmpty()?0:number(mine.get(0),"id"));
        }
    }
    switch(op){
      case "/submit","/approve","/reject","/withdraw","/end" -> {
        if((op.equals("/approve")||op.equals("/reject")) && r.getParameter("revision")!=null){allow(admin);require(param(r,"revision",-1)==number(e,"revision"),"申请已更新，请核对最新内容后再审批");}
        String next;
        switch(op){
          case "/submit" -> {allow(owner);if(r.getParameter("revision")!=null)require(param(r,"revision",-1)==number(e,"revision"),"申请已修改，请刷新再提交");require(Set.of("draft","rejected").contains(phase),"仅草稿或驳回可提交");next="pending";}
          case "/approve" -> {allow(admin);require(phase.equals("pending"),"仅待审场次可批准");next="live";}
          case "/reject" -> {allow(admin);require(phase.equals("pending"),"状态不支持驳回");String reason=r.getParameter("reason");
            {reason=reason==null?"未填写具体意见":reason.trim();require(!reason.isEmpty()&&reason.length()<=400,"请填写不超过400字的退回意见");change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",id,e.get("owner"),"审批退回："+reason);}
            next="rejected";}
          case "/withdraw" -> {allow(owner||admin);require(!Set.of("cancelled","ended").contains(phase),"活动已关闭");next="cancelled";}
          default -> {allow(owner||admin);require(phase.equals("live"),"仅已发布场次可结束");next="ended";}
        }
        if(next.equals("pending")||next.equals("live"))VenueDirectory.validateCapacity(c,e.get("place").toString(),number(e,"capacity"));
        if(next.equals("pending")||next.equals("live"))conflict(c,id,e.get("place").toString(),number(e,"starts"),number(e,"ends"));
        change(c,"UPDATE events SET phase=?,revision=revision+1 WHERE id=?",next,id);
        if(next.equals("cancelled"))change(c,"UPDATE project_team SET stage='cancelled',revision=revision+1 WHERE event_id=?",id);
        if(next.equals("cancelled")||next.equals("ended"))change(c,"DELETE FROM event_resource WHERE event_id=?",id);
        if(next.equals("cancelled")||next.equals("ended"))notify(c,id,next.equals("cancelled")?"活动已取消，入场票失效。":"活动已结束，可查看参与记录。");
      }
      case "/edit","/move" -> {
        allow(admin||owner);require(!Set.of("cancelled","ended").contains(phase),"已关闭场次不能修改");
        if(phase.equals("live"))allow(admin);
        if(r.getParameter("revision")!=null)require(param(r,"revision",-1)==number(e,"revision"),"场次已更新，请载入最新场次后再保存");
        long cap=param(r,"capacity",number(e,"capacity")),start=param(r,"starts",number(e,"starts")),end=param(r,"ends",number(e,"ends")),deadline=param(r,"deadline",number(e,"deadline"));
        String place=field(r,"place",120);validate(cap,deadline,start,end,number(e,"offer_seconds"));VenueDirectory.validateCapacity(c,place,cap);
        if(phase.equals("live")&&!place.equals(e.get("place")))require(rows(c,"SELECT id FROM campus_venues WHERE name=?",place).isEmpty(),"已建档场馆请通过换场预览与复核");require(cap>=occupied(c,id),"容量低于已占用席位");conflict(c,id,place,start,end);
        if(!place.equals(e.get("place")))change(c,"DELETE FROM event_room WHERE event_id=?",id);
        change(c,"UPDATE events SET capacity=?,place=?,starts=?,ends=?,deadline=?,revision=revision+1 WHERE id=?",cap,place,start,end,deadline,id);
        change(c,"UPDATE event_resource SET starts=?,ends=?,resource_key=CASE WHEN kind='venue' THEN ? ELSE resource_key END WHERE event_id=?",start,end,place,id);
        notify(c,id,"场次已变更，请核对地点 "+place+"、时间和容量；原票号保留。");fill(c,event(c,id));
      }
      case "/join" -> {
        allow(Accounts.role(who).equals("student"));require(phase.equals("live"),"活动未开放");require(now()>=Attendance.rule(c,e).register(),"报名尚未开放");require(now()<number(e,"deadline"),"报名已截止");
        if(rows(c,"SELECT id FROM tickets WHERE event_id=? AND student=?",id,who).isEmpty()){
          boolean available=occupied(c,id)<number(e,"capacity");
          require(available||!Boolean.TRUE.equals(r.getAttribute("studentChatFormalSeat")),"正式席位已满");
          change(c,"INSERT INTO tickets(event_id,student,state,token) VALUES(?,?,?,?)",id,who,available?"booked":"waiting",UUID.randomUUID().toString());
          // Only a genuinely new confirmed seat invalidates the issued round, even if later cancelled.
          if(available)change(c,"UPDATE round_plan SET stage='stale',updated_at=?,version_no=version_no+1 WHERE event_id=? AND stage='confirmed'",now(),id);
        }
      }
      case "/cancel" -> {
        releaseMembership(c,id,who,false);
        selection.check(false,now());
        try(var p=query(c,"DELETE FROM tickets WHERE event_id=? AND student=? AND id=? AND state=? AND expires=?",
            id,who,selection.ticketId(),selection.state(),selection.expires())){
          require(p.executeUpdate()==1,"票据已变化，请刷新票夹");
        }
        fill(c,e);
      }
      case "/confirm" -> {
        long time=now();
        selection.check(true,time);
        try(var p=query(c,"UPDATE tickets SET state='booked',expires=0 WHERE event_id=? AND student=? AND id=? AND state='offered' AND expires=? AND expires>?",
            id,who,selection.ticketId(),selection.expires(),time)){
          require(p.executeUpdate()==1,"邀请无效或已过期");
        }
      }
      case "/checkin" -> throw new IllegalArgumentException("请使用动态签到工作台");
      case "/seen","/read","/ack" -> {
        long notice=param(r,"notice",0);
        if(op.equals("/ack")){
          scheduleLock(c);
          var receipts=rows(c,"SELECT r.notice_id,r.reminder_id FROM change_receipts r JOIN venue_changes b ON b.id=r.batch JOIN events e ON e.id=b.event_id JOIN tickets t ON t.event_id=e.id AND t.student=r.student WHERE (r.notice_id=? OR r.reminder_id=?) AND r.student=? AND e.id=? AND b.status='approved' AND e.phase='live' AND e.ends>? AND e.place=b.new_place AND NOT EXISTS(SELECT 1 FROM venue_changes newer WHERE newer.event_id=e.id AND newer.status='approved' AND newer.revision>b.revision)",notice,notice,who,id,now());
          require(!receipts.isEmpty(),"此通知无需回执，或该换场安排已失效");
          var receipt=receipts.get(0);
          change(c,"UPDATE notices SET seen=1,is_read=1,ack=1 WHERE student=? AND event_id=? AND (id=? OR id=?)",who,id,receipt.get("notice_id"),receipt.get("reminder_id"));
          break;
        }
        String col=op.substring(1);
        try(var p=query(c,"UPDATE notices SET seen=1"+(col.equals("seen")?"":",is_read=1")+(col.equals("ack")?",ack=1":"")+" WHERE id=? AND student=? AND event_id=?",notice,who,id)){p.executeUpdate();}
      }
      default -> throw new IllegalArgumentException("未知操作");
    }
    return id;
  }
  static void validate(long cap,long deadline,long start,long end,long seconds){
    require(cap>=1&&cap<=10000,"容量范围 1–10000");require(deadline<=start&&start<end,"截止、开始、结束时间顺序错误");require(seconds==0||(seconds>=3&&seconds<=86400),"邀请时限范围 3–86400 秒");
  }
}

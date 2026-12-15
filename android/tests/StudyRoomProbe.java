package app.campusmind.mobile;

import java.io.InterruptedIOException;
import java.nio.file.*;
import java.util.*;
import org.json.JSONObject;

/** Transport-only checks against the synthetic loopback Tomcat from lab/mobile197.py. */
public final class StudyRoomProbe {
 private static void check(boolean value){
  if(!value)throw new AssertionError("study room contract");
 }
 private static PeerApi login(JSONObject vault,int port,String uid)throws Exception{
  Api api=new Api("http://127.0.0.1:"+port);
  api.login(uid,vault.getString(uid));
  return new PeerApi(api,uid);
 }
 private static StudyRoomState request(PeerApi api,PeerApi.Booking row,String... args)throws Exception{
  return new StudyRoomState(api.study(row,()->true,args),row.topic,row.starts,row.mentor);
 }
 private static StudyRoomState read(PeerApi api,PeerApi.Booking row)throws Exception{
  return request(api,row,"action","read");
 }
 public static void main(String[] args)throws Exception{
  Path dir=Path.of(args[0]).toRealPath();
  int port=Integer.parseInt(args[1]);
  check(dir.getFileName().toString().startsWith("cm175-")&&port>1024&&port<65536
    &&!Set.of(18080,18081,18082,18088,18880).contains(port));
  String learner=args[2],tutor=args[3],id=args[4],step=args[5];
  check(!learner.equals(tutor)&&Set.of("initial","next","missed").contains(step));
  JSONObject vault=new JSONObject(Files.readString(dir.resolve("private-accounts.json")));
  PeerApi student=login(vault,port,learner),mentor=login(vault,port,tutor);
  var row=student.read().bookings.get(id);
  var other=mentor.read().bookings.get(id);
  check(row.canStudy()&&other.canStudy()&&other.mentor&&!row.mentor);
  try{read(mentor,row);throw new AssertionError("foreign booking");}catch(SecurityException expected){}
  try{student.study(row,()->false,"action","read");throw new AssertionError("closed page");}
  catch(InterruptedIOException expected){}
  var view=read(student,row);
  var coach=read(mentor,other);
  check(coach.quiz==null&&coach.prompts.size()==3&&view.prompts.isEmpty());
  if(step.equals("missed")){
   check(view.quiz.stage.equals("missed")&&view.quiz.questions.isEmpty()&&view.quiz.receipts.isEmpty());
   System.out.println("PASS Android/JVM missed retest, no answer key");return;
  }
  int round=step.equals("initial")?1:2;
  if(round==1){
   check(view.canFinish&&view.quiz==null&&view.lines.isEmpty());
   var send=coach.say(1);
   request(mentor,other,send);
   request(mentor,other,send); // An identical message ID must not duplicate a line.
   view=read(student,row);
   check(view.lines.size()==1&&view.lines.get(0).contains(coach.prompts.get(1)));
   var feedback=request(student,row,view.say(0));
   check(feedback.lines.size()==2&&read(mentor,other).lines.get(1).contains(view.options.get(0)));
   view=request(student,row,feedback.finish());
  }
  var test=view.quiz;
  check(test.ready&&test.round==round&&view.options.isEmpty()&&view.lines.isEmpty()&&test.receipts.isEmpty());
  check(read(student,row).quiz.sameAttempt(test));
  String[] answer=test.answer(0,1);
  var receipt=request(student,row,answer).quiz;
  check(receipt.stage.equals(round==1?"waiting":"complete")&&receipt.receipts.size()==2);
  check(receipt.receipts.equals(read(student,row).quiz.receipts));
  check(receipt.receipts.equals(request(student,row,answer).quiz.receipts));
  try{request(student,row,test.answer(1,0));throw new AssertionError("replaced first answer");}
  catch(Api.Rejected conflict){check(conflict.status==409);}
  check(read(mentor,other).quiz==null);
  System.out.println("PASS Android/JVM "+step+" booking "+row.state+", private first answer and receipt");
 }
}

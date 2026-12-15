package app.campusmind.mobile;

import java.io.IOException;
import java.util.*;
import org.json.*;

/** Standalone offline model checks. Compile alongside StudyRoomState with the Android tools' json.jar. */
public final class StudyRoomStateTest {
 private static final long START=500_000L,OPEN=START+20*3600,CLOSE=OPEN+8*3600;
 private static final String ID=UUID.randomUUID().toString();
 private static void check(boolean ok){if(!ok)throw new AssertionError("study state");}
 private interface Call{void run()throws Exception;}
 private static void reject(Call c)throws Exception{
  try{c.run();throw new AssertionError("invalid command or response accepted");}
  catch(IOException expected){}
 }
 private static JSONObject room(long now,boolean mentor)throws Exception{
  boolean open=now>=START&&now<START+900;
  JSONArray prompts=new JSONArray(List.of("先画图吗？","端点呢？","提前一分钟呢？"));
  return new JSONObject().put("now",now).put("starts",START).put("topic","boundary").put("mentor",mentor)
   .put("window",now<START?"before":open?"open":"ended")
   .put("prompts",mentor?prompts:new JSONArray()).put("lines",new JSONArray())
   .put("options",!open?new JSONArray():mentor?prompts:new JSONArray(List.of("甲","乙","丙","丁")));
 }
 private static JSONObject test(String stage,int round)throws Exception{
  boolean first=stage.equals("ready")&&round==1;
  JSONObject item=new JSONObject().put("prompt","测试题").put("options",new JSONArray(List.of("甲","乙","丙")));
  JSONObject test=new JSONObject().put("id",ID).put("stage",stage).put("round",round)
   .put("opens",first?0:OPEN).put("closes",first?0:CLOSE)
   .put("questions",stage.equals("missed")?new JSONArray():new JSONArray().put(item).put(item));
  if(!first)test.put("firstScore",1);
  if(stage.equals("waiting")||stage.equals("complete"))
   test.put("result",new JSONObject().put("answers",new JSONArray("[1,2]")).put("correct",new JSONArray("[1,0]"))
      .put("score",1).put("why",new JSONArray(List.of("理由甲","理由乙"))));
  return test;
 }
 private static StudyRoomState read(JSONObject data)throws Exception{
  return new StudyRoomState(data,"boundary",START,false);
 }
 private static StudyRoomState quiz(long now,String stage,int round)throws Exception{
  return read(room(now,false).put("options",new JSONArray()).put("test",test(stage,round)));
 }
 private static void drafts()throws Exception{
  var draft=new StudyRoomState.Draft();
  var first=quiz(START,"ready",1).quiz;
  draft.show(first);
  draft.choose(0,1);
  draft.show(quiz(START+15,"ready",1).quiz);
  check(draft.choice(0)==1&&draft.choice(1)==-1);
  draft.choose(1,2);
  // Confirmation, expiring permission lease or failed poll. No editing until revalidated.
  draft.suspend();draft.suspend();draft.choose(0,2);
  check(draft.choice(0)==-1&&draft.choice(1)==-1);
  draft.show(quiz(START+900,"ready",1).quiz);
  check(draft.choice(0)==1&&draft.choice(1)==2);
  var changed=test("ready",1);
  changed.getJSONArray("questions").getJSONObject(0).put("options",new JSONArray(List.of("乙","甲","丙")));
  var reordered=new StudyRoomState.Quiz(changed,START);
  var another=new StudyRoomState.Quiz(test("ready",1).put("id",UUID.randomUUID().toString()),START);
  for(var other:List.of(reordered,another,quiz(OPEN,"ready",2).quiz,quiz(OPEN-1,"waiting",1).quiz,
                         quiz(CLOSE,"missed",2).quiz,quiz(CLOSE+1,"complete",2).quiz)){
   draft.show(first);draft.choose(0,2);draft.suspend();draft.show(other);
   check(draft.choice(0)==-1&&draft.choice(1)==-1);
  }
  draft.show(first);draft.choose(0,1);draft.clear();draft.show(first);
  check(draft.choice(0)==-1);
  draft.choose(1,2);draft.show(null);draft.show(first);
  check(draft.choice(1)==-1);
 }
 public static void main(String[] args)throws Exception{
  drafts();
  var before=read(room(START-1,false));
  check(before.refreshAt==START&&!before.canFinish);
  reject(()->before.say(0));
  var current=read(room(START,false));
  check(current.refreshAt==START+900&&current.canFinish&&current.finish()[1].equals("finish"));
  check(current.say(3)[5].equals("3")&&!current.say(1)[3].equals(current.say(1)[3]));
  reject(()->current.say(4));
  var other=new StudyRoomState(room(START,false).put("topic","other"),"other",START,false);
  reject(other::finish);
  var mentor=new StudyRoomState(room(START,true),"boundary",START,true);
  check(mentor.prompts.size()==3&&mentor.options.equals(mentor.prompts));
  reject(mentor::finish);
  reject(()->new StudyRoomState(room(START,true).put("test",test("ready",1)),"boundary",START,true));
  reject(()->read(room(START,true)));
  reject(()->read(room(START,false).put("topic","literature")));
  reject(()->read(room(START,false).put("starts",START-1)));
  var first=quiz(START,"ready",1);
  check(first.quiz.sameAttempt(quiz(START+900,"ready",1).quiz));
  check(Arrays.equals(first.quiz.answer(0,2),new String[]{"action","answer","id",ID,"round","1","a","0","b","2"}));
  reject(()->first.quiz.answer(-1,0));
  reject(()->first.quiz.answer(0,3));
  reject(()->first.say(0));
  reject(()->read(room(START+900,false).put("test",test("ready",1).put("result",new JSONObject()))));
  var waiting=quiz(OPEN-1,"waiting",1);
  check(waiting.refreshAt==OPEN&&waiting.quiz.receipts.size()==2&&waiting.quiz.score==1);
  reject(()->waiting.quiz.answer(0,1));
  reject(()->quiz(OPEN-1,"ready",2));
  var next=quiz(OPEN,"ready",2);
  check(next.refreshAt==CLOSE&&!next.quiz.sameAttempt(first.quiz)&&next.quiz.receipts.isEmpty());
  reject(()->quiz(CLOSE,"ready",2));
  var missed=quiz(CLOSE,"missed",2);
  check(missed.quiz.questions.isEmpty()&&missed.quiz.score==-1);
  reject(()->missed.quiz.answer(0,1));
  var complete=quiz(CLOSE+1,"complete",2);
  check(complete.quiz.score==1&&complete.quiz.firstScore==1&&complete.quiz.receipts.get(1).contains("理由乙"));
  reject(()->complete.quiz.answer(0,1));
  System.out.println("PASS study room states, draft freeze and restore, role isolation, immutable attempts and retest boundaries");
 }
}

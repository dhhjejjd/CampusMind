package app.campusmind.mobile;

import java.io.IOException;
import java.util.*;
import org.json.*;

/** Parse only the authenticated booking view. A server response, never the phone clock, unlocks a test. */
final class StudyRoomState {
 final String window;
 final long now,refreshAt;
 final boolean canFinish;
 final List<String> prompts,options,lines;
 final Quiz quiz;

 private static void check(boolean value)throws IOException{if(!value)throw new IOException();}
 private static List<String> strings(JSONArray a,int count)throws Exception{
  check(a.length()==count);
  List<String> out=new ArrayList<>();
  for(int i=0;i<count;i++){
   check(a.get(i) instanceof String&&!a.getString(i).trim().isEmpty());
   out.add(a.getString(i));
  }
  return Collections.unmodifiableList(out);
 }
 StudyRoomState(JSONObject data,String topic,long starts,boolean mentor)throws Exception{
  now=data.getLong("now");
  window=data.getString("window");
  check(now>0&&now<253402300800L&&topic.equals(data.getString("topic"))&&starts==data.getLong("starts")
    &&Boolean.valueOf(mentor).equals(data.get("mentor")));
  check(window.equals(now<starts?"before":now<starts+900?"open":"ended"));
  boolean open=window.equals("open"),assessed=!mentor&&!"other".equals(topic);
  prompts=strings(data.getJSONArray("prompts"),mentor?3:0);
  if(data.has("test")){
   check(assessed&&now>=starts);
   quiz=new Quiz(data.getJSONObject("test"),now);
  }else{
   check(!assessed||!window.equals("ended"));
   quiz=null;
  }
  canFinish=assessed&&open&&quiz==null;
  options=strings(data.getJSONArray("options"),open&&quiz==null?(mentor?3:4):0);
  if(open&&mentor)check(options.equals(prompts));
  JSONArray board=data.getJSONArray("lines");
  check(board.length()<=60&&(quiz==null||!quiz.ready||board.length()==0));
  List<String> rows=new ArrayList<>();
  for(int i=0;i<board.length();i++){
   JSONObject line=board.getJSONObject(i);
   String side=line.getString("side");
   check("mentor".equals(side)||"student".equals(side));
   String label=mentor=="mentor".equals(side)?"我":mentor?"求助同学":"讲解同学";
   rows.add(label+" · "+line.getString("text"));
  }
  lines=Collections.unmodifiableList(rows);
  // A learner already taking the first quiz may keep working as the whiteboard closes.
  long next=now<starts?starts:open&&quiz==null?starts+900:Long.MAX_VALUE;
  if(quiz!=null&&quiz.stage.equals("waiting"))next=Math.min(next,quiz.opens);
  if(quiz!=null&&quiz.ready&&quiz.round==2)next=Math.min(next,quiz.closes);
  refreshAt=next;
 }

 String[] say(int index)throws IOException{
  check(index>=0&&index<options.size()&&lines.size()<60);
  return new String[]{"action","say","id",UUID.randomUUID().toString(),"choice",String.valueOf(index)};
 }
 String[] finish()throws IOException{
  check(canFinish);
  return new String[]{"action","finish"};
 }
 static final class Question {
  final String prompt;
  final List<String> choices;
  Question(JSONObject q)throws Exception{
   prompt=q.getString("prompt");
   JSONArray values=q.getJSONArray("options");
   check(!prompt.isEmpty()&&values.length()>=3&&values.length()<=4);
   choices=strings(values,values.length());
  }
  boolean valid(int index){return index>=0&&index<choices.size();}
 }
 /** Owned by a single StudyRoom and never serialized. A suspended draft grants no access. */
 static final class Draft {
  private Quiz attempt;
  private int first=-1,second=-1;
  private boolean frozen=true;
  void clear(){attempt=null;first=second=-1;frozen=true;}
  void suspend(){frozen=true;}
  void show(Quiz verified){
   if(verified==null||!verified.ready){clear();return;}
   if(!verified.sameAttempt(attempt))clear();
   attempt=verified;frozen=false;
  }
  void choose(int question,int choice){
   if(frozen||question<0||question>1||!attempt.questions.get(question).valid(choice))return;
   if(question==0)first=choice;else second=choice;
  }
  int choice(int question){return frozen?-1:question==0?first:second;}
 }
 static final class Quiz {
  final String id,stage;
  final int round,firstScore,score;
  final long opens,closes;
  final boolean ready;
  final List<Question> questions;
  final List<String> receipts;
  Quiz(JSONObject test,long now)throws Exception{
   id=test.getString("id");
   check(UUID.fromString(id).toString().equals(id));
   stage=test.getString("stage");
   round=test.getInt("round");
   opens=test.getLong("opens");closes=test.getLong("closes");
   ready="ready".equals(stage);
   boolean waiting="waiting".equals(stage),done="complete".equals(stage),missed="missed".equals(stage);
   check(ready||waiting||done||missed);
   check(round==1||round==2);
   if(round==1&&ready){
    check(opens==0&&closes==0&&!test.has("firstScore"));
    firstScore=-1;
   }else{
    firstScore=test.getInt("firstScore");
    check(firstScore>=0&&firstScore<=2&&opens>0&&closes>opens&&closes<253402300800L);
    check(waiting?round==1&&now<opens:round==2&&now>=opens&&(done||(missed?now>=closes:now<closes)));
   }
   JSONArray items=test.getJSONArray("questions");
   check(items.length()==(missed?0:2));
   List<Question> qs=new ArrayList<>();
   for(int i=0;i<items.length();i++)qs.add(new Question(items.getJSONObject(i)));
   questions=Collections.unmodifiableList(qs);
   List<String> details=new ArrayList<>();
   if(waiting||done){
    JSONObject result=test.getJSONObject("result");
    JSONArray answers=result.getJSONArray("answers"),keys=result.getJSONArray("correct");
    List<String> why=strings(result.getJSONArray("why"),2);
    check(answers.length()==2&&keys.length()==2);
    int count=0;
    for(int i=0;i<2;i++){
     int a=answers.getInt(i),key=keys.getInt(i);
     Question q=questions.get(i);
     check(q.valid(a)&&q.valid(key));
     if(a==key)count++;
     details.add("我的选择 · "+q.choices.get(a)+"\n正确选项 · "+q.choices.get(key)+"\n"+why.get(i));
    }
    score=result.getInt("score");
    check(count==score&&(!waiting||score==firstScore));
   }else{
    check(!test.has("result"));score=-1;
   }
   receipts=Collections.unmodifiableList(details);
  }
  String[] answer(int a,int b)throws IOException{
   check(ready&&questions.get(0).valid(a)&&questions.get(1).valid(b));
   return new String[]{"action","answer","id",id,"round",String.valueOf(round),"a",String.valueOf(a),"b",String.valueOf(b)};
  }
  boolean sameAttempt(Quiz previous){
   if(previous==null||!ready||!previous.ready||round!=previous.round||!id.equals(previous.id))return false;
   for(int i=0;i<2;i++){
    Question a=questions.get(i),b=previous.questions.get(i);
    if(!a.prompt.equals(b.prompt)||!a.choices.equals(b.choices))return false;
   }
   return true;
  }
 }
}

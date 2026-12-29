package app.campusmind.mobile.check;

import android.app.Activity;
import android.widget.EditText;
import android.view.View;
import org.json.JSONArray;
import org.json.JSONObject;
import java.lang.reflect.*;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.Function;

/** Offline instrumentation of production Android controls. Fixtures live in the test APK only. */
final class LessonCheck {
 private final Activity host;
 private final Function<String,View> find;
 private final JSONObject fixture;
 private final Class<?> panelClass;
 private final Class<?> apiClass;
 private Object panel, lesson;
 private JSONObject current;
 private JSONObject supplementPair;

 LessonCheck(Activity host,Function<String,View> find,JSONObject fixture)throws Exception{
  this.host=host;this.find=find;this.fixture=fixture;
  ClassLoader loader=host.getClass().getClassLoader();
  panelClass=loader.loadClass("app.campusmind.mobile.HelpPage$LessonPanel");
  apiClass=loader.loadClass("app.campusmind.mobile.Api");
 }
 private static void require(boolean ok){if(!ok)throw new AssertionError();}
 private static Field field(Object target,String name)throws Exception{
  Field f=target.getClass().getDeclaredField(name);f.setAccessible(true);return f;
 }
 private static Object invoke(Object target,String name,Class<?>[] types,Object... args)throws Exception{
  Method m=target.getClass().getDeclaredMethod(name,types);
  m.setAccessible(true);return m.invoke(target,args);
 }
 private void tap(String name){View v=find.apply(name);require(v!=null&&v.performClick());}
 private long revision()throws Exception{return (Long)invoke(lesson,"revision",new Class<?>[0]);}
 private void render()throws Exception{invoke(panel,"render",new Class<?>[0]);}
 private void answer(Integer choice){
  try{
   JSONObject data=choice==null?current.getJSONObject("issue"):
     current.getJSONObject("answers").getJSONObject(choice.toString());
   require((Boolean)invoke(lesson,"accept",new Class<?>[]{long.class,Integer.class,JSONObject.class},
     revision(),choice,data));
   render();
  }catch(Exception e){throw new AssertionError(e);}
 }
 private void analyze(boolean once,JSONObject response){
  try{
   require((Boolean)invoke(lesson,"begin",new Class<?>[]{boolean.class},once));
   require((Boolean)invoke(lesson,"suggest",new Class<?>[]{long.class,JSONObject.class,boolean.class},
      revision(),response,once));
   render();
  }catch(Exception e){throw new AssertionError(e);}
 }
 private void setup()throws Exception{
  invoke(host,"page",new Class<?>[]{String.class},"练习界面核验");
  Constructor<?> ctor=panelClass.getDeclaredConstructor(host.getClass(),BooleanSupplier.class,Consumer.class,Runnable.class);
  ctor.setAccessible(true);
  panel=ctor.newInstance(host,(BooleanSupplier)()->true,(Consumer<Integer>)this::answer,(Runnable)()->analyze(true,supplementPair));
  lesson=field(panel,"state").get(panel);
 }
 private void testPath(String mode,String route,int n)throws Exception{
  String[] keys={"boundary","containment","travel","and","or"};
  String[] titles={"时间首尾相接","时段包含关系","转场是否来得及","同时满足","至少一项"};
  String key=keys[n];
  current=fixture.getJSONObject(key);
  invoke(panel,"reset",new Class<?>[0]);
  boolean manual=route.equals("manual"),reject=route.equals("reject");
  { // A local abstention must still expose manual selection.
   String from=manual?"unclear":reject?(n<3?"or":"containment"):key;
   JSONObject pair=fixture.getJSONObject(from).getJSONObject(mode);
   String cloud="这次允许云端补充";
   require(find.apply(cloud)==null);
   analyze(false,fixture.getJSONObject(from).getJSONObject("local"));
   require(find.apply(cloud)!=null);
   if(mode.equals("outage")){
    supplementPair=pair;
    tap(cloud);
    require(find.apply(cloud)==null);
   }
   if(!manual){
    JSONArray candidates=pair.getJSONArray("candidates");
    for(int i=0;i<candidates.length();i++){
     JSONObject candidate=candidates.getJSONObject(i);
     if(from.equals(candidate.getString("key"))){
      tap(candidate.getString("label")+"\n“"+candidate.getString("evidence")+"”");
      break;
     }
    }
    require(from.equals(field(lesson,"key").get(lesson)));
    if(reject)tap("改选其他疑点");
   }else require(find.apply(pair.getString("question"))!=null);
  }
  if(manual||reject){
   tap("还没想清楚");
   tap("改选其他疑点");
   if(n>=3)tap("文献检索式");
   tap(titles[n]);
  }
  require(key.equals(field(lesson,"key").get(lesson)));
  tap("练一题 · "+titles[n]);
  JSONObject issue=current.getJSONObject("issue"),grade=current.getJSONObject("answers").getJSONObject("0");
  JSONArray options=issue.getJSONArray("options");
  require(find.apply(issue.getString("prompt"))!=null);
  int correct=grade.getInt("answer"),choice=reject?(correct+1)%3:correct;
  for(int j=0;j<3;j++)require(find.apply(options.getString(j))!=null);
  grade=current.getJSONObject("answers").getJSONObject(String.valueOf(choice));
  tap(options.getString(choice));
  require(find.apply("你的选择 · "+options.getString(choice))!=null);
  require(find.apply((choice==correct?"答对了":"再想想")+" · "+options.getString(correct)+"\n"+grade.getString("why"))!=null);
 }
 void paths(){
  try{
   setup();
   for(String mode:new String[]{"local","outage"})for(String route:new String[]{"manual","accept","reject"})
    for(int i=0;i<5;i++)testPath(mode,route,i);
   invoke(panel,"close",new Class<?>[0]);
   require(field(lesson,"exercise").get(lesson)==null&&field(lesson,"contrast").get(lesson)==null);
  }catch(Exception e){throw new AssertionError(e);}
 }
 private void identity(String role,String id)throws Exception{
  Constructor<?> ctor=apiClass.getDeclaredConstructor(String.class);ctor.setAccessible(true);
  field(host,"api").set(host,ctor.newInstance("http://127.0.0.1:1"));
  field(host,"state").set(host,new JSONObject().put("events",new JSONArray()));
  field(host,"me").set(host,new JSONObject().put("role",role).put("user",id).put("effective",id));
  field(host,"tab").setInt(host,2);
  invoke(host,"home",new Class<?>[]{boolean.class},false);
 }
 void accounts(){
  try{
   for(String role:new String[]{"gate","club","system","auditor","admin"}){
    identity(role,"fixture");
    require(find.apply("小知")!=null&&find.apply("哪一步没想通？")==null);
    require(find.apply("工作简报 · 只查询本账号可见的汇总，不代办业务。")!=null);
    require((find.apply("核验")!=null)==role.equals("gate"));
   }
   identity("unsupported","fixture");
   require(find.apply("小知")==null);
   identity("student","one");
   String hint="问活动、地点或个人日程";
   EditText original=(EditText)find.apply(hint);
   original.setText("临时问题");
   String thread=(String)field(host,"thread").get(host);
   Object origin=field(host,"api").get(host);
   int draft=field(host,"draftVersion").getInt(host);
   field(host,"detail").setBoolean(host,true);
   invoke(host,"page",new Class<?>[]{String.class},"临时页面");
   for(String view:new String[]{"chatInput","chatScroll","chatList"})require(field(host,view).get(host)==null);
   invoke(host,"onBackPressed",new Class<?>[0]);
   require("临时问题".contentEquals(((EditText)find.apply(hint)).getText()));
   EditText restored=(EditText)find.apply(hint);
   restored.setText("刚刚修改");
   restored.setText("临时问题");
   Class<?> turnType=host.getClass().getClassLoader().loadClass("app.campusmind.mobile.ChatTurn");
   Constructor<?> make=turnType.getDeclaredConstructor(JSONObject.class,String.class,String.class,String.class);
   make.setAccessible(true);
   // Leave a second request at revision zero undelivered until a new account opens.
   Object pending=make.newInstance(field(host,"me").get(host),thread,"0","旧问题");
   JSONObject stale=new JSONObject().put("seq",1).put("reply","迟到的首条回复")
     .put("request_id",field(pending,"id").get(pending)).put("question","旧问题");
   Object turn=make.newInstance(field(host,"me").get(host),thread,"0","临时问题");
   Object chatUi=field(host,"chatUi").get(host);
   require(chatUi!=null);
   Class<?>[] types={apiClass,turnType,int.class,JSONObject.class};
   JSONObject answer=new JSONObject().put("seq",1).put("reply","已收到")
     .put("request_id",field(turn,"id").get(turn)).put("question","临时问题");
   invoke(chatUi,"receiveChat",types,origin,turn,draft,answer);
   require(find.apply("小知 · 已收到")!=null&&"临时问题".contentEquals(restored.getText()));
   invoke(chatUi,"receiveChat",types,origin,turn,draft,answer);
   require(((java.util.List<?>)field(host,"conversation").get(host)).size()==2);
   restored.setText("离页前的问题");
   int awayDraft=field(host,"draftVersion").getInt(host);
   Object second=make.newInstance(field(host,"me").get(host),thread,"1","离页前的问题");
   JSONObject late=new JSONObject().put("seq",2).put("reply","离页后收到")
     .put("request_id",field(second,"id").get(second)).put("question","离页前的问题");
   field(host,"detail").setBoolean(host,true);
   invoke(host,"page",new Class<?>[]{String.class},"临时页面");
   invoke(chatUi,"receiveChat",types,origin,second,awayDraft,late);
   require("离页前的问题".contentEquals(restored.getText())&&field(host,"unreadReply").getBoolean(host));
   invoke(host,"onBackPressed",new Class<?>[0]);
   require(find.apply("小知 · 离页后收到")!=null&&((EditText)find.apply(hint)).length()==0);
   ((EditText)find.apply(hint)).setText("账号一的草稿");
   invoke(host,"login",new Class<?>[]{boolean.class},false);
   identity("student","two");
   EditText next=(EditText)find.apply(hint);
   require(next.length()==0&&"".equals(field(host,"chatDraft").get(host)));
   next.setText("第二个账号的问题");
   invoke(chatUi,"receiveChat",types,origin,pending,draft,stale);
   invoke(chatUi,"receiveChat",types,field(host,"api").get(host),pending,draft,stale);
   require(find.apply("小知 · 迟到的首条回复")==null&&"第二个账号的问题".contentEquals(next.getText()));
   require(((java.util.List<?>)field(host,"conversation").get(host)).isEmpty());
   require(!field(host,"unreadReply").getBoolean(host)&&"0".equals(field(host,"revision").get(host)));
   String active=(String)field(host,"thread").get(host);
   for(String[] other:new String[][]{{"one","student"},{"two","club"}}){
    JSONObject old=new JSONObject().put("user",other[0]).put("effective",other[0]).put("role",other[1]);
    Object lateTurn=make.newInstance(old,active,"0","第二个账号的问题");
    JSONObject lateData=new JSONObject().put("seq",1).put("question","第二个账号的问题")
      .put("request_id",field(lateTurn,"id").get(lateTurn)).put("reply","不相关的回复");
    invoke(chatUi,"receiveChat",types,field(host,"api").get(host),lateTurn,field(host,"draftVersion").getInt(host),lateData);
    require(find.apply("小知 · 不相关的回复")==null&&"第二个账号的问题".contentEquals(next.getText()));
    require(((java.util.List<?>)field(host,"conversation").get(host)).isEmpty());
    require(!field(host,"unreadReply").getBoolean(host)&&"0".equals(field(host,"revision").get(host)));
    require(field(host,"chatOffset").getInt(host)==0);
   }
   next.setText("");
   invoke(chatUi,"receiveChat",types,origin,turn,draft,answer);
   require(find.apply("小知 · 已收到")==null&&find.apply("小知 · 离页后收到")==null);
   original.setText("上个账号迟到的编辑");
   restored.setText("恢复的旧输入框再次编辑");
   require(((EditText)find.apply(hint)).length()==0&&"".equals(field(host,"chatDraft").get(host)));
   require(!thread.equals(field(host,"thread").get(host))&&field(host,"chatOffset").getInt(host)==0);
   invoke(host,"login",new Class<?>[]{boolean.class},false);
  }catch(Exception e){throw new AssertionError(e);}
 }
}

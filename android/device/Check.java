package app.campusmind.mobile.check;

import android.app.*;
import android.content.Intent;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.util.concurrent.atomic.AtomicReference;
import org.json.*;

/** Offline instrumentation. No account input, service access or stored screenshots. */
public final class Check extends Instrumentation {
 private Activity activity;
 private static int assertion;
 private static void expect(boolean value){if(!value)throw new AssertionError("assertion="+(++assertion)); assertion++;}
 private static View find(View view,String label){
  if(view instanceof TextView){
   TextView t=(TextView)view;
   if(label.contentEquals(t.getText())||label.equals(t.getHint()==null?null:t.getHint().toString()))return t;
  }
  if(view instanceof ViewGroup){
   ViewGroup row=(ViewGroup)view;
   for(int i=0;i<row.getChildCount();i++){
    View child=find(row.getChildAt(i),label);
    if(child!=null)return child;
   }
  }
  return null;
 }
 private View item(String label){return find(activity.getWindow().getDecorView(),label);}
 private void ui(Runnable check){
  AtomicReference<Throwable> error=new AtomicReference<>();
  runOnMainSync(()->{try{check.run();}catch(Throwable e){error.set(e);}});
  if(error.get()!=null)throw new AssertionError(error.get());
  waitForIdleSync();
 }
 // Instrument the actual card with in-memory fixture data and no session or socket.
 private void card(){
  try{
   Class<?> main=activity.getClass();
   ClassLoader cl=main.getClassLoader();
   String pkg=main.getPackage().getName()+".";
   Class<?> service=cl.loadClass(pkg+"PlanApi"),snapshot=cl.loadClass(pkg+"PlanApi$Snapshot"),today=cl.loadClass(pkg+"Today");
   JSONObject event=new JSONObject().put("id",1).put("title","模拟影像课").put("place","体育馆")
    .put("revision",1).put("starts",5000).put("ends",6000).put("public_catalog",1).put("phase","live");
   JSONObject plan=new JSONObject().put("revision",2).put("eligible",true).put("gap",15)
    .put("saved",new JSONArray().put(event)).put("avoidSteps",true).put("reviewedAt",1000)
    .put("liveVersions",new JSONObject().put("1",1))
    .put("risks",new JSONObject().put("1",new JSONArray().put("跨馆路线待核实")));
   JSONObject state=new JSONObject().put("events",new JSONArray().put(event)).put("mine",new JSONArray()).put("updated",1000000);
   java.lang.reflect.Constructor<?> snap=snapshot.getDeclaredConstructor(service,JSONObject.class,JSONObject.class);
   java.lang.reflect.Constructor<?> view=today.getDeclaredConstructor(snapshot);
   snap.setAccessible(true);view.setAccessible(true);
   java.lang.reflect.Field value=main.getDeclaredField("today");
   value.setAccessible(true);
   value.set(activity,view.newInstance(snap.newInstance(null,plan,state)));
   java.lang.reflect.Constructor<?> client=cl.loadClass(pkg+"Api").getDeclaredConstructor(String.class);
   client.setAccessible(true);
   field(activity,"api").set(activity,client.newInstance("http://127.0.0.1:1"));
   field(activity,"state").set(activity,state);
   field(activity,"me").set(activity,new JSONObject().put("user","fixture").put("effective","fixture").put("role","student"));
   field(activity,"foreground").setBoolean(activity,false);
   invoke(activity,"home",new Class<?>[]{boolean.class},false);
   field(activity,"foreground").setBoolean(activity,true);
   expect(item("计划需要核对")!=null&&item("检查我的计划")!=null);
   expect(item("跨馆路线待核实")!=null&&!item("我的计划").isShown());
   expect(item("票夹与签到")!=null&&item("重新同步")!=null&&!item("学习求助与进展").isShown());
   TextView info=(TextView)field(activity,"detailsText").get(activity);
   expect(info.getText().toString().contains("模拟影像课")&&info.getText().toString().contains("仅计划 · 未报名"));
   expect(item("确认参加")==null&&item("确认移除")==null);
  }catch(Exception failure){throw new AssertionError(failure);}
 }
 private boolean requireIme;
 private int expectedWidth;
 private float expectedScale;
 private EditText shared;
 private volatile boolean imeVisible;
 private Object page;
 private static java.lang.reflect.Field field(Object target,String name)throws Exception{
  java.lang.reflect.Field f=target.getClass().getDeclaredField(name);f.setAccessible(true);return f;
 }
 private void updateCard() throws Exception{
  invoke(field(activity,"todayUi").get(activity),"updateCard",new Class<?>[0]);
 }
 private static Object invoke(Object target,String name,Class<?>[] types,Object... parameters)throws Exception{
  java.lang.reflect.Method m=target.getClass().getDeclaredMethod(name,types);
  m.setAccessible(true);return m.invoke(target,parameters);
 }
 private void waitForLayout(String label){
  long deadline=SystemClock.uptimeMillis()+("重试".equals(label)?25000:5000);
  boolean[] ready={false};
  do{
   ui(()->{
    View v=item(label);
    ready[0]=v!=null&&v.getHeight()>0&&v.getWidth()>0&&!v.isLayoutRequested()&&activity.hasWindowFocus();
   });
   if(ready[0])return;
   SystemClock.sleep(40);
  }while(SystemClock.uptimeMillis()<deadline);
  throw new AssertionError();
 }
 private void bounds(String label){
  TextView button=(TextView)item(label);
  int minimum=Math.round(48*activity.getResources().getDisplayMetrics().density);
  expect(button.isShown()&&button.getWidth()>=minimum&&button.getHeight()>=minimum);
  expect(button.getWidth()<=activity.getWindow().getDecorView().getWidth());
  android.text.Layout lines=button.getLayout();
  expect(lines!=null&&lines.getLineEnd(lines.getLineCount()-1)==button.length());
  int room=button.getHeight()-button.getCompoundPaddingTop()-button.getCompoundPaddingBottom();
  expect(lines.getLineBottom(lines.getLineCount()-1)<=room);
  for(int i=0;i<lines.getLineCount();i++){
   expect(lines.getEllipsisCount(i)==0);
   expect(lines.getLineLeft(i)>=-1&&lines.getLineRight(i)<=lines.getWidth()+1);
  }
  button.requestRectangleOnScreen(new android.graphics.Rect(0,0,button.getWidth(),button.getHeight()),true);
  android.graphics.Rect visible=new android.graphics.Rect();
  expect(button.getLocalVisibleRect(visible)&&visible.height()==button.getHeight()&&visible.width()==button.getWidth());
 }
 private void checkFocus(){
  try{
   View first=item("检查我的计划");
   android.graphics.Rect visible=new android.graphics.Rect();
   expect(first.getLocalVisibleRect(visible)&&visible.height()==first.getHeight());
   bounds("检查我的计划");bounds("展开详情与更多服务");
   View primary=item("检查我的计划");
   expect(primary.requestFocusFromTouch());
   field(activity,"awaitingPeer").setInt(activity,1);
   updateCard();
   expect(primary.hasFocus()&&primary==item("核对预约")&&primary.performClick());
   expect(field(activity,"peers").get(activity)==null);
   expect(!field(activity,"confirmChangedAction").getBoolean(activity));
   field(activity,"awaitingPeer").setInt(activity,0);
   updateCard();
   View button=item("展开详情与更多服务");
   expect(button.requestFocusFromTouch()&&button.performClick());
   expect(item("我的计划").isShown());
   updateCard();
   expect(button.hasFocus()&&button==item("收起详情与更多服务"));
   expect(item("我的计划").isShown());
  }catch(Exception e){throw new AssertionError(e);}
 }
 private void activate(){
  try{
   Object before=field(activity,"today").get(activity);
   Object prior=field(activity,"state").get(activity);
   int priorTab=field(activity,"tab").getInt(activity);
   JSONObject empty=new JSONObject().put("events",new JSONArray()).put("mine",new JSONArray()).put("updated",1000000);
   JSONObject saved=new JSONObject().put("revision",0).put("eligible",true).put("saved",new JSONArray());
   Class<?> snapshot=field(before,"snapshot").get(before).getClass();
   java.lang.reflect.Constructor<?> create=snapshot.getDeclaredConstructors()[0];
   java.lang.reflect.Constructor<?> model=before.getClass().getDeclaredConstructor(snapshot);
   create.setAccessible(true);model.setAccessible(true);
   field(activity,"state").set(activity,empty);
   field(activity,"today").set(activity,model.newInstance(create.newInstance(null,saved,empty)));
   View action=item("检查我的计划");
   expect(action.requestFocusFromTouch());
   updateCard();
   expect(action.hasFocus()&&action==item("发现活动"));
   expect(action.performClick()&&field(activity,"tab").getInt(activity)==0);
   expect(action.performClick()&&field(activity,"tab").getInt(activity)==1);
   field(activity,"tab").setInt(activity,priorTab);
   field(activity,"state").set(activity,prior);
   field(activity,"today").set(activity,before);
   field(activity,"foreground").setBoolean(activity,false);
   invoke(activity,"home",new Class<?>[]{boolean.class},false);
   field(activity,"foreground").setBoolean(activity,true);
  }catch(Exception e){throw new AssertionError(e);}
 }
 private void sharing(){
  try{
   bounds("我的计划");bounds("票夹与签到");bounds("学习求助与进展");
   Intent text=new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,"两节课");
   text.setClipData(android.content.ClipData.newPlainText("text","两节课"));
   Class<?>[] args={Intent.class};
   expect("两节课".equals(invoke(activity,"plainShare",args,text)));
   expect(invoke(activity,"plainShare",args,new Intent(text).setType("image/png"))==null);
   expect(invoke(activity,"plainShare",args,new Intent(text).putExtra(Intent.EXTRA_STREAM,"stream"))==null);
   expect(invoke(activity,"plainShare",args,new Intent(text).addFlags(Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY))==null);
   Intent mixed=new Intent(text);mixed.setClipData(android.content.ClipData.newPlainText("fixture","另一段文字"));
   expect(invoke(activity,"plainShare",args,mixed)==null);
   field(activity,"tab").setInt(activity,1);
   invoke(activity,"onNewIntent",args,text);
   expect(field(activity,"incoming").get(activity)==null);
   field(activity,"tab").setInt(activity,0);
   invoke(activity,"onNewIntent",args,text);
   AlertDialog prompt=(AlertDialog)field(activity,"incomingDialog").get(activity);
   expect(prompt!=null&&prompt.isShowing()&&activity.getIntent().getExtras()==null);
   expect(field(activity,"help").get(activity)==null);
   expect(prompt.getButton(AlertDialog.BUTTON_NEGATIVE).performClick());
  }catch(Exception e){throw new AssertionError(e);}
 }
 // The progress read is deliberately not run. This test uses an in-memory exercise only.
 private void editor(){
  try{
   expect(field(activity,"incoming").get(activity)==null);
   Class<?> host=activity.getClass(),type=host.getClassLoader().loadClass(host.getPackage().getName()+".HelpPage");
   java.lang.reflect.Constructor<?> ctor=type.getDeclaredConstructors()[0];ctor.setAccessible(true);
   java.util.concurrent.Executor noTransport=job->{};
   Runnable noop=()->{};
   java.util.function.IntConsumer event=id->{};
   field(activity,"detail").setBoolean(activity,true);
   page=ctor.newInstance(activity,field(activity,"api").get(activity),"fixture",noTransport,noop,noop,event,noop);
   field(activity,"help").set(activity,page);
   invoke(page,"reviewShared",new Class<?>[]{String.class},"第一步");
   shared=(EditText)field(page,"text").get(page);
   expect(!shared.isSaveEnabled()&&"第一步".contentEquals(shared.getText()));
   invoke(page,"reviewShared",new Class<?>[]{String.class},"不能覆盖");
   invoke(activity,"onNewIntent",new Class<?>[]{Intent.class},
     new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,"另一份草稿"));
   expect(field(activity,"incoming").get(activity)==null&&"第一步".contentEquals(shared.getText()));
   Object capture=field(page,"capture").get(page);
   invoke(page,"pause",new Class<?>[0]);
   invoke(capture,"onActivityPaused",new Class<?>[]{Activity.class},activity);
   Object requests=field(capture,"requests").get(capture);
   int code=(Integer)invoke(requests,"start",new Class<?>[0]);
   field(capture,"waiting").setInt(capture,field(capture,"SPEAK").getInt(null));
   Intent result=new Intent().putStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS,
     new java.util.ArrayList<>(java.util.Collections.singletonList("第二步")));
   expect((Boolean)invoke(capture,"result",new Class<?>[]{int.class,int.class,Intent.class},code,Activity.RESULT_OK,result));
   expect("第一步".contentEquals(shared.getText()));
   invoke(capture,"onActivityResumed",new Class<?>[]{Activity.class},activity);
   invoke(page,"resume",new Class<?>[0]);
   expect("第一步".contentEquals(shared.getText()));
   invoke(capture,"verified",new Class<?>[0]);
   invoke(capture,"verified",new Class<?>[0]);
   expect("第一步第二步".contentEquals(shared.getText()));
   shared.setText("更正后");shared.setSelection(shared.length());
   invoke(capture,"onActivityPaused",new Class<?>[]{Activity.class},activity);
   invoke(capture,"verified",new Class<?>[0]);
   invoke(capture,"onActivityPaused",new Class<?>[]{Activity.class},activity);
   invoke(capture,"onActivityResumed",new Class<?>[]{Activity.class},activity);
   expect(!field(capture,"ready").getBoolean(capture)&&!field(capture,"verified").getBoolean(capture));
   expect("更正后".contentEquals(shared.getText()));
  }catch(Exception e){throw new AssertionError(e);}
 }
 private static boolean validLayout(boolean strict,boolean modern,boolean keyboard,int width,float scale){
  return !strict||modern&&keyboard&&(width==320||width==390)&&scale==2.0f;
 }
 private void keyboard(Bundle out){
  expect(validLayout(false,false,false,0,0));
  expect(!validLayout(true,true,false,320,2f));
  expect(!validLayout(true,false,true,320,2f));
  expect(!validLayout(true,true,true,0,0));
  ui(()->{
   bounds("拍照");bounds("选图");bounds("语音");bounds("先在站内分析");
   shared.requestRectangleOnScreen(new android.graphics.Rect(0,0,shared.getWidth(),shared.getHeight()),true);
   expect(shared.isFocused());
   activity.getSystemService(android.view.inputmethod.InputMethodManager.class)
    .showSoftInput(shared,android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
  });
  boolean modern=Build.VERSION.SDK_INT>=30;
  for(int i=0;modern&&i<45&&!imeVisible;i++){
   SystemClock.sleep(100);
   ui(()->{
    if(Build.VERSION.SDK_INT>=30&&shared.getRootWindowInsets()!=null)
     imeVisible=shared.getRootWindowInsets().isVisible(WindowInsets.Type.ime());
   });
  }
  if(imeVisible)SystemClock.sleep(400);
  ui(()->{
   if(Build.VERSION.SDK_INT>=30)imeVisible=shared.getRootWindowInsets()!=null&&
      shared.getRootWindowInsets().isVisible(WindowInsets.Type.ime());
   expect(validLayout(requireIme,modern,imeVisible,expectedWidth,expectedScale));
   expect(shared.isFocused());
   int cursor=shared.getSelectionEnd();
   android.text.Layout lines=shared.getLayout();
   int line=lines.getLineForOffset(cursor);
   int top=lines.getLineTop(line)+shared.getTotalPaddingTop();
   int bottom=lines.getLineBottom(line)+shared.getTotalPaddingTop();
   int x=(int)lines.getPrimaryHorizontal(cursor)+shared.getTotalPaddingLeft();
   android.graphics.Rect caret=new android.graphics.Rect(x,top,x+1,bottom);
   android.graphics.Rect visible=new android.graphics.Rect();
   expect(shared.getLocalVisibleRect(visible)&&visible.contains(caret));
   android.content.res.Configuration config=activity.getResources().getConfiguration();
   expect(expectedWidth==0||config.screenWidthDp==expectedWidth);
   expect(expectedScale==0||config.fontScale==expectedScale);
   out.putString("layout","widthDp="+config.screenWidthDp+" fontScale="+config.fontScale+
     " ime="+(modern?String.valueOf(imeVisible):"unverified"));
   activity.getSystemService(android.view.inputmethod.InputMethodManager.class)
    .hideSoftInputFromWindow(shared.getWindowToken(),0);
   try{
    invoke(activity,"login",new Class<?>[]{boolean.class},false);
    expect(shared.length()==0&&field(activity,"help").get(activity)==null);
   }catch(Exception e){throw new AssertionError(e);}
  });
 }
 @Override public void onCreate(Bundle params){
  super.onCreate(params);
  if(params!=null){
   requireIme="yes".equals(params.getString("requireIme"));
   expectedWidth=Integer.parseInt(params.getString("width","0"));
   expectedScale=Float.parseFloat(params.getString("scale","0"));
  }
  start();
 }
 private void reviewForm(){
  expect(item("知行校园 · 线上评审")!=null&&item("账号") instanceof EditText);
  expect(item("密码") instanceof EditText&&!item("密码").isSaveEnabled());
  expect(item("登录") instanceof Button&&item("登录").isEnabled());
  for(String label:new String[]{"连接校园","更换校园","检查连接","本机调试连接","注册新账号"})
   expect(item(label)==null);
 }
 private void reviewSignIn(){
  waitForLayout("登录");
  ui(()->{
   reviewForm();
   bounds("登录");
   expect((activity.getWindow().getAttributes().flags&WindowManager.LayoutParams.FLAG_SECURE)!=0);
   expect(item("登录").performClick()&&item("请填写体验账号和密码。")!=null);
   expect(activity.getPreferences(0).edit().putString("pairedSite","http://127.0.0.1:1").commit());
   try{invoke(activity,"login",new Class<?>[]{boolean.class},false);}
   catch(Exception e){throw new AssertionError(e);}
   reviewForm();
   ((EditText)item("账号")).setText("fixture");
   ((EditText)item("密码")).setText("synthetic");
   expect(item("登录").performClick()&&!item("登录").isEnabled());
  });
  waitForLayout("重试");
  ui(()->{
   expect(item("账号").isEnabled()&&"fixture".contentEquals(((EditText)item("账号")).getText()));
   expect(item("密码").isEnabled()&&item("重试").isEnabled());
   expect(item("网络连接失败，请检查网络后重试。")!=null||
     item("评审服务暂时不可用，请稍后重试。")!=null);
   expect(item("重试").performClick()&&!item("重试").isEnabled());
  });
  waitForLayout("重试");
  ui(()->expect(item("重试").isEnabled()&&item("连接校园")==null));
 }
 private void reviewTask(){
  try{
   JSONObject event=new JSONObject().put("id",3).put("revision",2).put("title","模拟换场")
     .put("phase","live").put("starts",2000).put("ends",3000).put("place","讲堂群");
   JSONObject ticket=new JSONObject().put("ticket_id",9).put("event_id",3).put("state","booked").put("revision",2);
   JSONObject move=new JSONObject(event.toString()).put("event_id",3).put("notice",12).put("batch","fixture")
     .put("ticket_id",9);
   JSONObject data=new JSONObject().put("updated",1000000).put("events",new JSONArray().put(event))
     .put("mine",new JSONArray().put(ticket)).put("moveTasks",new JSONArray().put(move))
     .put("moveReceipts",new JSONArray());
   Class<?> api=activity.getClass().getClassLoader().loadClass("app.campusmind.mobile.Api");
   java.lang.reflect.Constructor<?> client=api.getDeclaredConstructor(String.class);
   client.setAccessible(true);
   field(activity,"api").set(activity,client.newInstance("https://review.example.org"));
   field(activity,"me").set(activity,new JSONObject().put("user","fixture").put("effective","fixture").put("role","student"));
   field(activity,"state").set(activity,data);
   field(activity,"foreground").setBoolean(activity,false);
   invoke(activity,"home",new Class<?>[]{boolean.class},false);
   expect(item("1 项日程待核对")!=null&&item("目前没有待确认事项")==null);
   expect(item("地点已调整 · 模拟换场")!=null);
   expect(item("改至示范讲堂 · 模拟换场")!=null);
   expect(item("改至讲堂群 · 模拟换场")==null);
   expect("核对新地点".contentEquals(((Button)field(activity,"copilotPendingAction").get(activity)).getText()));
   field(activity,"syncError").set(activity,"offline");
   updateCard();
   expect(item("待办有待核对")!=null&&item("目前没有待确认事项")==null);
   field(activity,"syncError").set(activity,"");
   field(activity,"awaitingPeer").setInt(activity,1);
   updateCard();
   expect(item("1 项日程待核对 · 1 项互助预约")!=null);
   data.put("moveTasks",new JSONArray());
   updateCard();
   expect(item("1 个互助预约待确认")!=null);
   ticket.put("state","offered").put("expires",1500).put("actionVersion",1).put("canConfirm",true);
   field(activity,"awaitingPeer").setInt(activity,0);
   updateCard();
   expect(item("1 项日程待核对")!=null&&item("核对候补席位")!=null);
   ticket.put("state","booked").put("expires",0);
   data.put("moveTasks",new JSONArray().put(move));
   field(activity,"tab").setInt(activity,3);
   invoke(activity,"home",new Class<?>[]{boolean.class},false);
   expect(item("场地已调整 · 待回执")!=null);
   expect(item("模拟换场   ›").performClick());
   expect(item("示范讲堂")!=null&&item("确认新地点").performClick());
   AlertDialog dialog=(AlertDialog)field(activity,"ticketConfirm").get(activity);
   expect(dialog.isShowing()&&"发送回执".contentEquals(dialog.getButton(AlertDialog.BUTTON_POSITIVE).getText()));
   dialog.dismiss();
   data.put("moveTasks",new JSONArray()).put("moveReceipts",new JSONArray().put(move.put("choice","ack")));
   invoke(activity,"home",new Class<?>[]{boolean.class},false);
   expect(item("换场已答复 · 确认新地点")!=null&&item("场地已调整 · 待回执")==null);
   expect(item("模拟换场   ›").performClick());
   expect(item("换场已答复 · 确认新地点")!=null&&item("确认新地点")==null);
   invoke(activity,"login",new Class<?>[]{boolean.class},false);
   reviewForm();
   expect(field(activity,"api").get(activity)==null&&field(activity,"me").get(activity)==null);
   expect(field(activity,"state").get(activity)==null&&field(activity,"card").get(activity)==null);
   expect(item("模拟换场   ›")==null&&item("换场已答复 · 确认新地点")==null);
   expect(((EditText)item("账号")).length()==0&&((EditText)item("密码")).length()==0);
  }catch(Exception e){throw new AssertionError(e);}
 }
 @Override public void onStart(){
  long started=SystemClock.elapsedRealtime();
  Bundle out=new Bundle();int result=Activity.RESULT_CANCELED;String stage="startup";
  try{
   String target=getTargetContext().getPackageName();
   Intent launch=new Intent().setClassName(target,"app.campusmind.mobile.Main")
    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TASK);
   activity=startActivitySync(launch);waitForIdleSync();
   if("app.campusmind.mobile.review".equals(target)){
    stage="review sign-in";
    reviewSignIn();
    stage="review venue task";
    ui(this::reviewTask);
    out.putString("status","PASS review login, isolated origin, offline retry, venue task");
    result=Activity.RESULT_OK;
    return;
   }
   stage="login";
   ui(()->{
    expect((activity.getWindow().getAttributes().flags&WindowManager.LayoutParams.FLAG_SECURE)!=0);
    expect(item("连接校园").performClick());
    expect(item("学校服务地址") instanceof EditText&&item("扫描校园连接码")!=null);
    expect(item("本机调试连接").performClick());
    EditText debug=(EditText)item("调试地址和端口");
    expect(debug.getVisibility()==View.VISIBLE);
    expect(item("模拟器 · 10.0.2.2").performClick());
    expect("http://10.0.2.2:18088".contentEquals(debug.getText()));
    expect("18088".contentEquals(debug.getText().subSequence(debug.getSelectionStart(),debug.getSelectionEnd())));
    debug.setText("http://127.0.0.1:65536");
    expect(item("连接调试服务").performClick());
    expect(debug.isEnabled()&&"http://127.0.0.1:65536".contentEquals(debug.getText()));
    expect(item("请使用数据线或模拟器地址，端口范围为 1–65535，不含路径。")!=null);
    expect(item("数据线 · 127.0.0.1").performClick());
    expect("http://127.0.0.1:18088".contentEquals(debug.getText()));
    expect(item("收起本机调试").performClick()&&debug.getVisibility()==View.GONE);
    expect(item("返回").performClick());
    expect(item("连接校园后输入账号") instanceof EditText&&item("连接校园后输入密码") instanceof EditText);
    expect(!item("连接校园后输入密码").isSaveEnabled());
    expect(item("连接校园后输入账号").isFocusable()&&item("连接校园后输入密码").isFocusable());
    ((EditText)item("连接校园后输入账号")).setText("synthetic");
    expect(item("注册新账号").performClick());
   });
   stage="registration";
   ui(()->{
    expect(item("创建校园账号")!=null&&item("连接校园后填写邀请码（可选）")!=null);
    expect(((EditText)item("连接校园后输入账号")).length()==0);
    expect(item("返回登录").performClick());
   });
   stage="return";
   ui(()->{
    expect(item("连接校园后填写邀请码（可选）")==null&&((EditText)item("连接校园后输入账号")).length()==0);
    expect(item("登录").performClick());
    expect(item("你好，欢迎回来")!=null);
   });
   stage="today card";
   ui(this::card);
   stage="cancel stale home read";
   ui(()->{
    try{
     int serial=field(activity,"readSerial").getInt(activity);
     field(activity,"reading").setBoolean(activity,true);
     invoke(activity,"stopReading",new Class<?>[0]);
     expect(!field(activity,"reading").getBoolean(activity)&&field(activity,"readSerial").getInt(activity)!=serial);
     card();
    }catch(Exception e){throw new AssertionError(e);}
   });
   stage="changed action and second tap";
   waitForLayout("检查我的计划");ui(this::activate);
   stage="home layout and focus";
   waitForLayout("展开详情与更多服务");ui(this::checkFocus);
   stage="text sharing";
   waitForLayout("学习求助与进展");ui(this::sharing);
   stage="draft and speech return";
   waitForLayout("学习求助与进展");ui(this::editor);
   stage="keyboard";
   waitForLayout("先在站内分析");keyboard(out);
   stage="lesson fixtures";
   JSONObject data;
   try(java.io.InputStream in=getContext().getAssets().open("lesson255.json")){
    java.io.ByteArrayOutputStream bytes=new java.io.ByteArrayOutputStream();
    byte[] buffer=new byte[4096];
    for(int n;(n=in.read(buffer))!=-1;)bytes.write(buffer,0,n);
    data=new JSONObject(bytes.toString("UTF-8"));
   }
   LessonCheck check=new LessonCheck(activity,this::item,data);
   stage="30 learning paths";
   ui(check::paths);
   stage="account changes and return";
   ui(check::accounts);
   out.putString("status","PASS login, registration, return, empty form, secure window, synthetic next card, 30 learning paths, account switch and return");
   result=Activity.RESULT_OK;
  }catch(Throwable t){out.putString("status","FAILED "+stage+" "+t.getClass().getSimpleName()+" "+String.valueOf(t.getMessage()));}
  finally{out.putLong("fixtureDurationMs",SystemClock.elapsedRealtime()-started);if(activity!=null)runOnMainSync(activity::finish);finish(result,out);}
 }
}

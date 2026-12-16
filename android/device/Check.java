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
 private static void expect(boolean value){if(!value)throw new AssertionError();}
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
   java.lang.reflect.Method page=main.getDeclaredMethod("page",String.class),render=main.getDeclaredMethod("nextCard");
   page.setAccessible(true);render.setAccessible(true);page.invoke(activity,"校园今天");render.invoke(activity);
   expect(item("下一场")!=null&&item("模拟影像课")!=null&&item("仅计划 · 未报名")!=null);
   expect(item("跨馆路线待核实")!=null&&item("我的计划")!=null&&item("票夹与签到")!=null&&item("重新同步")!=null);
   expect(item("确认参加")==null&&item("确认移除")==null);
  }catch(Exception failure){throw new AssertionError(failure);}
 }
 @Override public void onCreate(Bundle params){super.onCreate(params);start();}
 @Override public void onStart(){
  Bundle out=new Bundle();int result=Activity.RESULT_CANCELED;String stage="startup";
  try{
   Intent launch=new Intent().setClassName("app.campusmind.mobile","app.campusmind.mobile.Main")
    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TASK);
   activity=startActivitySync(launch);waitForIdleSync();
   stage="login";
   ui(()->{
    expect((activity.getWindow().getAttributes().flags&WindowManager.LayoutParams.FLAG_SECURE)!=0);
    expect(item("连接校园").performClick());
    expect(item("学校服务地址") instanceof EditText&&item("扫描校园连接码")!=null);
    expect(item("返回").performClick());
    expect(item("账号") instanceof EditText&&item("密码") instanceof EditText);
    expect(!item("密码").isSaveEnabled());
    ((EditText)item("账号")).setText("synthetic");
    expect(item("注册新账号").performClick());
   });
   stage="registration";
   ui(()->{
    expect(item("创建校园账号")!=null&&item("邀请码（可选）")!=null);
    expect(((EditText)item("账号")).length()==0);
    expect(item("返回登录").performClick());
   });
   stage="return";
   ui(()->{
    expect(item("邀请码（可选）")==null&&((EditText)item("账号")).length()==0);
    expect(item("登录").performClick());
    expect(item("你好，欢迎回来")!=null);
   });
   stage="today card";
   ui(this::card);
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
  }catch(Throwable t){out.putString("status","FAILED "+stage+" "+t.getClass().getSimpleName());}
  finally{if(activity!=null)runOnMainSync(activity::finish);finish(result,out);}
 }
}

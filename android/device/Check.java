package app.campusmind.mobile.check;

import android.app.*;
import android.content.Intent;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.util.concurrent.atomic.AtomicReference;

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
   out.putString("status","PASS login, registration, return, empty form, secure window");
   result=Activity.RESULT_OK;
  }catch(Throwable t){out.putString("status","FAILED "+stage+" "+t.getClass().getSimpleName());}
  finally{if(activity!=null)runOnMainSync(activity::finish);finish(result,out);}
 }
}

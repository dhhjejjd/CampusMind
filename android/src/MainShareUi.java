package app.campusmind.mobile;
import android.app.*;
import android.content.Intent;
import android.provider.CalendarContract;
import android.widget.*;
import android.os.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.view.*;
import android.text.InputType;
import java.util.*;
import java.util.concurrent.*;
import java.text.*;
import org.json.*;


final class MainShareUi {
 final Main m;
 MainShareUi(Main owner){this.m=owner;}
 void dropShare(){
  m.ticker.removeCallbacks(m.expireShare);
  if(m.incoming!=null)m.incoming.clear();
  m.incoming=null;
  if(m.incomingDialog!=null){m.incomingDialog.dismiss();m.incomingDialog=null;}
 }

 boolean acceptShare(Intent intent){
  if(intent==null||!Intent.ACTION_SEND.equals(intent.getAction()))return false;
  m.setIntent(new Intent(m,Main.class).setAction(Intent.ACTION_MAIN));
  if(!m.isStudent()){m.note("请先用学生账号登录，再从原应用重新分享。");return true;}
  if(m.incoming!=null||m.working||m.tab!=0||m.detail||m.help!=null||m.passPage!=null||m.inLibrary){
   m.note("先完成当前操作并返回首页，再重新分享。原有内容未改动。");return true;
  }
  String body=m.plainShare(intent);
  if(body==null){m.note("请缩短至 500 个字符内，部分表情占多个字符。仅支持纯文字。");return true;}
  m.incoming=new ShareDraft(m.api,m.me.optString("user"),SystemClock.elapsedRealtime(),body);
  m.ticker.postDelayed(m.expireShare,ShareDraft.TTL_MS);
  if(m.foreground)promptShare();
  return true;
 }

 void promptShare(){
  if(m.incoming==null||m.incomingDialog!=null||!m.foreground)return;
  if(!m.isStudent()||m.working||m.tab!=0||m.detail||!m.incoming.current(m.api,m.me.optString("user"),SystemClock.elapsedRealtime())){
   dropShare();m.note("分享已失效，请重新分享。");return;
  }
  ShareDraft request=m.incoming;
  m.incomingDialog=new AlertDialog.Builder(m).setTitle("核对分享的文字？")
   .setMessage("文字来自其他应用，来源未经核实。核对当前学生身份后，只填入学习求助草稿。请先删去个人信息，不会自动分析或发送。")
   .setNegativeButton("放弃",(d,w)->dropShare())
   .setPositiveButton("核对文字",(d,w)->verifyShare(request))
   .setOnCancelListener(d->dropShare()).create();
  m.incomingDialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  m.incomingDialog.show();
 }

 void verifyShare(ShareDraft request){
  if(request!=m.incoming)return;
  if(!m.foreground||!m.isStudent()||m.working||m.tab!=0||m.detail){dropShare();return;}
  Api origin=m.api;
  String uid=m.me.optString("user");
  if(!request.current(origin,uid,SystemClock.elapsedRealtime())){m.expireShare.run();return;}
  m.job(()->{
   try{request.verify(()->origin.get("/api/auth/me"));}
   catch(SecurityException denied){return ()->{
    if(request==m.incoming&&origin==m.api){m.login(false);m.note("身份已改变，请重新登录后分享。");}
   };}
   catch(Exception noConnection){return ()->{
    if(request==m.incoming){dropShare();m.note("无法核实当前账号，请联网后重新分享。");}
   };}
   return ()->{
    if(request!=m.incoming)return;
    String value=m.isStudent()?request.take(m.api,m.me.optString("user"),SystemClock.elapsedRealtime()):null;
    dropShare();
    if(value==null||!m.foreground||m.tab!=0||m.detail||m.help!=null){m.note("未导入这次分享，请重试。");return;}
    m.openHelp();
    if(m.help!=null)m.help.reviewShared(value);
   };
  });
 }

}

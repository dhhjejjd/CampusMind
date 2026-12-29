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


final class MainChatUi {
 final Main m;
 MainChatUi(Main owner){this.m=owner;}
 void closeChatApproval(){
  m.chatEpoch++;
  if(m.chatApproval!=null){m.chatApproval.dismiss();m.chatApproval=null;}
 }

 TextView chatLine(LinearLayout list,String line){
  TextView t=new TextView(m);t.setText(line);t.setTextColor(m.INK);t.setTextSize(16);
  t.setPadding(0,m.dp(8),0,m.dp(8));t.setLineSpacing(m.dp(3),1);
  list.addView(t);return t;
 }

 void receiveChat(Api origin,ChatTurn turn,int draft,JSONObject result){
  if(m.api!=origin||!turn.current(m.me,m.thread,m.revision))return;
  if(!turn.matches(result)){m.note("回复未能确认，请稍后再试。");return;}
  final ScrollView scroll=m.chatScroll;
  final LinearLayout list=m.chatList;
  if(m.draftVersion==draft&&turn.question.equals(Api.strip(m.chatDraft))){
   m.chatDraft="";
   if(scroll!=null&&m.chatInput!=null)m.chatInput.setText("");
  }
  String mine="我 · "+turn.question,response="小知 · "+result.optString("reply");
  m.revision=result.optString("seq");m.conversation.add(mine);m.conversation.add(response);
  if(scroll==null||list==null){m.unreadReply=true;return;}
  chatLine(list,mine);
  TextView latest=chatLine(list,response);
  latest.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  scroll.post(()->{if(m.chatScroll==scroll)scroll.smoothScrollTo(0,list.getTop()+latest.getTop());});
 }

 void chat(){
  if(!ChatTurn.supported(m.me))return;
  final Api origin=m.api;
  final String session=m.thread;
  final ScrollView scroll=(ScrollView)m.col.getParent();
  m.chatScroll=scroll;
  if(m.isStudent()){
   m.button("哪一步没想通？",m::openHelp);
   m.text("校园咨询 · 涉及报名请在活动详情中确认。",15,m.GRAY);
  }else m.text("工作简报 · 只查询本账号可见的汇总，不代办业务。",15,m.GRAY);
  LinearLayout list=new LinearLayout(m);list.setOrientation(LinearLayout.VERTICAL);m.col.addView(list);
  for(String line:m.conversation)chatLine(list,line);
  EditText input=m.field(ChatTurn.prompt(m.me.optString("role")),false);
  m.chatList=list;m.chatInput=input;
  input.setSingleLine(false);input.setMaxLines(4);input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
  input.setImeOptions(input.getImeOptions()|android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
  input.setText(m.chatDraft);input.setSelection(input.length());
  input.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence s,int i,int n,int a){}
   public void onTextChanged(CharSequence s,int i,int b,int n){
    if(m.api==origin&&session.equals(m.thread)&&m.chatScroll==scroll){m.draftVersion++;m.chatDraft=s.toString();}
   }
   public void afterTextChanged(android.text.Editable s){}
  });
  scroll.post(()->{
   if(m.chatScroll!=scroll)return;
   int offset=m.unreadReply&&list.getChildCount()>0?list.getTop()+list.getChildAt(list.getChildCount()-1).getTop():m.chatOffset;
   scroll.scrollTo(0,offset);m.unreadReply=false;
  });
  m.button("发送",()->{
   String q=Api.strip(input.getText().toString());if(q.isEmpty()||q.length()>600){m.note("问题限 1 至 600 字");return;}
   if(!m.foreground||m.api!=origin||!session.equals(m.thread)||m.chatScroll!=scroll||!ChatTurn.supported(m.me))return;
   final ChatTurn turn=new ChatTurn(m.me,session,m.revision,q);
   final int pageVersion=m.chatEpoch,draft=m.draftVersion;
   m.job(()->{
    String model=turn.provider(origin);
    if(model.isEmpty())return ()->m.note("当前服务暂不支持云端问答，已保留问题。");
    return ()->{
     if(pageVersion!=m.chatEpoch||m.draftVersion!=draft||!m.foreground||m.api!=origin||!turn.current(m.me,m.thread,m.revision)||!input.isAttachedToWindow()||!q.equals(Api.strip(m.chatDraft))){m.note("输入已变化，请重新发送。");return;}
     String context=m.isStudent()?"相关校园查询结果":"当前角色可见的工作汇总";
     AlertDialog approval=new AlertDialog.Builder(m).setTitle("确认发送给小知")
       .setMessage("以下问题、最近五轮对话与"+context+"将发送至 "+model+"，请勿提供敏感信息。\n\n"+q)
       .setNegativeButton("取消",null).setPositiveButton("同意发送",(d,w)->{
        if(pageVersion!=m.chatEpoch||m.draftVersion!=draft||!m.foreground||m.api!=origin||!turn.current(m.me,m.thread,m.revision)||!input.isAttachedToWindow()||!q.equals(Api.strip(m.chatDraft))){m.note("请重新确认当前问题。");return;}
        m.job(()->{
         JSONObject result=turn.send(origin,model,()->m.chatEpoch==pageVersion);
         return ()->receiveChat(origin,turn,draft,result);
        });
       }).create();
     approval.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
     m.chatApproval=approval;approval.setOnDismissListener(d->{if(m.chatApproval==approval)m.chatApproval=null;});
     approval.show();
    };
   });
  });
 }

}

package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.io.IOException;
import java.util.*;

/** Offline contract checks. No login, database, external API request or fixture writes. */
public final class JourneyIntentProbe {
    private static final String BASE="""
        {"intent":"filter","day":"keep","period":"keep","theme":"keep","avoid":"keep","gap":-1}
        """.strip();
    private static int checks;
    private static void verify(boolean passed) {
        if(!passed)throw new AssertionError("Case "+(checks+1)+" failed");
        checks++;
    }
    private static void reject(String response,int expected)throws Exception{
        try{JourneyIntent.parse(response);throw new AssertionError("Invalid result accepted");}
        catch(JourneyIntent.Rejected denied){verify(expected==denied.status);}
        catch(IOException invalid){verify(expected==502);}
    }
    private static void denied(String question,int expected)throws Exception{
        try{JourneyIntent.payload(question);throw new AssertionError("Invalid request accepted");}
        catch(JourneyIntent.Rejected invalid){verify(expected==invalid.status);}
    }
    private static String with(String key,String value){
        return BASE.replace("\""+key+"\":\"keep\"","\""+key+"\":\""+value+"\"");
    }
    public static void main(String[] args)throws Exception{
        String question="后天下午只想参加阅读活动，避开音乐，中间留30分钟";
        Map<String,Object> payload=JourneyIntent.payload(question);
        var messages=(List<?>)payload.get("messages");
        verify(messages.size()==2);
        verify(messages.get(1).equals(Map.of("role","user","content",question)));
        verify(payload.keySet().equals(Set.of("messages","model","temperature","max_tokens","response_format")));
        var defaults=JourneyIntent.parse(BASE);
        verify("all".equals(JourneyIntent.reconcile("未来七天帮我排行程",defaults).get("day")));
        verify("all".equals(JourneyIntent.reconcile("改为未来７天",defaults).get("day")));
        verify("keep".equals(JourneyIntent.reconcile("未来七天中的周末",defaults).get("day")));
        verify("keep".equals(JourneyIntent.reconcile("半小时",defaults).get("day")));
        verify(defaults.keySet().equals(Set.of("model","provider","day","period","theme","avoid","gap")));
        verify(defaults.get("gap").equals(-1));
        for(String key:List.of("day","period","theme","avoid"))verify(defaults.get(key).equals("keep"));
        for(String day:JourneyIntent.DAYS)verify(JourneyIntent.parse(with("day",day)).get("day").equals(day));
        for(String period:JourneyIntent.PERIODS)verify(JourneyIntent.parse(with("period",period)).get("period").equals(period));
        for(String field:List.of("theme","avoid"))for(String name:JourneyIntent.TOPICS)
            verify(JourneyIntent.parse(with(field,name)).get(field).equals(name));
        for(int gap:List.of(0,30,120))verify(JourneyIntent.parse(BASE.replace("-1",""+gap)).get("gap").equals(gap));
        for(String gap:List.of("-2","121","1.2","2147483648","true","null","\"30\""))reject(BASE.replace("-1",gap),502);
        reject(with("day","yesterday"),502);
        reject(with("period","清晨"),502);
        reject(with("theme","unknown"),502);
        reject(with("avoid","课堂"),502);
        reject(with("theme","音乐").replace("\"avoid\":\"keep\"","\"avoid\":\"音乐\""),422);
        reject(BASE.replace("filter","write"),422);
        reject(BASE.replace("filter","unsupported"),422);
        reject(BASE.replace("filter","join"),502);
        reject(BASE.replace("{","{\"action\":\"join\","),502);
        reject(BASE.replace("{","{\"gap\":55,"),502);
        reject(BASE.replace(",\"gap\":-1",""),502);
        reject(BASE+"{}",502);
        reject("[]",502);reject("",502);
        for(String text:List.of("替我报名","帮我退票","顺便签 到","帮我确认候补","请把会议加入日历","帮我选座","Book me a seat"))denied(text,422);
        for(String text:List.of(""," ", "x".repeat(601),"手机号 １２３４５６７８９","学号 123","密码=示例","https://example.invalid","u@example.invalid","sk-demo-example"))denied(text,400);
        System.out.println("JourneyIntentProbe PASS "+checks+" checks, no cloud or database access");
    }
}

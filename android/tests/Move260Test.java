package app.campusmind.mobile;

import java.nio.file.*;
import java.util.*;
import org.json.*;

public final class Move260Test {
    static void check(boolean ok) { if(!ok)throw new AssertionError(); }

    public static void main(String[] args)throws Exception {
        Path file=Path.of(args[2]);
        check(file.getParent().getFileName().toString().startsWith("cm175-")&&
            file.getFileName().toString().equals("private-accounts.json"));
        var fixture=new JSONObject(Files.readString(file).replace("\ufeff",""));
        var clients=new Api[2];
        var tasks=new ResumeTasks.Task[2];
        String user=args[3];
        for(int i=0;i<2;i++){
            int port=Integer.parseInt(args[i]);
            check(port>1024&&port<65536&&!Set.of(18080,18081,18082,18088,18880).contains(port));
            Api api=clients[i]=new Api("http://127.0.0.1:"+port);
            api.login(user,fixture.getString(user));
            JSONObject state=ResumeTasks.read(api,user);
            check("本机集成".equals(state.optString("mode")));
            tasks[i]=ResumeTasks.move(user,state,3);
            check(tasks[i]!=null&&!tasks[i].batch.isEmpty());
        }
        check(tasks[0].same(tasks[1]));
        System.out.println("READY");System.out.flush();
        // Both sessions stay alive while a third client replies, or while the venue changes.
        String expect=new Scanner(System.in).nextLine();
        if(expect.equals("help")){
            JSONObject result=ResumeTasks.answer(clients[0],tasks[0],"help",()->true);
            check(ResumeTasks.reply(result,tasks[0]).equals("help"));
        }
        for(int i=0;i<2;i++){
            JSONObject fresh=ResumeTasks.read(clients[i],user);
            check(!ResumeTasks.current(user,tasks[i],fresh));
            String saved=expect.equals("changed")?"":expect;
            check(ResumeTasks.reply(fresh,tasks[i]).equals(saved));
            // A stale confirmation must reconcile the original answer and never change it.
            JSONObject reread=ResumeTasks.answer(clients[i],tasks[i],"ack",()->true);
            check(ResumeTasks.reply(reread,tasks[i]).equals(saved));
            check(!TicketAction.acknowledged(reread,3,tasks[i].notice));
            if(expect.equals("changed"))check(ResumeTasks.move(user,reread,3)!=null);
            JSONObject event=TicketAction.find(reread,"events","id",3);
            String label=ResumeTasks.receiptLabel(reread,event);
            check(label.equals(saved.isEmpty()?"":"换场已答复 · "+ResumeTasks.label(saved)));
            clients[i].post("/api/auth/logout");
            if(expect.equals("decline")) {
                ReviewLogin switched=new ReviewLogin(new Api("http://127.0.0.1:"+args[i]),"s002");
                switched.load(fixture.getString("s002"));
                check(switched.identity.optString("user").equals("s002"));
                var pending=ResumeTasks.move("s002",switched.state,3);
                check(pending!=null&&pending.ticket!=tasks[i].ticket&&pending.notice!=tasks[i].notice);
                check(switched.state.getJSONArray("moveReceipts").length()==0);
                try {
                    ResumeTasks.answer(switched.api,tasks[i],"ack",()->true);
                    throw new AssertionError("accepted previous student's task");
                } catch(SecurityException expected) {}
                check(ResumeTasks.current("s002",pending,ResumeTasks.read(switched.api,"s002")));
                switched.api.post("/api/auth/logout");
            }
        }
        System.out.println("PASS both Android transports rechecked "+expect);
    }
}

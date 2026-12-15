package app.campusmind.mobile;

import java.nio.file.*;
import java.util.*;
import org.json.JSONObject;

/** JVM exercise of the actual Android transport using temporary test identities and loopback only. */
public final class RoundProbe {
    private static void check(boolean ok) { if(!ok)throw new AssertionError("round assertion"); }
    private static RoundApi login(JSONObject vault,String uid,int port) throws Exception {
        check(port>1024 && port<65536 && !Set.of(18080,18081,18082,18088,18880).contains(port));
        Api api=new Api("http://127.0.0.1:"+port);
        api.login(uid,vault.getString(uid));
        return new RoundApi(api,uid);
    }
    public static void main(String[] args)throws Exception {
        Path data=Path.of(args[0]).toRealPath();
        check(data.getFileName().toString().startsWith("cm175-"));
        var vault=new JSONObject(Files.readString(data.resolve("private-accounts.json")));
        int a=Integer.parseInt(args[1]), b=Integer.parseInt(args[2]), event=Integer.parseInt(args[3]);
        check(a!=b && event>0);
        RoundApi leader=login(vault,"s001",b);
        RoundApi.Snapshot view=leader.read(event);
        switch(args[4]) {
            case "vote" -> {
                check(view.canAgree() && view.round==2 && view.receiptId.isEmpty());
                RoundApi peer=login(vault,"s002",a);
                try { peer.respond(view,"agree");throw new AssertionError("foreign snapshot"); }
                catch(SecurityException expected) {}
                try { leader.respond(view,"agree",()->false);throw new AssertionError("cancelled page"); }
                catch(java.io.InterruptedIOException expected) {}
                var checks=new java.util.concurrent.atomic.AtomicInteger();
                try { leader.respond(view,"agree",()->checks.incrementAndGet()<=2);throw new AssertionError("late page cancellation"); }
                catch(java.io.InterruptedIOException expected) {check(checks.get()==3);}
                check(leader.read(event).canAgree());
                var voted=leader.respond(view,"agree");
                check("agree".equals(voted.choice) && voted.canDecline() && peer.read(event).canAgree());
                try { leader.respond(view,"agree");throw new AssertionError("stale decision"); }
                catch(Api.Rejected ex) {check(ex.status==409);}
            }
            case "read" -> {
                var ids=new HashSet<String>();
                var expected=new JSONObject(Files.readString(data.resolve("expected.json")));
                for(String uid:List.of("s001","s002","s003")) {
                    var first=uid.equals("s001")?view:login(vault,uid,b).read(event);
                    var other=login(vault,uid,a).read(event);
                    check("confirmed".equals(first.stage) && expected.getString(uid).equals(first.receiptId));
                    check(first.receiptId.equals(other.receiptId) && ids.add(other.receiptId));
                    check(first.round==(uid.equals("s003")?1:2) && first.deviceKey.equals("PC-01"));
                    check(!first.canAgree() && !first.canDecline() && first.confirmedAt==other.confirmedAt);
                }
            }
            case "stale" -> check("stale".equals(view.stage) && view.deviceKey.isEmpty() &&
                    view.receiptId.isEmpty() && !view.canAgree() && !view.canDecline());
            default -> throw new AssertionError();
        }
        System.out.println("PASS Android transport on JVM: "+args[4]);
    }
}

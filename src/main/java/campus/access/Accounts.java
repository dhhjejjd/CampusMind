package campus.access;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Server-side demo identities. Public choices contain only id, role and display label. */
public final class Accounts {
    public record Account(String id,String role,String label,String gate,boolean eligible,boolean visible) {}
    public static final Map<String,Account> all=load();
    private static Map<String,Account> load(){
        String external=System.getenv("CAMPUS_ACCOUNTS_FILE");
        try(InputStream in=external==null?Accounts.class.getResourceAsStream("/demo-accounts.tsv"):Files.newInputStream(Path.of(external))){
            if(in==null)throw new IOException("Account configuration missing");
            var result=new LinkedHashMap<String,Account>();
            try(var reader=new BufferedReader(new InputStreamReader(in,StandardCharsets.UTF_8))){
                for(String line;(line=reader.readLine())!=null;){
                    line=line.replace("\uFEFF","");if(line.isBlank()||line.startsWith("#"))continue;
                    String[] f=line.split("\t",-1);
                    if(f.length!=6||!f[0].matches("[A-Za-z0-9_-]{1,32}")||f[0].equals("screen")||!Set.of("student","club","admin","gate").contains(f[1])||f[2].isBlank()||!Set.of("true","false").contains(f[4])||!Set.of("true","false").contains(f[5]))throw new IOException("Invalid account entry");
                    var account=new Account(f[0],f[1],f[2],f[3],Boolean.parseBoolean(f[4]),Boolean.parseBoolean(f[5]));
                    if(result.putIfAbsent(account.id(),account)!=null)throw new IOException("Duplicate account id");
                }
            }
            for(var a:result.values())if(a.role().equals("club") && (!result.containsKey(a.gate())||!result.get(a.gate()).role().equals("gate")))throw new IOException("Club has no valid gate account");
            return Collections.unmodifiableMap(result);
        }catch(IOException ex){throw new ExceptionInInitializerError(ex);}
    }
    public static String role(String id){return Identity.role(id);}
    public static List<Map<String,String>> choices(){return all.values().stream().filter(Account::visible).map(a->Map.of("id",a.id(),"role",a.role(),"label",a.label())).toList();}
    public static int bootstrapDemoAccounts(java.sql.Connection c,String passcode,Map<String,Account> roster)throws Exception{
        if(passcode==null||passcode.isBlank())throw new IllegalStateException("CAMPUS_DEMO_PASSCODE is required when CAMPUS_DEMO_INIT is enabled");
        String verifier=Identity.hash(passcode.trim());
        int created=0;
        for(Account account:roster.values()){
            if(!campus.infra.Jdbc.rows(c,"SELECT 1 FROM identities WHERE uid=?",account.id()).isEmpty())continue;
            campus.infra.Jdbc.change(c,
                "INSERT INTO identities(uid,pw,recovery,base_role,display_name,status,personalized,eligible,dataset) VALUES(?,?,?,?,?,'active',1,?,'demo')",
                account.id(),verifier,"_",account.role(),account.label(),account.eligible()?1:0);
            created++;
        }
        for(Account account:roster.values()){
            if("club".equals(account.role())&&!account.gate().isBlank()&&campus.infra.Jdbc.rows(c,"SELECT 1 FROM club_gates WHERE club_id=?",account.id()).isEmpty()){
                campus.infra.Jdbc.change(c,"INSERT INTO club_gates(club_id,gate_id) VALUES(?,?)",account.id(),account.gate());
            }
        }
        String[][] neutralVenues={
            {"sample-gym","示范体育馆"},{"sample-field","示范田径场"},
            {"sample-library","示范图书馆总馆"},{"sample-east","示范图书馆东馆"},
            {"sample-halls","公共讲堂"},{"sample-south","教学楼A"}
        };
        for(String[] venue:neutralVenues){
            if(campus.infra.Jdbc.rows(c,"SELECT 1 FROM campus_venues WHERE id=? OR name=?",venue[0],venue[1]).isEmpty()){
                campus.infra.Jdbc.change(c,
                    "INSERT INTO campus_venues(id,name,seats,equipment,availability,directions,version) VALUES(?,?,180,'投影','open','以现场指引为准',1)",
                    venue[0],venue[1]);
            }
        }
        return created;
    }
}

package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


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
}

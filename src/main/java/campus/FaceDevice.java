package campus;

import campus.access.Identity;
import campus.infra.Values;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.interfaces.ECPublicKey;
import java.security.spec.X509EncodedKeySpec;
import java.sql.Connection;
import java.util.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import static campus.infra.HttpSupport.allow;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.number;

/** Browser-local possession proof, separate from WebAuthn. No photo is a bearer credential. */
public final class FaceDevice {
    private FaceDevice(){}
    public static final long LIFETIME=90L*86400, WINDOW=60;
    public static final long LOGIN_WINDOW=30;
    public static final String DEVICE="face-device", CHALLENGE="face-use", LOGIN="face-login-check";
    public record LoginTicket(String nonce,long expires,String token){}
    public static ECPublicKey parse(String encoded) {
        if(encoded==null||!encoded.matches("[A-Za-z0-9_-]{122}"))throw new SecurityException();
        try {
            var key=(ECPublicKey)KeyFactory.getInstance("EC").generatePublic(
                new X509EncodedKeySpec(Base64.getUrlDecoder().decode(encoded)));
            allow(key.getParams().getOrder().bitLength()==256 && Identity.B64.encodeToString(key.getEncoded()).equals(encoded));
            return key;
        }catch(GeneralSecurityException|IllegalArgumentException ex){throw new SecurityException();}
    }
    public static void verify(String encoded,String nonce,byte[] image,String proof)throws Exception{
        if(nonce==null||!nonce.matches("[A-Za-z0-9_-]{43}")||proof==null||!proof.matches("[A-Za-z0-9_-]{86}"))
            throw new SecurityException();
        var signature=Signature.getInstance("SHA256withECDSAinP1363Format");
        signature.initVerify(parse(encoded));
        signature.update(("campus-face-v1/"+nonce+"/").getBytes(StandardCharsets.US_ASCII));
        signature.update(MessageDigest.getInstance("SHA-256").digest(image));
        try{allow(signature.verify(Base64.getUrlDecoder().decode(proof)));}
        catch(SignatureException|IllegalArgumentException ex){throw new SecurityException();}
    }
    public static long stamp(String hash,String device)throws Exception{
        return Long.parseUnsignedLong(Identity.sha("face-device/"+device+"/"+hash).substring(0,16),16);
    }
    public static void clear(Connection c,String uid)throws Exception{
        change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND kind IN (?,?,?)",uid,DEVICE,CHALLENGE,LOGIN);
    }
    public static void bind(Connection c,String uid,String pub,String pw,long now)throws Exception{
        parse(pub);
        clear(c,uid);
        change(c,"INSERT INTO campus_time_action VALUES(?,?,?,?,?,?,?)",Identity.sha(pub),DEVICE,uid,0,stamp(pw,pub),0,now+LIFETIME);
    }
    public static String owner(Connection c,String pub,long now)throws Exception{
        parse(pub);
        var list=rows(c,"SELECT a.subject_id,a.revision,i.pw FROM campus_time_action a JOIN identities i ON i.uid=a.subject_id "+
            "WHERE a.digest=? AND a.kind=? AND a.expires>? AND i.status='active' FOR UPDATE",Identity.sha(pub),DEVICE,now);
        allow(list.size()==1&&number(list.get(0),"revision")==stamp((String)list.get(0).get("pw"),pub));
        return (String)list.get(0).get("subject_id");
    }
    public static String start(Connection c,String pub,long now)throws Exception{
        String uid=owner(c,pub,now);
        return Identity.timed(c,CHALLENGE,uid,0,0,0,now+WINDOW);
    }
    public static String consume(Connection c,String pub,String nonce,byte[] photo,String proof)throws Exception{
        verify(pub,nonce,photo,proof);
        String uid=owner(c,pub,Values.now());
        Identity.consume(c,nonce,CHALLENGE,uid,0,0,0);
        return uid;
    }
    public static LoginTicket loginTicket(Connection c,String uid,long now)throws Exception{
        return loginTicket(c,uid,now,System.getenv("CAMPUS_FACE_TICKET_KEY"));
    }
    public static LoginTicket loginTicket(Connection c,String uid,long now,String encoded)throws Exception{
        if(encoded==null)throw new IllegalStateException("local face ticket key unavailable");
        byte[] key=Base64.getDecoder().decode(encoded);
        if(key.length!=32)throw new IllegalStateException("invalid local face ticket key");
        long expires=now+LOGIN_WINDOW;
        String nonce=Identity.timed(c,LOGIN,uid,0,0,0,expires);
        String deadline=Long.toString(expires);
        Mac mac=Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key,"HmacSHA256"));
        String proof=Identity.B64.encodeToString(mac.doFinal((uid+"\n"+nonce+"\n"+deadline).getBytes(StandardCharsets.UTF_8)));
        return new LoginTicket(nonce,expires,nonce+"."+deadline+"."+proof);
    }
    public static void consumeTicket(Connection c,String uid,LoginTicket ticket)throws Exception{
        Identity.consume(c,ticket.nonce,LOGIN,uid,0,0,0);
    }
    public static void cancelTicket(Connection c,String uid,LoginTicket ticket)throws Exception{
        change(c,"DELETE FROM campus_time_action WHERE digest=? AND kind=? AND subject_id=?",Identity.sha(ticket.nonce),LOGIN,uid);
    }
}

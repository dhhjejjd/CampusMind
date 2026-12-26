package campus.infra;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import com.nimbusds.jose.*;
import com.nimbusds.jose.crypto.*;
import com.nimbusds.jwt.*;
import java.time.Instant;
import java.util.*;

public final class CampusTokens {
    private static byte[] signingKey;
    private static synchronized byte[] key() throws Exception {
        if(signingKey != null)return signingKey;
        String secret=System.getenv("CAMPUS_JWT_KEY");
        if(secret==null && Api.LOCAL){
            // The portable demo shares its key across both nodes and restarts.
            try(var c=Api.db("primary")){
                Api.change(c,"CREATE TABLE IF NOT EXISTS local_signing(id INT PRIMARY KEY,key_text VARCHAR(80) NOT NULL)");
                var existing=Api.rows(c,"SELECT key_text FROM local_signing WHERE id=1");
                if(existing.isEmpty()){
                    byte[] bytes=new byte[32];Identity.RANDOM.nextBytes(bytes);
                    try{Api.change(c,"INSERT INTO local_signing VALUES(1,?)",HexFormat.of().formatHex(bytes));}
                    catch(java.sql.SQLIntegrityConstraintViolationException concurrent){}
                }
                secret=Api.rows(c,"SELECT key_text FROM local_signing WHERE id=1").get(0).get("key_text").toString();
            }
        }
        if(secret==null || !secret.matches("[0-9a-fA-F]{64}"))throw new IllegalStateException("CAMPUS_JWT_KEY must contain 32 hex-encoded bytes");
        return signingKey=HexFormat.of().parseHex(secret);
    }
    public static String issue(String uid) throws Exception {
        return issue(uid,Instant.now().getEpochSecond());
    }
    public static String issue(String uid,long origin) throws Exception {
        Instant now=Instant.now();
        var claims=new JWTClaimsSet.Builder().issuer("zhixing-campus").audience("campus-api")
            .claim("origin",origin).subject(uid).issueTime(Date.from(now)).expirationTime(Date.from(Instant.ofEpochSecond(Math.min(now.getEpochSecond()+28800,origin+86400))))
            .jwtID(UUID.randomUUID().toString()).build();
        var token=new SignedJWT(new JWSHeader(JWSAlgorithm.HS256),claims);
        token.sign(new MACSigner(key()));return token.serialize();
    }
    public static String verifiedSubject(String token) throws Exception {
        if(token.matches("[A-Za-z0-9_-]{43}"))return null; // Outstanding legacy session, digest still checked.
        try{
            if(token.length()>2048)throw new SecurityException();
            var jwt=SignedJWT.parse(token);var c=jwt.getJWTClaimsSet();
            if(!JWSAlgorithm.HS256.equals(jwt.getHeader().getAlgorithm()) || !jwt.verify(new MACVerifier(key())) ||
                !"zhixing-campus".equals(c.getIssuer()) || !List.of("campus-api").equals(c.getAudience()) ||
                c.getExpirationTime()==null || !c.getExpirationTime().after(new Date()) || c.getSubject()==null)
                throw new SecurityException();
            return c.getSubject();
        }catch(java.text.ParseException|JOSEException e){throw new SecurityException();}
    }
}
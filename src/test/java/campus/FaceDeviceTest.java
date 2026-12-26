package campus;

import campus.access.Identity;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.infra.Values;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import java.sql.*;
import java.util.UUID;
import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;

class FaceDeviceTest {
    private Connection db;
    private KeyPair device;
    private String key;
    private long boundAt;
    private final byte[] image={1,3,5,7}; // synthetic bytes; no images or biometric data
    @BeforeEach void setup()throws Exception{
        db=DriverManager.getConnection("jdbc:h2:mem:"+UUID.randomUUID()+";MODE=MySQL;DATABASE_TO_LOWER=TRUE");
        Api.change(db,"CREATE TABLE identities(uid VARCHAR(64) PRIMARY KEY,pw VARCHAR(128),status VARCHAR(16))");
        Api.change(db,"CREATE TABLE campus_time_action(digest CHAR(64) PRIMARY KEY,kind VARCHAR(24),subject_id VARCHAR(64),event_id INT,revision BIGINT,ticket_id BIGINT,expires BIGINT)");
        Api.change(db,"INSERT INTO identities VALUES('subject','v1','active')");
        var gen=KeyPairGenerator.getInstance("EC");gen.initialize(new ECGenParameterSpec("secp256r1"));
        device=gen.generateKeyPair();key=Identity.B64.encodeToString(device.getPublic().getEncoded());
        boundAt=Values.now();
        FaceDevice.bind(db,"subject",key,"v1",boundAt);
    }
    @AfterEach void close()throws Exception{db.close();}
    private String proof(String n)throws Exception{
        var s=Signature.getInstance("SHA256withECDSAinP1363Format");s.initSign(device.getPrivate());
        s.update(("campus-face-v1/"+n+"/").getBytes(StandardCharsets.US_ASCII));s.update(MessageDigest.getInstance("SHA-256").digest(image));
        return Identity.B64.encodeToString(s.sign());
    }
    @Test void boundToImageAndSingleUse()throws Exception{
        String nonce=FaceDevice.start(db,key,Values.now()),p=proof(nonce);
        assertThrows(SecurityException.class,()->FaceDevice.consume(db,key,nonce,new byte[]{5},p));
        assertEquals("subject",FaceDevice.consume(db,key,nonce,image,p));
        assertThrows(IllegalArgumentException.class,()->FaceDevice.consume(db,key,nonce,image,p));
    }
    @Test void revocationAndPasswordChange()throws Exception{
        long now=boundAt; // test the precise expiry boundary even if setup crosses a second
        assertEquals("subject",FaceDevice.owner(db,key,now+FaceDevice.LIFETIME-1));
        assertThrows(SecurityException.class,()->FaceDevice.owner(db,key,now+FaceDevice.LIFETIME));
        Api.change(db,"UPDATE identities SET pw='v2'");
        assertThrows(SecurityException.class,()->FaceDevice.start(db,key,now));
        FaceDevice.bind(db,"subject",key,"v2",now);
        String nonce=FaceDevice.start(db,key,now);
        FaceDevice.clear(db,"subject");
        assertThrows(SecurityException.class,()->FaceDevice.consume(db,key,nonce,image,proof(nonce)));
    }
    @Test void expiryAndAccountStatus()throws Exception{
        String nonce=FaceDevice.start(db,key,Values.now()-FaceDevice.WINDOW);
        assertThrows(IllegalArgumentException.class,()->FaceDevice.consume(db,key,nonce,image,proof(nonce)));
        Api.change(db,"UPDATE identities SET status='inactive'");
        assertThrows(SecurityException.class,()->FaceDevice.start(db,key,Values.now()));
    }
    @Test void localTicketIsBoundToAccountAndSingleUse()throws Exception{
        String encoded=java.util.Base64.getEncoder().encodeToString(new byte[32]);
        long now=Values.now();
        var ticket=FaceDevice.loginTicket(db,"subject",now,encoded);
        assertEquals(now+FaceDevice.LOGIN_WINDOW,ticket.expires());
        assertEquals(3,ticket.token().split("\\.").length);
        FaceDevice.consumeTicket(db,"subject",ticket);
        assertThrows(IllegalArgumentException.class,()->FaceDevice.consumeTicket(db,"subject",ticket));
    }
}

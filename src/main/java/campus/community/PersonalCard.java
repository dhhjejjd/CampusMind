package campus.community;

import campus.access.Identity;
import jakarta.servlet.http.HttpServletRequest;
import java.awt.image.BufferedImage;
import java.io.*;
import java.sql.*;
import java.util.*;
import javax.imageio.ImageIO;
import javax.imageio.stream.MemoryCacheImageInputStream;
import static campus.infra.HttpSupport.allow;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.Values.require;

/** Account-only decoration. No photos are shared with the face service or public profile. */
public final class PersonalCard {
    public static final class Stale extends IllegalArgumentException {}
    private static volatile boolean ready;
    public static synchronized void localUpgrade(Connection c) throws SQLException {
        if (!LOCAL || ready) return;
        // Portable deployments can have a pre-existing H2 file. Run before any transaction.
        change(c,"CREATE TABLE IF NOT EXISTS account_picture(uid VARCHAR(32) PRIMARY KEY, photo TEXT NOT NULL, revision INT NOT NULL)");
        ready=true;
    }
    public static Map<String,Object> read(Connection c,String uid) throws SQLException {
        try (var q=query(c,"SELECT i.display_name,p.photo,p.revision FROM identities i LEFT JOIN account_picture p ON p.uid=i.uid WHERE i.uid=? AND i.status='active'",uid);
             var r=q.executeQuery()) {
            allow(r.next());
            return Map.of("account",uid,"name",r.getString(1),"avatar",Objects.toString(r.getString(2),""),"revision",r.getInt(3));
        }
    }
    // Only accept a small, square JPEG. Decode and re-encode without EXIF, comments or appended bytes.
    public static String clean(String encoded) {
        try {
            require(encoded!=null && encoded.length()>0 && encoded.length()<=100000,"请选择较小的照片");
            byte[] bytes=Base64.getDecoder().decode(encoded);
            try (var input=new MemoryCacheImageInputStream(new ByteArrayInputStream(bytes))) {
                var reader=ImageIO.getImageReadersByFormatName("JPEG").next();
                try {
                    reader.setInput(input,true,true);
                    if(reader.getWidth(0)!=224 || reader.getHeight(0)!=224)throw new IOException();
                    BufferedImage picture=reader.read(0);
                    BufferedImage rgb=new BufferedImage(224,224,BufferedImage.TYPE_INT_RGB);
                    var g=rgb.createGraphics();
                    try {g.drawImage(picture,0,0,null);} finally {g.dispose();}
                    var output=new ByteArrayOutputStream();
                    if(!ImageIO.write(rgb,"jpeg",output)||output.size()>48000)throw new IOException();
                    return Base64.getEncoder().encodeToString(output.toByteArray());
                } finally {reader.dispose();}
            }
        } catch(IOException|RuntimeException ex) {
            throw new IllegalArgumentException("照片无法使用，请换一张清晰的照片");
        }
    }
    public static Object save(Connection c,HttpServletRequest r,Identity.User u) throws Exception {
        String uid=u.uid();
        allow(!uid.isBlank()&&u.scope().isEmpty()&&uid.equals(u.effective())&&r.getHeader("X-Campus-Grant")==null);
        boolean legacy=r.getParameter("picture")==null;
        allow(legacy || uid.equals(r.getParameter("account")));
        String name=Objects.toString(r.getParameter("display"),"").strip();
        require(!name.isBlank()&&name.length()<=80&&!name.matches("(?s).*[\\p{Cc}\\p{Cf}\\p{Zl}\\p{Zp}].*"),"请填写可见的昵称，不能包含换行或隐藏字符");
        String photo=switch(Objects.toString(r.getParameter("picture"),"keep")){
            case "keep" -> null;
            case "remove" -> "";
            case "replace" -> clean(r.getParameter("avatar"));
            default -> throw new IllegalArgumentException("请选择头像操作");
        };
        var owner=rows(c,"SELECT display_name FROM identities WHERE uid=? AND status='active' FOR UPDATE",uid);
        allow(!owner.isEmpty());
        var old=rows(c,"SELECT revision FROM account_picture WHERE uid=? FOR UPDATE",uid);
        int revision=old.isEmpty()?0:((Number)old.get(0).get("revision")).intValue();
        if(!legacy){
            if(!Integer.toString(revision).equals(r.getParameter("revision")))throw new Stale();
            require(name.equals(owner.get(0).get("display_name"))||name.codePointCount(0,name.length())<=24,"昵称不能超过 24 个字");
        }
        if(old.isEmpty())change(c,"INSERT INTO account_picture(uid,photo,revision) VALUES(?,?,1)",uid,Objects.toString(photo,""));
        else if(photo==null)change(c,"UPDATE account_picture SET revision=revision+1 WHERE uid=?",uid);
        else change(c,"UPDATE account_picture SET photo=?,revision=revision+1 WHERE uid=?",photo,uid);
        if(legacy && r.getParameter("personalized")!=null)
            change(c,"UPDATE identities SET display_name=?,personalized=? WHERE uid=?",name,"1".equals(r.getParameter("personalized"))?1:0,uid);
        else change(c,"UPDATE identities SET display_name=? WHERE uid=?",name,uid);
        Identity.audit(c,r,u,"profile",uid,"ok","更新本人资料");
        return legacy?Map.of("ok",true):read(c,uid);
    }
}

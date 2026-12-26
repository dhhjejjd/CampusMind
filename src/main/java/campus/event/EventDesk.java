package campus.event;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import jakarta.servlet.http.*;
import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.*;
import java.sql.*;
import java.util.*;
import javax.imageio.*;
import javax.imageio.stream.ImageInputStream;
import static campus.infra.Jdbc.db;

/** Online reports and event artwork. Each request uses the normal, server-validated identity. */
public final class EventDesk {
    private static final int MAX_IMAGE = 900_000;

    private static int integerParameter(HttpServletRequest request,String name,int fallback) {
        String raw=Objects.toString(request.getParameter(name),"").trim();
        if(raw.isEmpty() && fallback>=0)return fallback;
        if(!raw.matches("[0-9]{1,9}"))throw new IllegalArgumentException("参数无效");
        try{return Integer.parseInt(raw);}catch(NumberFormatException bad){throw new IllegalArgumentException("参数无效",bad);}
    }

    private static byte[] readCover(HttpServletRequest request) throws IOException {
        byte[] input=request.getInputStream().readNBytes(MAX_IMAGE+1);
        if(input.length>MAX_IMAGE) throw new IllegalArgumentException("图片过大");
        try(ImageInputStream stream=ImageIO.createImageInputStream(new ByteArrayInputStream(input))){
            var readers=ImageIO.getImageReaders(stream);
            if(!readers.hasNext()) throw new IllegalArgumentException("请上传 JPEG 或 PNG 图片");
            ImageReader reader=readers.next();
            try {
                reader.setInput(stream);
                int w=reader.getWidth(0), h=reader.getHeight(0);
                if(!Set.of("JPEG","PNG").contains(reader.getFormatName().toUpperCase(Locale.ROOT)) || w<1||h<1||w>2048||h>2048) throw new IllegalArgumentException("图片格式或尺寸不支持");
                BufferedImage image=new BufferedImage(w,h,BufferedImage.TYPE_INT_RGB);
                var g=image.createGraphics();
                try{g.setColor(Color.WHITE);g.fillRect(0,0,w,h);g.drawImage(reader.read(0),0,0,null);}finally{g.dispose();}
                var payload=new ByteArrayOutputStream(); ImageIO.write(image,"jpeg",payload);return payload.toByteArray();
            }finally{reader.dispose();}
        }
    }
    public static void handle(HttpServletRequest req,HttpServletResponse res)throws IOException {
        res.setHeader("Cache-Control","private, no-store");res.setHeader("X-Content-Type-Options","nosniff");
        req.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(req,"primary")){
            c.setAutoCommit(false);
            var u=Identity.identify(c,req);
            String op=Objects.toString(req.getParameter("op"),"");
            boolean get="GET".equals(req.getMethod());
            if(get&&op.equals("covers")){
                var records=Jdbc.rows(c,"SELECT a.event_id,a.version FROM event_art a JOIN events e ON e.id=a.event_id WHERE e.phase='live' OR e.owner=? OR (?='admin' AND (?='' OR e.id=?))",u.effective(),u.role(),u.scope(),u.scope().matches("[0-9]{1,9}")?Integer.parseInt(u.scope()):-1);
                HttpSupport.output(res,records);return;
            }
            int id=integerParameter(req,"id",-1);
            var found=Jdbc.rows(c,"SELECT owner,phase FROM events WHERE id=?",id);
            if(found.isEmpty()){res.sendError(404);return;}
            var e=found.get(0);
            boolean owner=u.role().equals("club")&&u.effective().equals(e.get("owner"));
            boolean admin=u.role().equals("admin")&&(u.scope().isEmpty()||u.scope().equals(Integer.toString(id)));
            if(get&&op.equals("image")){
                if(!"live".equals(e.get("phase"))&&!owner&&!admin){res.sendError(403);return;}
                try(var st=Jdbc.query(c,"SELECT image_bytes FROM event_art WHERE event_id=?",id);var rs=st.executeQuery()){
                    if(!rs.next()){res.sendError(404);return;}
                    res.setContentType("image/jpeg");res.getOutputStream().write(rs.getBytes(1));
                }return;
            }
            if(!owner&&!admin){res.sendError(403);return;}
            if(get&&op.equals("report")){
                int page=Math.max(0,Math.min(100000,integerParameter(req,"page",0)));
                String student=Objects.toString(req.getParameter("student"),"").trim();
                String state=Objects.toString(req.getParameter("state"),"");
                if(student.length()>64||!Set.of("","booked","in","waiting","offered").contains(state)){res.sendError(400);return;}
                String filter=(student.isEmpty()?"":" AND student=?")+(state.isEmpty()?"":" AND state=?");
                var args=new ArrayList<Object>();args.add(id);if(!student.isEmpty())args.add(student);if(!state.isEmpty())args.add(state);
                var overall=Jdbc.rows(c,"SELECT state,COUNT(*) n FROM tickets WHERE event_id=? GROUP BY state",id);
                var counts=filter.isEmpty()?overall:Jdbc.rows(c,"SELECT state,COUNT(*) n FROM tickets WHERE event_id=?"+filter+" GROUP BY state",args.toArray());
                long total=counts.stream().mapToLong(row->((Number)row.get("n")).longValue()).sum();
                page=(int)Math.min(page,Math.max(0,(total-1)/30));args.add(page*30);
                var list=Jdbc.rows(c,"SELECT student,state FROM tickets WHERE event_id=?"+filter+" ORDER BY student,id LIMIT 30 OFFSET ?",args.toArray());
                Identity.audit(c,req,u,"report-view",String.valueOf(id),"ok","现场名单与复盘");c.commit();
                HttpSupport.output(res,Map.of("rows",list,"counts",counts,"overall",overall,"total",total,"page",page));return;
            }
            if("POST".equals(req.getMethod())&&(op.equals("upload")||op.equals("remove"))){
                Jdbc.rows(c,"SELECT id FROM events WHERE id=? FOR UPDATE",id);
                String expected=req.getParameter("version");
                var versions=Jdbc.rows(c,"SELECT version FROM event_art WHERE event_id=? FOR UPDATE",id);
                String current=versions.isEmpty()?"":versions.get(0).get("version").toString();
                if(expected!=null&&!expected.equals(current)){res.sendError(409);return;}
                if(op.equals("remove")){
                    if(expected==null||expected.isEmpty()){res.sendError(400);return;}
                    Jdbc.change(c,"DELETE FROM event_art WHERE event_id=?",id);
                    Identity.audit(c,req,u,"cover-remove",String.valueOf(id),"ok","移除活动封面");
                    c.commit();HttpSupport.output(res,Map.of("removed",true));return;
                }
                byte[] image=readCover(req);String version=UUID.randomUUID().toString();
                Jdbc.change(c,"INSERT INTO event_art(event_id,version,image_bytes) VALUES(?,?,?) ON DUPLICATE KEY UPDATE version=VALUES(version),image_bytes=VALUES(image_bytes)",id,version,image);
                Identity.audit(c,req,u,"cover-update",String.valueOf(id),"ok","更新活动封面");c.commit();HttpSupport.output(res,Map.of("version",version));return;
            }
            res.sendError(405);
        }catch(SecurityException ex){res.sendError(403);}catch(IllegalArgumentException ex){res.sendError(400);}catch(Exception ex){req.getServletContext().log("Event desk request failed",ex);res.sendError(500);}
    }
}

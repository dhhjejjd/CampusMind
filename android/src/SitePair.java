package app.campusmind.mobile;
import java.net.*;
import java.security.MessageDigest;
import java.io.*;
import java.util.Locale;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Origin only. QR contains no account, bearer secret, web path, or confirmation code. */
final class SitePair {
 static final String TAG="campusmind:site:v1:";
 static final String USB="http://127.0.0.1:18088", EMULATOR="http://10.0.2.2:18088";
 static String origin(String value)throws Exception{
  if(value==null||value.length()>280||!value.matches("https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?/?"))throw new IOException();
  URI u=new URI(value);
  String host=u.getHost();
  if(host==null||host.length()>253||host.endsWith(".")||host.indexOf('.')<1||
      !host.matches(".*\\.[a-zA-Z]{2,}")||u.getPort()==0||u.getPort()>65535)throw new IOException();
  return "https://"+host.toLowerCase(Locale.ROOT)+(u.getPort()<0||u.getPort()==443?"":":"+u.getPort());
 }
 static String scan(String raw)throws Exception{
  if(raw==null||!raw.startsWith(TAG))throw new IOException();
  return origin(raw.substring(TAG.length()));
 }
 // Public address fingerprint. Distribute independently of the QR; this is not a login credential.
 static String label(String value)throws Exception{
  byte[] digest=MessageDigest.getInstance("SHA-256").digest((TAG+origin(value)).getBytes(UTF_8));
  StringBuilder out=new StringBuilder();
  for(int i=0;i<6;i++)out.append(String.format(Locale.ROOT,"%02X",digest[i]&255));
  return out.toString();
 }
 static String verify(String value,String code)throws Exception{
  String base=origin(value);
  if(!label(base).equalsIgnoreCase(code.trim().replace("-","")))throw new SecurityException();
  return base;
 }
 // HTTP is accepted only for an explicitly chosen development endpoint. QR
 // pairing and normal school addresses remain HTTPS-only.
 static boolean debug(String base){
  try{
   URI u=new URI(base);
   if(!"http".equalsIgnoreCase(u.getScheme())||u.getUserInfo()!=null||u.getRawQuery()!=null||u.getFragment()!=null||u.getPort()<1)return false;
   String host=u.getHost();
   if("127.0.0.1".equals(host)||"localhost".equalsIgnoreCase(host)||"10.0.2.2".equals(host)||"::1".equals(host))return true;
   return false;
  }catch(Exception e){return false;}
 }
 static void probe(String base)throws Exception{
  if(!debug(base))base=origin(base);
  check(new URL(base+"/api/board"));
 }
 static void check(URL endpoint)throws Exception{
  HttpURLConnection h=(HttpURLConnection)endpoint.openConnection();
  try{
   h.setConnectTimeout(5000);h.setReadTimeout(6000);h.setUseCaches(false);
   h.setInstanceFollowRedirects(false);h.setRequestProperty("Cache-Control","no-store");
   if(h.getResponseCode()!=200)throw new IOException();
   ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[4096];
   long started=System.nanoTime();
   try(InputStream in=h.getInputStream()){
    int n;
    while((n=in.read(buf))!=-1){
     if(out.size()+n>2097152||System.nanoTime()-started>8_000_000_000L)throw new IOException();
     out.write(buf,0,n);
    }
   }
   JSONObject board=new JSONObject(new String(out.toByteArray(),UTF_8));
   if(board.optJSONArray("events")==null||board.optLong("updated")<=0)throw new IOException();
  }finally{h.disconnect();}
 }
}

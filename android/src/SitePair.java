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
  try{debugOrigin(base);return true;}
  catch(Exception invalid){return false;}
 }
 static void probe(String base)throws Exception{
  String address=new Api(base).base;
  if(!address.startsWith("http://"))address=origin(base);
  check(new URL(address+"/api/board"));
 }
 static String debugOrigin(String value)throws Exception{
  String base=new Api(value).base;
  if(!base.startsWith("http://"))throw new IOException();
  return base;
 }
 private static final class HttpFailure extends IOException {
  final int status;
  HttpFailure(int status){this.status=status;}
 }
 private static final class BadBoard extends IOException {}
 // Never display the response body, exception text, submitted code or redirects.
 static String guidance(Exception e){
  if(e instanceof javax.net.ssl.SSLException)return "安全连接失败，请核对学校域名、设备时间和证书。";
  if(e instanceof UnknownHostException)return "找不到校园域名，请核对拼写和校园网络。";
  if(e instanceof SocketTimeoutException)return "连接超时，请检查网络后重试。";
  if(e instanceof ConnectException)return "无法建立连接，请确认服务已启动，地址和端口正确。";
  if(e instanceof HttpFailure){
   int status=((HttpFailure)e).status;
   if(status>=300&&status<400)return "服务要求跳转，请向学校确认最终地址。";
   if(status==404)return "找不到校园服务接口，请核对根地址和端口。";
   if(status==429||status>=500)return "服务暂时繁忙（"+status+"），请稍后重试。";
   return "服务没有接受连接（"+status+"），请联系管理员。";
  }
  if(e instanceof BadBoard||e instanceof org.json.JSONException)return "响应与校园服务不匹配，请确认地址和端口。";
  return "无法读取校园服务，请检查网络和地址。";
 }
 static void check(URL endpoint)throws Exception{
  HttpURLConnection h=(HttpURLConnection)endpoint.openConnection();
  try{
   h.setConnectTimeout(5000);h.setReadTimeout(6000);h.setUseCaches(false);
   h.setInstanceFollowRedirects(false);h.setRequestProperty("Cache-Control","no-store");
   int status=h.getResponseCode();
   if(status!=200)throw new HttpFailure(status);
   ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[4096];
   long started=System.nanoTime();
   try(InputStream in=h.getInputStream()){
    int n;
    while((n=in.read(buf))!=-1){
     if(out.size()+n>2097152)throw new BadBoard();
     if(System.nanoTime()-started>8_000_000_000L)throw new SocketTimeoutException();
     out.write(buf,0,n);
    }
   }
   JSONObject board=new JSONObject(new String(out.toByteArray(),UTF_8));
   if(board.optJSONArray("events")==null||board.optLong("updated")<=0)throw new BadBoard();
  }finally{h.disconnect();}
 }
}

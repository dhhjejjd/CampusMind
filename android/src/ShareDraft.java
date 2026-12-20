package app.campusmind.mobile;

/** One foreground hand-off, never retained across login, navigation or process recreation. */
final class ShareDraft {
 static final long TTL_MS=60000;
 private final Object session;
 private final String owner;
 private final long created;
 private String body;
 private volatile boolean verified;

 ShareDraft(Object session,String owner,long now,String body){
  if(session==null||owner==null||owner.isEmpty()||!valid(body))throw new IllegalArgumentException();
  this.session=session;this.owner=owner;this.created=now;this.body=body;
 }
 static boolean valid(String value){
  if(value==null||value.isEmpty()||value.length()>500)return false;
  boolean content=false;
  for(int i=0;i<value.length();){
   int c=value.codePointAt(i);
   if(c>=0xd800&&c<=0xdfff||Character.isISOControl(c)&&c!='\r'&&c!='\n'&&c!='\t')return false;
   if(Character.getType(c)==Character.FORMAT&&c!=0x200d&&c!=0x200c)return false;
   if(!Character.isWhitespace(c)&&!Character.isSpaceChar(c)&&Character.getType(c)!=Character.FORMAT)content=true;
   i+=Character.charCount(c);
  }
  return content;
 }
 boolean current(Object login,String name,long now){
  return body!=null&&session==login&&owner.equals(name)&&now>=created&&now-created<TTL_MS;
 }
 // Only the identity read is available to this step. No text is passed to the transport.
 void verify(java.util.concurrent.Callable<org.json.JSONObject> identity)throws Exception{
  verified=false;
  ResumeTasks.validate(identity.call(),owner);
  verified=true;
 }
 String take(Object login,String name,long now){
  String result=verified&&current(login,name,now)?body:null;
  clear();
  return result;
 }
 void clear(){body=null;}
}

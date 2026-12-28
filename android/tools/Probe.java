package app.campusmind.mobile;
public class Probe {
 public static void main(String[] args)throws Exception{
  if(args.length>0){
   if(args.length==1)review(args[0],null,null);
   else if(args.length==2&&"--student".equals(args[1]))review(args[0],System.getenv("CM_USER"),System.getenv("CM_PASSWORD"));
   else throw new IllegalArgumentException("Expected HTTPS origin and optional --student");
   return;
  }
  Api a=new Api("http://127.0.0.1:18088");
  a.login(System.getenv("CM_USER"),System.getenv("CM_PASSWORD"));
  try{
   var who=a.get("/api/auth/me");
   a.refreshAt=0;var state=a.get("/api/state");
   if(!"student".equals(who.getString("role"))||state.getLong("updated")<1000000000000L)throw new AssertionError();
   if(a.get("/api/todo").getJSONArray("tasks")==null)throw new AssertionError();System.out.println("refresh and todo OK");System.out.println("session OK, role student, events="+state.getJSONArray("events").length()+", schedule="+state.getJSONArray("mine").length()+", cloud configured="+a.get("/api/student-chat?cloud=status").optBoolean("configured"));
  }finally{a.post("/api/auth/logout");}
 }
 static void review(String address,String user,String secret)throws Exception{
  String origin=SitePair.origin(address);
  SitePair.probe(origin);
  System.out.println("PASS HTTPS board and site contract");
  if(user==null&&secret==null)return;
  if(user==null||user.isBlank()||secret==null||secret.isEmpty())
   throw new IllegalArgumentException("Incomplete student credentials");
  ReviewLogin attempt=new ReviewLogin(new Api(origin),user);
  try{
   attempt.load(secret);
   ResumeTasks.validate(attempt.identity,user);
   var pending=ResumeTasks.pending(user,attempt.state);
   long count=pending.stream().filter(task->task.notice>0&&!task.batch.isEmpty()).count();
   if(count==0)throw new IllegalStateException("No actionable venue task for the review account");
   System.out.println("PASS student login, schedule and pending venue changes: "+count);
  }finally{
   if(attempt.canReload())attempt.api.post("/api/auth/logout");
  }
 }
}

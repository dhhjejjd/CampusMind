package app.campusmind.mobile;
public class Probe {
 public static void main(String[] args)throws Exception{
  Api a=new Api("http://127.0.0.1:18088");
  a.login(System.getenv("CM_USER"),System.getenv("CM_PASSWORD"));
  try{
   var who=a.get("/api/auth/me");
   a.refreshAt=0;var state=a.get("/api/state");
   if(!"student".equals(who.getString("role"))||state.getLong("updated")<1000000000000L)throw new AssertionError();
   if(a.get("/compat/todo").getJSONArray("tasks")==null)throw new AssertionError();System.out.println("refresh and todo OK");System.out.println("session OK, role student, events="+state.getJSONArray("events").length()+", schedule="+state.getJSONArray("mine").length()+", cloud configured="+a.get("/compat/student-chat?cloud=status").optBoolean("configured"));
  }finally{a.post("/api/auth/logout");}
 }
}

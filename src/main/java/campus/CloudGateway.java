package campus;

import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.net.*;
import java.net.http.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import static campus.infra.HttpSupport.json;

final class CloudGateway {
 static final String provider=System.getenv().getOrDefault("AI_PROVIDER","deepseek");
 static final boolean responses=provider.equals("openai");
 static final String model=System.getenv().getOrDefault("AI_MODEL","").isBlank()?(switch(provider){
   case "openai"->"gpt-6.3-astra";case "deepseek"->"deepseek-v4-pro";default->"";}):System.getenv("AI_MODEL");
 static final String workspace=System.getenv().getOrDefault("DASHSCOPE_WORKSPACE","");
 static final String url=switch(provider){
  case "openai"->"https://api.openai.com/v1/responses";
  case "deepseek"->"https://api.deepseek.com/chat/completions";
  case "qwen"->workspace.matches("[a-z0-9-]{2,60}")?"https://"+workspace+".cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions":"";
  default->"";};
 private static final String envKey=System.getenv().getOrDefault(switch(provider){
   case "openai"->"OPENAI_API_KEY";case "deepseek"->"DEEPSEEK_API_KEY";case "qwen"->"DASHSCOPE_API_KEY";default->"DISABLED_CLOUD_PROVIDER";},"").strip();
 static Path resolveSecretDir(String envOverride,String userHome){
   if(envOverride!=null && !envOverride.isBlank())return Path.of(envOverride);
   Path legacy=Path.of(userHome,".zhixing-campus");
   return Files.exists(legacy)?legacy:Path.of(userHome,".campusmind");
 }
 private static final Path secret=resolveSecretDir(System.getenv("CAMPUS_SECRET_DIR"),System.getProperty("user.home"))
   .resolve("key-"+(Set.of("openai","qwen","deepseek").contains(provider)?provider:"disabled"));
 private static String readKey(){
   if(!envKey.isEmpty())return envKey;
   try{
     if(!Files.isRegularFile(secret,LinkOption.NOFOLLOW_LINKS)||Files.size(secret)>2048)return "";
     return Files.readString(secret).strip();
   }catch(IOException e){return "";}
 }
 static boolean configured(){return !url.isBlank()&&readKey().matches("[!-~]{1,2048}")&&model.matches("[a-zA-Z0-9._-]{2,80}");}
 private static volatile long lastSuccess;
 private static volatile byte[] lastId;
 private static byte[] fingerprint(String value){
   try{return MessageDigest.getInstance("SHA-256").digest(value.getBytes(java.nio.charset.StandardCharsets.UTF_8));}
   catch(Exception e){throw new IllegalStateException(e);}
 }
 static void verified(HttpRequest req){
   lastId=fingerprint(req.headers().firstValue("Authorization").orElse(""));
   lastSuccess=System.currentTimeMillis();
 }
 static Map<String,Object> info(){
   boolean ready=configured();
   long at=ready&&Arrays.equals(lastId,fingerprint("Bearer "+readKey()))?lastSuccess:0;
   return Map.of("configured",ready,"provider",provider,"model",model,"lastSuccess",at);
 }
 static HttpRequest request(Map<String,Object> original)throws Exception{
   String key=readKey();
   if(!configured()||!key.matches("[!-~]{1,2048}"))throw new IOException("cloud not configured");
   Map<String,Object> b=new HashMap<>(original);
   var format=json.valueToTree(b.remove("response_format")).path("json_schema");
   boolean planner=!format.isMissingNode();
   if(responses){
     b.put("store",false);b.put("input",b.remove("messages"));b.remove("temperature");b.remove("max_tokens");
     b.put("reasoning",Map.of("effort","low"));b.put("max_output_tokens",planner?1024:2048);
     if(planner)b.put("text",Map.of("format",Map.of("type","json_schema","strict",true,"name",format.path("name"),"schema",format.path("schema"))));
   }else{
     if(provider.equals("deepseek"))b.put("thinking",Map.of("type","disabled"));
     if(planner){
       b.put("max_tokens",320);
       b.put("response_format",Map.of("type","json_object"));
       var a=(com.fasterxml.jackson.databind.node.ArrayNode)json.valueToTree(b.get("messages"));
       ((com.fasterxml.jackson.databind.node.ObjectNode)a.get(0)).put("content",a.get(0).path("content").asText()+" 只输出 JSON，遵循此结构："+format.path("schema"));
       b.put("messages",a);
     }
   }
   return HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(75)).header("Authorization","Bearer "+key)
    .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(b))).build();
 }
 static String content(String raw)throws IOException{
  JsonNode n=json.readTree(raw);
  if(!responses)return n.at("/choices/0/message/content").asText();
  for(var item:n.path("output"))for(var c:item.path("content"))if("output_text".equals(c.path("type").asText()))return c.path("text").asText();
  throw new IOException("missing output");
 }
 static String delta(String raw)throws IOException{
   if(!responses&&raw.equals("[DONE]"))return null;
   var n=json.readTree(raw);
   if(!responses)return n.at("/choices/0/delta/content").asText("");
   return switch(n.path("type").asText()){
    case "response.completed"->null;
    case "response.output_text.delta"->n.path("delta").asText();
    case "response.failed","response.incomplete","error"->throw new IOException("cloud stream interrupted");
    default->"";};
 }
}

package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.nio.file.*;
import java.util.Map;
public class KeyRotation {
 public static void main(String[] args)throws Exception{
  Path dir=Files.createTempDirectory("campus-test-");
  Path file=dir.resolve("key-openai");
  try{
   System.setProperty("user.home",dir.toString());
   file=Files.createDirectory(dir.resolve(".zhixing-campus")).resolve("key-openai");
   assert !CloudGateway.configured();
   Files.writeString(file,"test-first");
   assert CloudGateway.configured();
   assert CloudGateway.info().get("lastSuccess").equals(0L);
   var req=CloudGateway.request(Map.of("model",CloudGateway.model,"messages",java.util.List.of()));
   CloudGateway.verified(req);
   assert (long)CloudGateway.info().get("lastSuccess")>0;
   Files.writeString(file,"test-next");
   assert CloudGateway.info().get("lastSuccess").equals(0L);
   assert !CloudGateway.info().toString().contains("test-next");
   Files.delete(file);
   assert !CloudGateway.configured();
   System.out.println("PASS offline fixture: add / state / rotate / remove");
  }finally{Files.deleteIfExists(file);Files.deleteIfExists(dir.resolve(".zhixing-campus"));Files.deleteIfExists(dir);}
 }
}

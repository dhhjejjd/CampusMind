package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.util.*;
public class CheckCloud {
 public static void main(String[] a)throws Exception{
  boolean o=CloudGateway.responses;
  if(!CloudGateway.configured())throw new AssertionError();
  var req=CloudGateway.request(Map.of("model",CloudGateway.model,"messages",List.of(Map.of("role","system","content","test"),Map.of("role","user","content","hello")),"response_format",Map.of("json_schema",Map.of("name","read_tool","schema",Map.of("type","object")))));
  assert req.uri().getScheme().equals("https");
  assert req.headers().firstValue("Authorization").orElse("").equals("Bearer fixture");
  assert "OK".equals(CloudGateway.content(o?"{\"output\":[{\"content\":[{\"type\":\"output_text\",\"text\":\"OK\"}]}]}":"{\"choices\":[{\"message\":{\"content\":\"OK\"}}]}"));
  assert "A".equals(CloudGateway.delta(o?"{\"type\":\"response.output_text.delta\",\"delta\":\"A\"}":"{\"choices\":[{\"delta\":{\"content\":\"A\"}}]}"));
  assert CloudGateway.delta(o?"{\"type\":\"response.completed\"}":"[DONE]")==null;
  System.out.println(CloudGateway.provider+" offline PASS");
 }
}

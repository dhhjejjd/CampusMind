package campus.web;

import campus.access.Identity;
import campus.agent.AgentWorkflowService;
import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.util.*;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/agent-workflows")
public class AgentWorkflowController {
    private final AgentWorkflowService workflows;
    public AgentWorkflowController(AgentWorkflowService workflows){this.workflows=workflows;}

    @GetMapping
    public Map<String,Object> list(@AuthenticationPrincipal Identity.User user,HttpServletRequest request)throws Exception{
        personal(user,request);
        return Map.of("workflows",workflows.list(user),"confirmationRequired",true);
    }
    @PostMapping
    public Map<String,Object> preview(@AuthenticationPrincipal Identity.User user,HttpServletRequest request)throws Exception{
        personal(user,request);
        return workflows.preview(user,body(request),request);
    }
    @PostMapping("/parse")
    public Map<String,Object> parse(@AuthenticationPrincipal Identity.User user,HttpServletRequest request)throws Exception{
        personal(user,request);
        JsonNode body=body(request);
        if(!body.isObject()||body.size()!=1||!body.path("utterance").isTextual())
            throw new IllegalArgumentException("请求必须且只能包含 utterance 字符串");
        String utterance=body.path("utterance").asText().strip();
        if(utterance.length()<2||utterance.length()>300)
            throw new IllegalArgumentException("utterance 长度须为 2 至 300 字");
        return workflows.parse(user,utterance,request);
    }
    @PostMapping("/{action:confirm|undo}")
    public Map<String,Object> transition(@PathVariable("action") String action,@AuthenticationPrincipal Identity.User user,
                                         HttpServletRequest request)throws Exception{
        personal(user,request);
        JsonNode body=body(request);
        if(!body.isObject()||body.size()!=2||!body.path("id").isTextual()||!body.path("expectedRevision").isIntegralNumber())
            throw new IllegalArgumentException("确认或撤回必须且只能提供 id 与 expectedRevision");
        UUID id;
        try{id=UUID.fromString(body.path("id").asText());}catch(IllegalArgumentException bad){throw new IllegalArgumentException("工作流标识无效");}
        int revision=body.path("expectedRevision").asInt(-1);
        if(revision<1)throw new IllegalArgumentException("版本号无效");
        return action.equals("confirm")?workflows.confirm(user,id.toString(),revision,request)
            :workflows.undo(user,id.toString(),revision,request);
    }
    private static JsonNode body(HttpServletRequest request)throws Exception{
        byte[] raw=request.getInputStream().readNBytes(65537);
        if(raw.length>65536)throw new IllegalArgumentException("请求体过大");
        if(raw.length==0)throw new IllegalArgumentException("缺少 JSON 请求体");
        try{return HttpSupport.json.readTree(raw);}catch(Exception invalid){throw new IllegalArgumentException("JSON 格式无效");}
    }
    private static void personal(Identity.User user,HttpServletRequest request){
        HttpSupport.allow(user!=null&&"student".equals(user.role())&&user.scope().isEmpty()&&
            user.uid().equals(user.effective())&&request.getHeader("X-Campus-Grant")==null);
    }
    @ExceptionHandler(SecurityException.class)
    ResponseEntity<Map<String,Object>> denied(){return error(403,"只能使用本人学生账号执行该工作流");}
    @ExceptionHandler(IllegalArgumentException.class)
    ResponseEntity<Map<String,Object>> invalid(IllegalArgumentException ex){return error(400,ex.getMessage());}
    @ExceptionHandler(AgentWorkflowService.Conflict.class)
    ResponseEntity<Map<String,Object>> conflict(AgentWorkflowService.Conflict ex){return error(ex.status,ex.getMessage());}
    private static ResponseEntity<Map<String,Object>> error(int status,String message){
        return ResponseEntity.status(status).body(Map.of("error",message,"code","AGENT_WORKFLOW_REJECTED"));
    }
}

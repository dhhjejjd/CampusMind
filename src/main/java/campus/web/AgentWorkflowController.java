package campus.web;

import campus.access.Identity;
import campus.agent.AgentWorkflowService;
import campus.infra.HttpSupport;
import campus.schedule.AgentProactiveRiskRadar;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.util.*;
import java.util.regex.Pattern;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/agent-workflows")
public class AgentWorkflowController {
    // A bare imperative can place the room beyond the parser's short "预约…自习" window.
    // Only expand a complete, single-room command. Leave other clauses and questions intact.
    private static final Pattern DIRECT_ROOM_REQUEST = Pattern.compile(
        "预约\\s*(?:今天|明天|后天|大后天|(?:周|星期|礼拜)[一二三四五六日天])\\s*"
        + "(?:早上|上午|中午|下午|傍晚|晚上)?\\s*"
        + "[零〇一二两三四五六七八九十0-9]{1,3}\\s*点\\s*(?:到|至)\\s*"
        + "[零〇一二两三四五六七八九十0-9]{1,3}\\s*点\\s*"
        + "(?:图书馆东馆|图书馆总馆|南教楼|讲堂群)?\\s*(?:自习室|自习教室|空闲教室|空教室)[。！!]?");
    private final AgentWorkflowService workflows;
    private final AgentProactiveRiskRadar riskRadar;

    @Autowired
    public AgentWorkflowController(AgentWorkflowService workflows, AgentProactiveRiskRadar riskRadar){
        this.workflows=workflows;
        this.riskRadar=riskRadar;
    }
    public AgentWorkflowController(AgentWorkflowService workflows){this(workflows,null);}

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
    @GetMapping("/daily-briefing")
    public Map<String,Object> dailyBriefing(@AuthenticationPrincipal Identity.User user,
                                            HttpServletRequest request) throws Exception {
        personal(user, request);
        var payload = new LinkedHashMap<String,Object>(workflows.dailyBriefing(user));
        if (riskRadar != null) payload.putAll(riskRadar.inspect(user));
        return payload;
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
        if (DIRECT_ROOM_REQUEST.matcher(utterance).matches()) utterance = "帮我" + utterance;
        return workflows.parse(user,utterance,request);
    }
    private static final int IMAGE_LIMIT = 5 * 1024 * 1024;

    @PostMapping("/parse-image")
    public Map<String,Object> parseImage(@AuthenticationPrincipal Identity.User user,
                                         HttpServletRequest request) throws Exception {
        personal(user, request);
        var image = readImage(request);
        return workflows.parseImage(user, image.data(), image.type(), request);
    }

    @PostMapping("/proof-text")
    public Map<String,String> proofText(@AuthenticationPrincipal Identity.User user,
                                         HttpServletRequest request) throws Exception {
        personal(user, request);
        var image = readImage(request);
        return workflows.proofText(image.data(), image.type());
    }

    private record Image(byte[] data, String type) {}

    private static Image readImage(HttpServletRequest request) throws java.io.IOException {
        String mediaType = Objects.toString(request.getContentType(), "").split(";", 2)[0].strip().toLowerCase(Locale.ROOT);
        if (!Set.of("image/png", "image/jpeg", "image/webp").contains(mediaType))
            throw new IllegalArgumentException("仅支持 PNG、JPEG 或 WebP 图片");
        if (request.getContentLengthLong() > IMAGE_LIMIT) throw new IllegalArgumentException("图片不能超过 5 MiB");
        byte[] image = request.getInputStream().readNBytes(IMAGE_LIMIT + 1);
        if (image.length == 0 || image.length > IMAGE_LIMIT) throw new IllegalArgumentException("图片为空或超过 5 MiB");
        return new Image(image, mediaType);
    }

    @GetMapping("/items/{id}")
    public Map<String,Object> item(@PathVariable("id") String id,
                                    @AuthenticationPrincipal Identity.User user, HttpServletRequest request) throws Exception {
        personal(user, request);
        return workflows.item(user, identifier(id));
    }

    @GetMapping("/batches/{batchId}")
    public Map<String,Object> batch(@PathVariable("batchId") String batchId,
                                    @AuthenticationPrincipal Identity.User user, HttpServletRequest request) throws Exception {
        personal(user, request);
        return workflows.batch(user, identifier(batchId));
    }

    @PostMapping("/batches/{batchId}/confirm")
    public Map<String,Object> confirmBatch(@PathVariable("batchId") String batchId,
                                           @AuthenticationPrincipal Identity.User user,
                                           HttpServletRequest request) throws Exception {
        personal(user, request);
        String id = identifier(batchId);
        JsonNode body = body(request);
        if (!body.isObject() || body.size() != (body.has("selectedIds") ? 2 : 1))
            throw new IllegalArgumentException("批量确认只接受 expectedRevision 与 selectedIds");
        int revision = revision(body);
        List<String> selected = null;
        if (body.has("selectedIds")) {
            JsonNode ids = body.get("selectedIds");
            if (!ids.isArray() || ids.isEmpty() || ids.size() > 3)
                throw new IllegalArgumentException("请勾选 1 至 3 个子动作");
            selected = new ArrayList<>();
            for (JsonNode child : ids) selected.add(identifier(child.textValue()));
        }
        return workflows.confirmBatch(user, id, revision, selected, request);
    }

    @PostMapping("/{action:confirm|undo}")
    public Map<String,Object> transition(@PathVariable("action") String action,
                                         @AuthenticationPrincipal Identity.User user,
                                         HttpServletRequest request) throws Exception {
        personal(user, request);
        JsonNode body = body(request);
        if (!body.isObject() || body.size() != 2 || !body.path("id").isTextual())
            throw new IllegalArgumentException("确认或撤回必须且只能提供 id 与 expectedRevision");
        String id = identifier(body.get("id").textValue());
        int revision = revision(body);
        return action.equals("confirm") ? workflows.confirm(user, id, revision, request)
            : workflows.undo(user, id, revision, request);
    }

    private static int revision(JsonNode body) {
        var value = body.path("expectedRevision");
        if (!value.isIntegralNumber() || !value.canConvertToInt() || value.intValue() < 1)
            throw new IllegalArgumentException("必须提供有效的 expectedRevision 版本号");
        return value.intValue();
    }

    private static String identifier(String value) {
        if (value == null || !value.matches("(?i)[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"))
            throw new IllegalArgumentException("工作流标识无效");
        return value.toLowerCase(Locale.ROOT);
    }

    private static JsonNode body(HttpServletRequest request)throws Exception{
        byte[] raw=request.getInputStream().readNBytes(65537);
        if(raw.length>65536)throw new IllegalArgumentException("请求体过大");
        if(raw.length==0)throw new IllegalArgumentException("缺少 JSON 请求体");
        try {
            var tree = HttpSupport.json.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY)
                .with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS).readTree(raw);
            if (tree != null) return tree;
        } catch (java.io.IOException invalid) {
            throw new IllegalArgumentException("JSON 格式无效");
        }
        throw new IllegalArgumentException("缺少 JSON 请求体");
    }
    private static void personal(Identity.User user,HttpServletRequest request){
        HttpSupport.allow(user!=null&&"student".equals(user.role())&&"".equals(user.scope())&&
            user.uid()!=null&&!user.uid().isBlank()&&
            user.uid().equals(user.effective())&&request.getHeader("X-Campus-Grant")==null);
    }
    @ExceptionHandler(SecurityException.class)
    ResponseEntity<Map<String,Object>> denied(){return error(403,"只能使用本人学生账号执行该工作流");}
    @ExceptionHandler(IllegalArgumentException.class)
    ResponseEntity<Map<String,Object>> invalid(IllegalArgumentException ex){return error(400,ex.getMessage());}
    @ExceptionHandler(AgentWorkflowService.Conflict.class)
    ResponseEntity<Map<String,Object>> conflict(AgentWorkflowService.Conflict ex){return error(ex.status,ex.getMessage());}
    @ExceptionHandler(AgentWorkflowService.Unavailable.class)
    ResponseEntity<Map<String,Object>> unavailable(AgentWorkflowService.Unavailable ex){return error(ex.status,ex.getMessage());}
    private static ResponseEntity<Map<String,Object>> error(int status,String message){
        return ResponseEntity.status(status).body(Map.of("error",message,"code","AGENT_WORKFLOW_REJECTED"));
    }
}

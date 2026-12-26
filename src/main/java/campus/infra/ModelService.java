package campus.infra;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.net.URI;

// Deployment configuration only. Request parameters cannot select the inference server.
public final class ModelService {
    public static String model(){
        return System.getProperty("campus.localModel", System.getenv().getOrDefault("CAMPUS_MODEL", "disabled"));
    }
    public static URI generationEndpoint(){
        URI base=URI.create(System.getenv().getOrDefault("CAMPUS_MODEL_BASE", ""));
        if(base.getHost()==null || !java.util.Set.of("http","https").contains(base.getScheme())
            || base.getRawUserInfo()!=null || base.getQuery()!=null || base.getFragment()!=null)
            throw new IllegalArgumentException("模型服务地址配置无效");
        return URI.create(base.toString().replaceAll("/+$","")+"/api/generate");
    }
}

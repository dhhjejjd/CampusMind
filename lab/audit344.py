"""Static regression guard for the cross-stack audit hardening batch."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def text(relative):
    return (ROOT / relative).read_text("utf-8")


booking = text("src/main/java/campus/BookingController.java")
assert "eligibility.check(u.uid())" in booking
assert booking.index("eligibility.check(u.uid())") < booking.index("tx.execute(")

security = text("src/main/java/campus/CampusSecurity.java")
assert '.requestMatchers("/api/**","/compat/**").authenticated()' in security
assert ".jsp" not in security
assert '"/api/rounds","/compat/room"' not in security
assert "ipv4InCidr" in security and "i == hops.length" not in security

ai = text("ai-service/app.py")
ai_runtime = text("ai-service/app_runtime.py")
assert '"http://gateway/api/auth/me,' in ai_runtime
stream = ai[ai.index("def stream():"):ai.index("return StreamingResponse(stream()")]
assert stream.index("knowledge.verify_streaming_segment") < stream.index('yield event("delta"')
assert stream.index("verified=knowledge.verify_answer") < stream.index('yield event("done",verified)')
assert "supplied=internal if internal else" in ai_runtime

gateway = text("src/main/java/campus/AiController.java")
assert 'request.header("X-Internal-Token",internal)' in gateway
assert 'setRequestProperty("X-Internal-Token",internal)' in gateway

compose = text("compose.yaml")
assert compose.count('INTERNAL_API_TOKEN: "${INTERNAL_API_TOKEN:?generate private env}"') >= 2
assert 'TTS_MODEL_SHA256: "${TTS_MODEL_SHA256:-cb2ce4ca1f5a36a7b23ae48f0651ce2c854c331ef7a804e5c5dc643d0f74f0e2}"' in compose
assert 'TTS_CONFIG_SHA256: "${TTS_CONFIG_SHA256:-e1ec027b7065959643c1463705398d413ed4fdaa626d7d8ef1d12ab87e9a0320}"' in compose
assert 'TTS_MODEL_URL: "${TTS_MODEL_URL:-https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/xiao_ya/medium/zh_CN-xiao_ya-medium.onnx}"' in compose
assert 'TTS_CONFIG_URL: "${TTS_CONFIG_URL:-https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/xiao_ya/medium/zh_CN-xiao_ya-medium.onnx.json}"' in compose
assert 'TTS_REQUIRE_SHA256: "${TTS_REQUIRE_SHA256:-1}"' in compose
env_builder = text("lab/create_env.py")
assert "'INTERNAL_API_TOKEN'" in env_builder
assert "ipv4_address: 172.30.0.10" not in compose
assert 'CAMPUS_TRUSTED_PROXY_IPS: "${CAMPUS_TRUSTED_PROXY_IPS:-127.0.0.1,::1,172.30.0.0/24}"' in compose
assert "subnet: ${CAMPUS_SUBNET:-172.30.0.0/24}" in compose
assert "172.16.0.0/12" not in compose

import yaml

def _mib(raw):
    text_val = str(raw).strip().lower()
    if text_val.endswith("g"):
        return int(float(text_val[:-1]) * 1024)
    if text_val.endswith("m"):
        return int(text_val[:-1])
    raise AssertionError(f"unexpected mem_limit unit: {raw}")

full_cfg = yaml.safe_load(compose)
assert len(full_cfg["services"]) == 18
full_budget = sum(_mib(s["mem_limit"]) for s in full_cfg["services"].values() if "mem_limit" in s)
assert full_budget == 5808, f"expected 5808 MiB full budget, got {full_budget}"
assert full_cfg["networks"]["aistore"] == {"internal": True}
assert full_cfg["services"]["web1"]["image"] == "campusmind-web:local"
assert full_cfg["services"]["web2"]["image"] == "campusmind-web:local"
assert full_cfg["services"]["eligibility"]["image"] == "campusmind-web:local"
assert "-XX:+UseSerialGC" in full_cfg["services"]["eligibility"]["command"]
assert full_cfg["services"]["ai-service"]["mem_limit"] == "1024m"
assert full_cfg["services"]["ai-worker"]["mem_limit"] == "768m"
assert full_cfg["services"]["qdrant"]["environment"]["QDRANT__STORAGE__ON_DISK_PAYLOAD"] == "true"

demo_cfg = yaml.safe_load(text("compose.demo.yaml"))
demo_budget = sum(_mib(s["mem_limit"]) for s in demo_cfg["services"].values())
assert demo_budget < 2048, f"expected <2048 MiB demo budget, got {demo_budget}"
assert demo_cfg["networks"]["aistore"] == {"internal": True}

web_dockerfile = text("Dockerfile")
assert "FROM tomcat:10.1.34-jdk21" in web_dockerfile
assert "--mount=type=cache,target=/root/.npm" in web_dockerfile
assert "USER 10001:10001" in web_dockerfile
assert "--interval=2s --timeout=3s --start-period=15s" in web_dockerfile

ai_dockerfile = text("ai-service/Dockerfile")
assert "--mount=type=cache,target=/root/.cache/pip" in ai_dockerfile
assert '"--loop","uvloop","--http","httptools"' in ai_dockerfile
assert "USER 10001" in ai_dockerfile

app_props = text("src/main/resources/application.properties")
assert "spring.threads.virtual.enabled=true" in app_props

# Virtual threads require a JDK 21 runtime even though the Java 17 bytecode
# target remains supported. Keep every setup-java step in the delivery
# workflow aligned with the production image so CI actually exercises them.
def _setup_java_versions(node):
    versions = []
    if isinstance(node, dict):
        if str(node.get("uses", "")).startswith("actions/setup-java@"):
            versions.append(str(node.get("with", {}).get("java-version")))
        for value in node.values():
            versions.extend(_setup_java_versions(value))
    elif isinstance(node, list):
        for value in node:
            versions.extend(_setup_java_versions(value))
    return versions


ci_workflow = yaml.safe_load(text(".github/workflows/ci.yml"))
assert _setup_java_versions(ci_workflow) == ["21", "21"]
for job in ("checks", "integration"):
    assert _setup_java_versions(ci_workflow["jobs"][job]["steps"]) == ["21"], job
assert any("python -B lab/virtual_threads.py" in step.get("run", "")
           for step in ci_workflow["jobs"]["checks"]["steps"])
assert "RUN java /tmp/ConfigureTomcat.java /usr/local/tomcat/conf/server.xml" in web_dockerfile

launcher_cmd = text("CampusMind-一键启动.cmd")
assert "\nset CAMPUS_ENABLE_FACE=1\n" not in launcher_cmd.replace("\r\n", "\n")
assert "if not defined CAMPUS_ENABLE_FACE" in launcher_cmd

nginx = text("nginx.conf")
assert "proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;" in nginx
assert "proxy_set_header X-Real-IP $remote_addr;" in nginx

android = text("android/src/Api.java")
assert "ReentrantReadWriteLock()" in android
assert "if(!write.tryLock())return;" in android
assert "synchronized" not in android
assert "exchangeLocked(FORM,\"/api/auth/refresh\"" in android

http = text("ui/src/http.ts")
assert "objectTag(data)" in http
assert "c.data.size" not in http

print("PASS audit344 transaction, auth, proxy, internal token, stream, Android and upload guards")

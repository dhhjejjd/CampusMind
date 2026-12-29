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

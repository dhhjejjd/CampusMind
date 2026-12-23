"""Keep cloud model callers on CloudGateway's shared synchronous transports."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = ROOT / "src/main/java/campus"
gateway = (source / "CloudGateway.java").read_text("utf-8")
assert gateway.count("HttpClient.newBuilder()") == 1
assert gateway.count("HttpRequest.newBuilder") == 1
assert "CLIENT.send" in gateway
assert "HttpResponse.BodyHandlers.ofString" in gateway
assert "HttpResponse.BodyHandlers.ofInputStream" in gateway
assert "DEFAULT_TIMEOUT=Duration.ofSeconds(75)" in gateway

callers = (
    "StudentChat.java",
    "WorkAssistant.java",
    "HelpDiagnosis.java",
    "NoticeDraftController.java",
    "JourneyIntent.java",
)
for relative in callers:
    text = (source / relative).read_text("utf-8")
    for forbidden in ("HttpClient", "HttpRequest", "BodyHandlers"):
        assert forbidden not in text, f"{relative}: {forbidden}"
    assert "CloudGateway.sendString(" in text, relative
    assert "CloudGateway.request(" in text, relative

for relative in ("HelpDiagnosis.java", "NoticeDraftController.java", "JourneyIntent.java"):
    text = (source / relative).read_text("utf-8")
    assert "Duration.ofSeconds(15)" in text, relative

student = (source / "StudentChat.java").read_text("utf-8")
assert "CloudGateway.sendStream(CloudGateway.request(" in student
assert "JourneyIntent.resolve(text)" in student
print("PASS cloud string and streaming calls share CloudGateway transports")

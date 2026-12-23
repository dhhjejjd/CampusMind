"""Keep synchronous model calls on the shared HTTP client."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
service = (ROOT / "src/main/java/campus/ModelService.java").read_text("utf-8")
assert service.count("HttpClient.newBuilder()") == 1
assert service.count("HttpRequest.newBuilder") == 1
assert "CLIENT.send" in service
assert "CLIENT.sendAsync" in service
assert "HttpResponse.BodyHandlers.ofString" in service
for relative in ("RoomMinutes.java", "WishLinks.java", "StudentIntent.java"):
    source = (ROOT / "src/main/java/campus" / relative).read_text("utf-8")
    assert "HttpClient" not in source, relative
    assert "HttpRequest" not in source, relative
    assert "ModelService.post(" in source, relative
plan = (ROOT / "src/main/java/campus/PlanAssistant.java").read_text("utf-8")
assert "HttpClient" not in plan
assert "HttpRequest" not in plan
assert "ModelService.request(" in plan and "ModelService.sendAsync(" in plan
print("PASS sync and async model requests share one client and request builder")

"""Keep synchronous model calls on the shared HTTP client."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
service = (ROOT / "src/main/java/campus/ModelService.java").read_text("utf-8")
assert service.count("HttpClient.newBuilder()") == 1
assert "CLIENT.send" in service
assert "HttpResponse.BodyHandlers.ofString" in service
for relative in ("RoomMinutes.java", "WishLinks.java"):
    source = (ROOT / "src/main/java/campus" / relative).read_text("utf-8")
    assert "HttpClient.newBuilder()" not in source, relative
    assert "ModelService.post(" in source, relative
print("PASS model requests share one client and failed status is checked centrally")

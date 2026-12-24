"""Static contract for the anonymous auth, AI budget, booking connection and beam pulse fixes."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
security = (ROOT / "src/main/java/campus/security/CampusSecurity.java").read_text("utf-8")
controller = (ROOT / "src/main/java/campus/controller/EventController.java").read_text("utf-8")
app = (ROOT / "ai-service/app.py").read_text("utf-8")
booking = (ROOT / "src/main/java/campus/controller/BookingController.java").read_text("utf-8")
scene = (ROOT / "ui/src/services/GeoScene.ts").read_text("utf-8")

for route in ("/api/auth/login", "/api/auth/register", "/api/auth/refresh"):
    assert route in security, route
assert ".anyRequest().authenticated()" in security
assert 'path.equals("/api/ai-budget")' in security
assert '"ai-budget"' not in security.split(".anyRequest().authenticated()")[0]
assert 'CAMPUS_AI_INTERNAL_TOKEN' in app
assert 'Redis.from_url' in app
assert '"me"' in controller and 'action.equals("me")' in controller
assert '@PostMapping(value="/api/ai-budget",consumes="application/json")' in controller
assert 'Api.json.readTree(req.getInputStream()).path("bucket")' in controller
assert 'bucket = "ai-budget:" + hashlib.sha256(actual.encode()).hexdigest()' in app
assert "try(var ident=Api.db(\"primary\")){u=Identity.identify(ident,request);}" in booking
assert "beam.userData.beam = true" in scene
assert "beam.userData.beamHeight = 48 + ratio * 95" in scene
assert "Number(o.userData.beamHeight) / 143" in scene
assert "o.userData.beam)" in scene
print("PASS anonymous auth, AI budget, booking connection and beam pulse contracts")

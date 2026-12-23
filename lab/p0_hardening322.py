"""Static gates for the P0 blind-review and runtime hardening batch."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
blind = (ROOT / "competition/blind-review/check.py").read_text("utf-8")
for path in ("src", "ui", "ai-service", "android", "competition", "docs"):
    assert f'"{path}"' in blind
for suffix in (".java", ".py", ".ts", ".vue", ".js", ".yaml"):
    assert f'"{suffix}"' in blind
for term in ("中石大", "石大", "UPC", "青岛", "黄岛", "github_pat_", "eyJ", "password"):
    assert term in blind

app = (ROOT / "ai-service/app.py").read_text("utf-8")
assert "identity_client: httpx.AsyncClient | None = None" in app
assert "await client.aclose()" in app
assert "async with httpx.AsyncClient" not in app
assert 'logger.exception("request failed", extra={"request_id": trace})' in app
assert "CREATE TABLE IF NOT EXISTS doc_meta" not in app
assert "CREATE TABLE IF NOT EXISTS doc_meta" in (ROOT / "ai-service/store.py").read_text("utf-8")

cards = (ROOT / "src/main/java/campus/agent/AgentActionCards.java").read_text("utf-8")
assert 'card.put("requiresConfirmation", safe.stream().anyMatch(' in cards
ui = (ROOT / "ui/src/services/actionCards.ts").read_text("utf-8")
assert "typeof c.requiresConfirmation !== 'boolean'" in ui
assert "expected.some(([, , , confirm]) => confirm)" in ui
assert "action confirmation must be boolean" in cards
assert (ROOT / "ui/tests/actionCards.cjs").is_file()
print("PASS P0 blind-review, AI runtime and action-card contracts")

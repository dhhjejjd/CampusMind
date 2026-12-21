"""Static competition gate. Prevents the demo checklist from overstating evidence."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = (ROOT / "docs/COMPETITION-NEXT-PLAN.md").read_text(encoding="utf-8")

def main():
    required = [
        "情境校园 Agent", "requiresConfirmation", "facts", "Android 真机", "待验证",
        "已撤回其性能比较", "TRIAL270.md", "不能证明模型优于规则",
    ]
    missing = [item for item in required if item not in PLAN]
    if missing:
        raise SystemExit("missing competition guard: " + ", ".join(missing))
    if "已完成教学效果" in PLAN or "已完成 Android 真机" in PLAN:
        raise SystemExit("unsupported completion claim")
    print(f"PASS competition gate: {len(required)} claims are scoped and evidence-aware")

if __name__ == "__main__":
    main()

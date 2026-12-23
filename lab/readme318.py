"""Keep the competition-facing README factually aligned with the current repository."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
readme = (ROOT / "README.md").read_text("utf-8")
for required in (
    "# 知行校园 · CampusMind",
    "AI融入日常",
    "## 核心体验",
    "今日副驾驶",
    "Action Card",
    "## 系统架构",
    "## 30 秒本地启动（Windows）",
    "## 可信 Agent 边界",
    "## 验证与边界",
    "## 盲审与匿名导出",
    "competition/daily-ai/README.md",
    "docs/credits.md",
    "LICENSE",
):
    assert required in readme, required
for stale in (
    "WAR SHA-256",
    "真实刷脸仍需 Docker",
    "唐岛湾校区课程提交版",
    "中国石油大学",
    "upc.edu.cn",
):
    assert stale not in readme, stale
assert (ROOT / "CampusMind-一键启动.cmd").is_file()
for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", readme):
    if target.startswith(("http://", "https://", "#")):
        continue
    path = target.split("#", 1)[0]
    if path:
        assert (ROOT / path).exists(), target
print("PASS README matches current entry points, evidence links and anonymous-export boundary")

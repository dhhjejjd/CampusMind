"""Validate jury navigation links and the evidence boundaries in the value brief."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
NAVIGATION = "docs/INDEX.md"
VALUE_BRIEF = "competition/BUSINESS_VALUE.md"
HEADER = ["编号", "价值问题", "现有证据", "状态", "可支持的结论"]
STATUSES = ("实测", "合成", "估算", "待验证", "阻断")
SCOPE_WORDS = {
    "实测": ("本地", "隔离"),
    "合成": ("合成",),
    "估算": ("估算",),
    "待验证": ("待验证", "尚不能", "不能"),
    "阻断": ("阻断", "不能", "须待", "尚无"),
}
REQUIRED_BOUNDARIES = (
    "没有获准的真实机构成本、合同、收入或教学效果结论",
    "合成、模拟和估算不能外推为真实用户效果",
)
OVERCLAIMS = re.compile(
    r"已证明|真实生产效果|真实学习效果|已产生收入|已经盈利|保证节省|商业成功"
)
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _evidence_rows(text: str) -> list[dict[str, str]]:
    lines = text.splitlines()
    try:
        start = next(
            index
            for index, line in enumerate(lines)
            if line.startswith("|") and _cells(line) == HEADER
        )
    except StopIteration as error:
        raise ValueError("missing evidence status table") from error
    if start + 1 >= len(lines):
        raise ValueError("evidence status table has no separator")
    separator = _cells(lines[start + 1])
    if len(separator) != len(HEADER) or any(
        not re.fullmatch(r":?-{3,}:?", item) for item in separator
    ):
        raise ValueError("invalid evidence status table separator")
    rows = []
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        cells = _cells(line)
        if len(cells) != len(HEADER):
            raise ValueError("evidence status row must have five cells")
        rows.append(dict(zip(HEADER, cells)))
    if not rows:
        raise ValueError("evidence status table has no rows")
    return rows


def _validate_claims(text: str) -> tuple[int, dict[str, int]]:
    compact = re.sub(r"\s+", "", text)
    for phrase in REQUIRED_BOUNDARIES:
        if phrase not in compact:
            raise ValueError("missing evidence boundary: " + phrase)
    rows = _evidence_rows(text)
    seen = set()
    counts = {status: 0 for status in STATUSES}
    for row in rows:
        identifier = row["编号"]
        if not re.fullmatch(r"V[1-9][0-9]*", identifier) or identifier in seen:
            raise ValueError("invalid or duplicate evidence identifier")
        seen.add(identifier)
        if any(not row[key] for key in HEADER):
            raise ValueError("empty evidence status field")
        status = row["状态"]
        if status not in STATUSES:
            raise ValueError("unknown evidence status: " + status)
        counts[status] += 1
        conclusion = row["可支持的结论"]
        if OVERCLAIMS.search(conclusion):
            raise ValueError("unsupported promotional claim: " + identifier)
        if not any(word in conclusion for word in SCOPE_WORDS[status]):
            raise ValueError("conclusion exceeds evidence scope: " + identifier)
    missing = [status for status in STATUSES if not counts[status]]
    if missing:
        raise ValueError("missing evidence status: " + ", ".join(missing))
    return len(rows), counts


def _local_links(source: Path, text: str, root: Path) -> int:
    count = 0
    for raw in LINK.findall(text):
        target = raw.strip()
        if target.startswith("<") and ">" in target:
            target = target[1 : target.index(">")]
        else:
            target = target.split(maxsplit=1)[0]
        if not target or target.startswith("#") or SCHEME.match(target):
            continue
        path = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not path:
            continue
        if path.startswith("/"):
            raise ValueError("root-relative link is ambiguous: " + target)
        resolved = (source.parent / path).resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError("link escapes repository: " + target)
        if not resolved.is_file():
            raise ValueError("missing local link: " + target)
        count += 1
    return count


def validate(root: Path = ROOT) -> dict[str, object]:
    root = root.resolve()
    navigation = root / NAVIGATION
    value_brief = root / VALUE_BRIEF
    for path in (navigation, value_brief):
        if not path.is_file():
            raise ValueError("missing document: " + path.relative_to(root).as_posix())
    link_count = sum(
        _local_links(path, path.read_text("utf-8"), root)
        for path in (navigation, value_brief)
    )
    row_count, counts = _validate_claims(value_brief.read_text("utf-8"))
    return {
        "documents": 2,
        "local_links": link_count,
        "evidence_rows": row_count,
        "status_counts": counts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        report = validate(args.root)
    except (OSError, UnicodeError, ValueError) as error:
        print("FAIL", error, file=sys.stderr)
        return 1
    print(
        "PASS",
        report["documents"],
        "documents,",
        report["local_links"],
        "local links,",
        report["evidence_rows"],
        "evidence rows,",
        report["status_counts"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

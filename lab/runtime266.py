"""Validate and classify evidence without promoting synthetic or estimated data."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

SCHEMA = "campus-evidence-v2"
STATES = ("measured", "estimated", "pending", "skipped")
EVIDENCE_CLASSES = (
    "production_observation",
    "local_measurement",
    "synthetic_evaluation",
    "mock_contract",
    "model_estimate",
)
REPRODUCIBLE_CLASSES = {"local_measurement", "synthetic_evaluation", "mock_contract"}
METRIC_FIELDS = {"name", "state", "value", "unit", "evidence_class", "source", "command"}
TOP_FIELDS = {"schema", "commit", "environment", "metrics"}


def _text(value, label, limit=240):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{label} must contain 1 to {limit} characters of text")
    if any(
        ch != "\t" and unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp"}
        for ch in value
    ):
        raise ValueError(f"{label} contains a control character")
    return value.strip()


def _number(value):
    if (
        type(value) not in (int, float)
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError("value must be a finite nonnegative number")
    return value


def validate(manifest):
    """Return a normalized review report; never relabel one evidence class as another."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    unknown = set(manifest) - TOP_FIELDS
    if unknown:
        raise ValueError("unexpected manifest fields: " + ", ".join(sorted(unknown)))
    if manifest.get("schema") != SCHEMA:
        raise ValueError("unsupported evidence schema")
    commit = _text(manifest.get("commit"), "commit", 40)
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("commit must be a 40-character lowercase Git SHA")
    environment = _text(manifest.get("environment"), "environment")
    metrics = manifest.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("metrics must be a non-empty list")

    seen = set()
    rows = []
    for item in metrics:
        if not isinstance(item, dict):
            raise ValueError("each metric must be an object")
        unknown = set(item) - METRIC_FIELDS
        if unknown:
            raise ValueError("unexpected metric fields: " + ", ".join(sorted(unknown)))
        name = _text(item.get("name"), "metric name", 100)
        if name in seen:
            raise ValueError("metric name must be unique")
        seen.add(name)
        state = item.get("state")
        if state not in STATES:
            raise ValueError("metric state is invalid")
        source = _text(item.get("source"), f"{name}.source", 300)
        evidence_class = item.get("evidence_class")
        if evidence_class is not None and evidence_class not in EVIDENCE_CLASSES:
            raise ValueError(f"{name}.evidence_class is invalid")

        row = {"name": name, "state": state, "source": source}
        command = item.get("command")
        if command is not None:
            command = _text(command, f"{name}.command", 500)
        if state in ("measured", "estimated"):
            value = _number(item.get("value"))
            unit = _text(item.get("unit"), f"{name}.unit", 40)
            if evidence_class is None:
                raise ValueError(f"{name}.evidence_class is required")
            if state == "measured" and evidence_class == "model_estimate":
                raise ValueError("a model estimate cannot be labelled measured")
            if state == "estimated" and evidence_class != "model_estimate":
                raise ValueError("estimated metrics must use model_estimate")
            if evidence_class in REPRODUCIBLE_CLASSES:
                if command is None:
                    raise ValueError(f"{name}.command is required")
            row.update(
                value=value,
                unit=unit,
                evidence_class=evidence_class,
                **({"command": command} if command is not None else {}),
            )
        else:
            if "value" in item or "unit" in item:
                raise ValueError(f"{state} metric cannot contain a value or unit")
            if evidence_class is not None:
                row["evidence_class"] = evidence_class
        if command is not None and "command" not in row:
            row["command"] = command
        rows.append(row)

    state_counts = Counter(row["state"] for row in rows)
    evidence_counts = Counter(
        row["evidence_class"]
        for row in rows
        if row["state"] in ("measured", "estimated") and row.get("evidence_class")
    )
    declared_evidence_counts = Counter(
        row["evidence_class"] for row in rows if row.get("evidence_class")
    )
    measures = [row for row in rows if row["state"] == "measured"]
    scopes = {
        "production_observation": [
            r["name"] for r in measures if r["evidence_class"] == "production_observation"
        ],
        "local_execution": [r["name"] for r in measures if r["evidence_class"] == "local_measurement"],
        "synthetic_evaluation": [
            r["name"] for r in measures if r["evidence_class"] == "synthetic_evaluation"
        ],
        "contract_verification": [r["name"] for r in measures if r["evidence_class"] == "mock_contract"],
        "derived_estimate": [
            r["name"] for r in rows if r["state"] == "estimated" and r.get("evidence_class") == "model_estimate"
        ],
    }
    status = (
        "pending_evidence"
        if state_counts["pending"]
        else "ready_for_review"
        if measures
        else "no_measured_evidence"
    )
    return {
        "schema": SCHEMA,
        "commit": commit,
        "environment": environment,
        "metrics": rows,
        "counts": dict(state_counts),
        "evidence_counts": dict(evidence_counts),
        "declared_evidence_counts": dict(declared_evidence_counts),
        "claim_scopes": scopes,
        "status": status,
    }


def _cell(value):
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\t", " ")


def render_markdown(report):
    """Render measured, synthetic, mocked and derived values in separate sections."""
    scope_rows = {
        "production_observation": "真实部署观察",
        "local_measurement": "本地执行测量",
        "synthetic_evaluation": "合成评测",
        "mock_contract": "模拟契约检查",
    }
    lines = [
        "# CampusMind 证据来源报告",
        "",
        f"- 提交：`{report['commit']}`",
        f"- 环境：{_cell(report['environment'])}",
        f"- 状态：`{report['status']}`",
        "",
        "本报告只按来源分组，不自动证明真实性、匿名性、外推性或生产性能。",
    ]
    for evidence_class, title in scope_rows.items():
        lines += [
            "",
            f"## {title}",
            "",
            "|指标|值|单位|来源|复核命令|",
            "|---|---:|---|---|---|",
        ]
        rows = [
            row
            for row in report["metrics"]
            if row["state"] == "measured" and row.get("evidence_class") == evidence_class
        ]
        if rows:
            lines += [
                f"|{_cell(r['name'])}|{r['value']}|{_cell(r['unit'])}|{_cell(r['source'])}|{_cell(r.get('command', '—'))}|"
                for r in rows
            ]
        else:
            lines.append("|—|—|—|无|—|")
    lines += [
        "",
        "## 模型估算（非实测）",
        "",
        "|指标|值|单位|来源|复核命令|",
        "|---|---:|---|---|---|",
    ]
    estimates = [row for row in report["metrics"] if row["state"] == "estimated"]
    if estimates:
        lines += [
            f"|{_cell(r['name'])}|{r['value']}|{_cell(r['unit'])}|{_cell(r['source'])}|{_cell(r.get('command', '—'))}|"
            for r in estimates
        ]
    else:
        lines.append("|—|—|—|无|—|")
    lines += [
        "",
        "## 待采集与跳过",
        "",
        "|指标|状态|申报分类|来源|复核命令|",
        "|---|---|---|---|---|",
    ]
    pending = [row for row in report["metrics"] if row["state"] in ("pending", "skipped")]
    if pending:
        lines += [
            f"|{_cell(r['name'])}|{r['state']}|{_cell(r.get('evidence_class', '—'))}|{_cell(r['source'])}|{_cell(r.get('command', '—'))}|"
            for r in pending
        ]
    else:
        lines.append("|—|—|—|无|—|")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--json", action="store_true", help="emit the normalized JSON report")
    args = parser.parse_args(argv)
    try:
        report = validate(json.loads(args.manifest.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the production planners offline. stdout is one UTF-8 JSON document.

python -B lab/replay198.py
"""

import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src/main/java/campus/service/MixPlanner.java", "src/main/java/campus/service/WishSplit.java",
           "lab/Replay198.java")
METHODS = ("fcfs", "wish_split", "mix")
MASKS = {1: "A", 2: "B", 3: "AB", 6: "B+short", 7: "AB+short"}


def cpu():
    if os.name == "nt":
        try:
            model = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"],
                timeout=12, stderr=subprocess.DEVNULL).decode(errors="replace").strip()
            if model:
                return model
        except (OSError, subprocess.SubprocessError):
            pass
    elif Path("/proc/cpuinfo").is_file():
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or platform.machine()


def execute():
    with tempfile.TemporaryDirectory(prefix="replay198-") as output:
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none", "-d", output,
                        *SOURCES], cwd=ROOT, check=True, timeout=60)
        return subprocess.check_output(["java", "-Dfile.encoding=UTF-8", "-cp", output, "campus.Replay198"],
                                       cwd=ROOT, timeout=90, encoding="utf-8")


def equal_budget(metadata, comparisons, size):
    fields = ("cases", "wish_split_covered", "mix_covered", "mix_minutes",
              "mix_short_seats", "wins", "ties", "losses")
    rows = [dict(zip(fields, v)) for v in json.loads(metadata["budget"])]
    for limit, row in zip((0, 60, 120), rows):
        row["minute_limit_per_case"] = limit
        row["wish_split_minutes"] = limit * row["cases"]
        if row["wins"] + row["ties"] + row["losses"] != row["cases"] or row["mix_minutes"] > row["wish_split_minutes"]:
            raise ValueError("invalid per-budget summary")
    totals = {key: sum(row[key] for row in rows) for key in (*fields, "wish_split_minutes")}
    original = comparisons["wish_split"]
    if (len(rows) != 3 or totals["cases"] != size or totals["losses"] != 0
            or totals["wish_split_covered"] != original["projected_covered"]
            or totals["wish_split_minutes"] != original["projected_teaching_minutes"]):
        raise ValueError("invalid paired budget comparison")
    settings, order, base, mix, minutes = json.loads(metadata["witness"])
    return {
        "rule": "每例独立以上述原双场方案采用的预计授课分钟为上限，零分钟也保留。枚举 A、B、短讲的全部八个资源子集，调用 MixPlanner 求解。按实际启用的非空场次计时，先最大化预计覆盖，再最小化预计授课分钟。结余不跨例使用。",
        "oracle": "逐例检查方案属于逐人穷举可行集合，且预算内没有覆盖更多或同覆盖更省时的方案。原双场本身可行，因此理论上不会输。赢平输只按预计覆盖人数比较。",
        **totals,
        "coverage_difference": totals["mix_covered"] - totals["wish_split_covered"],
        "minutes_saved": totals["wish_split_minutes"] - totals["mix_minutes"],
        "by_minute_limit": rows,
        "positive_example": {
            "sample_case_1_based": settings[0] or None,
            "input": dict(zip(("quorum", "a_capacity", "b_capacity", "overlap",
                               "short_capacity", "reserved_short"), settings[1:])),
            "synthetic_arrival_order": [MASKS[m] for m in order],
            "plans": {"wish_split": base, "mix": mix},
            "minutes": dict(zip(("wish_split", "mix"), minutes))
        },
        "limits": "仅比较尚未安排的需求总覆盖。两方案覆盖的人员可以不同，不能推断原计划所有人都保留名额。未变更任何预约。此离线预算枚举未计入主表 JVM 求解耗时，不代表真人学习收益。"
    }


def report(raw):
    metadata, scenarios, totals, timings = {}, {}, {}, {}
    for line in raw.splitlines():
        key, value = line.split(" ", 1)
        if key == "case":
            name, vectors = value.split(" ", 1)
            inputs, end = json.JSONDecoder().raw_decode(vectors)
            order, end = json.JSONDecoder().raw_decode(vectors, end + 1)
            scenarios[name] = {
                "input": dict(zip(("waiting", "quorum", "a_capacity", "b_capacity", "overlap",
                                   "short_capacity", "reserved_short"), inputs)),
                "synthetic_arrival_order": [MASKS[mask] for mask in order],
                "plans": dict(zip(METHODS, json.loads(vectors[end:])))
            }
        elif key in ("total", "ns"):
            method, values = value.split(" ", 1)
            (totals if key == "total" else timings)[method] = json.loads(values)
        else:
            metadata[key] = value
    seed, size, warm, count, processors = map(int, metadata["setup"].split())
    requests = int(metadata["requests"])
    comparisons = {}
    for name in METHODS:
        covered, short, minutes, fewer = totals[name]
        ns = sorted(timings[name])
        if len(ns) != count or min(ns) <= 0:
            raise ValueError("invalid batch timing")
        comparisons[name] = {
            "projected_covered": covered,
            "projected_uncovered": requests - covered,
            "projected_short_seats": short,
            "projected_teaching_minutes": minutes,
            "cases_below_mix_coverage": fewer,
            "batch_ms": {"median": statistics.median(ns) / 1e6,
                         "p95": ns[math.ceil(count * 0.95) - 1] / 1e6}
        }
    path = [scenarios[k]["plans"]["mix"][3] for k in
            ("two_rooms", "room_b_lost", "short_offered", "one_declines")]
    if len(scenarios) != 10 or path != [6, 4, 6, 5]:
        raise ValueError("unexpected mixed-plan replay")
    return {
        "kind": "synthetic_offline_replay",
        "reproduce": "python -B lab/replay198.py",
        "sources": SOURCES,
        "scope": "只统计尚未安排的独立合成需求。预演不分配个人席位，不更改预约。实际完成、等待和学习效果均未测量。",
        "projected_path": path,
        "plan_fields": ["a", "b", "short", "covered"],
        "eligibility": "A、B 表示本人愿意参加的时段，AB 只计一人。+short 表示另行授权 B 时段的线上短讲。每次仅考虑一名独立且已核准的帮手。",
        "scenarios": scenarios,
        "sample": {
            "generator": "java.util.Random", "seed": seed, "cases": size,
            "ordered_inputs_sha256": metadata["sha256"], "total_requests_across_cases": requests,
            "design": "每例 1–8 人，等概率仅 A、仅 B 或两者都可。能参加 B 者以 1/2 概率另同意短讲。每场上限 2–5，下限 1 至上限。各场地独立以 1/5 概率不可用，两时段以 1/4 概率互斥。短讲容量 0–3，已占名额均匀取 0 至容量。各例独立，不代表校园分布。",
            "oracle": "对每例逐人穷举不安排或任一允许的单项，核验三方案均可行，混合方案达到最大覆盖，原双场达到禁用短讲时的最大覆盖。"
        },
        "comparison": comparisons,
        "equal_budget": equal_budget(metadata, comparisons, size),
        "methods": {
            "fcfs": "合成到达顺序逐人优先选 A、B、短讲。两班互斥时先入座班占用场地。未达下限的班关闭并按原序重排。",
            "wish_split": "屏蔽不可用场地后运行原双场算法。不支持短讲。未拆场时取达到下限且覆盖更多的单场。",
            "mix": "按授权及可用资源汇总后运行混合算法。先最大化不同需求覆盖数，依次减少短讲人数、缩小班额差、优先 A。",
            "minutes": "每开一班按 60 分钟、一次独立短讲按 15 分钟计，含多人时按场计。未计备课、协调和等待。比较时未强制三种方案使用相同的授课分钟。"
        },
        "limitations": [
            "三者读取同一组条件。与双场的覆盖差包括可用短讲这一资源差异，不能归因于算法本身。",
            "flexible_arrive_first 中两名灵活者先到，另两名仅可到 A。贪心先占 A 使后两人无座。",
            "early_b_loses_tie 中两名仅 B 者先到，两名仅 A 者后到。场地互斥且覆盖相同，双场和混合均选 A。班额平衡不能保证等待公平。",
            "没有导入真人固定安排。预占短讲名额从供给中扣除，未建模跨课程、跨时段的个人冲突。不把已约者、改约或签到计作新增覆盖。"
        ],
        "timing": {
            "cpu": cpu(), "jvm": metadata["jvm"], "jvm_available_processors": processors,
            "warmup_batches_per_method": warm, "measured_batches_per_method": count,
            "cases_per_batch": size, "unit": "ms per batch",
            "protocol": "同一 JVM 单线程，轮换三种方法的测量次序，重复同一组输入。System.nanoTime 计入投票汇总和求解，不含数据生成、穷举、启动、数据库或网络。P95 取排序后第 ceil(0.95×批数) 项。耗时受即时编译和主机负载影响。"
        }
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report(execute()), ensure_ascii=False, indent=2))

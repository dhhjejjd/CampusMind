"""Deterministic policy information extraction. No question or answer files."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "ai-service"))
from graph_index import PolicyGraphIndex, extract_structured_triples

# Domain vocabulary, shared by all years and all institutions. Aliases are
# query vocabulary, never inserted into the evidence shown to the reader.
TOPICS = """
国家奖学金 国奖
国家励志奖学金 励志奖学金 国励 志奖
国家助学金 国助 助学金
学业奖学金 学业奖
勤工助学 勤工 勤助 学生工 助学岗
家庭经济困难学生 困难生 困难认定 困难学生
临时岗位 临岗 临工 临时岗
固定岗位 常岗 固定岗
困难补助 临时补助
国家教育考试 国家考试 国考
学术不端 学术失信 学术违规
学位论文 论文作假 博士论文 硕士论文
学术复核 学术评价
学位申请 申请学位
撤销学位 撤位 撤销其学位
学士学位 本科学位 学士
硕士学位 硕士
博士学位 博士
答辩委员会 答辩
辅修专业 辅修
转专业 换专业 转系
转学 跨校转
补考 补测
缓考 延期考试 推迟考试
旷课 缺勤 翘课
缺考 弃考
考试作弊 舞弊
成绩复查 查分 复查成绩
病假 因病请假
事假 因事请假
请假 请假手续
销假 返校报到
续假 延长假期
休学 暂停学业
保留学籍 保留其学籍
复学 恢复学籍
退役 退伍
退学 放弃学籍
毕业证书 毕业证
结业 结业生
重修 重新修读
选课 补选
学分绩点 绩点 GPA
学生宿舍 学生公寓 公寓 宿舍 寝室
退宿 搬离宿舍
处分 违纪
留校察看 留察
书面申诉 申诉
复查结论 复查决定 校内复查
学生申诉处理委员会 申诉委员会 申诉委
省级教育行政部门 省教育厅 省级申诉 省级处理
信息公开 公开信息
个人隐私 隐私
消防安全 消防
实验室安全 实验室
创业 创新创业
注册 报到
录取 入学资格
""".strip().splitlines()
ALIASES = {row.split()[0]: row.split()[1:] for row in TOPICS}
VOCABULARY = {alias: name for name, words in ALIASES.items() for alias in (name, *words)}
ENTITY = re.compile("|".join(map(re.escape, sorted(VOCABULARY, key=len, reverse=True))))
BOUNDARY = re.compile(r"[，,。；;：:、（）()\n]")
LINK = re.compile(r"不得|不予|可以|申请|提出|协调|授予|办理|换发|受理|告知|取得|获得|享受|参加|转为|认定|给予|确认")
MODAL = re.compile(
    r"(不得超过|不得|禁止|严禁|不予|应当|必须|须经|可以|应在|应由|应向|负责(?!人)|有权|"
    r"不低于|不少于|不超过|不高于|按照|包括|分为|授予(?!单位|点|条件|资格)|给予|报送|视为|实行|适用于|"
    r"须办理|应办理|应参加|发给|受理|提出|申请)(?!的)(.{2,90})$"
)
EXCEPT = re.compile(r"(?:但|除[^，。；]{1,35}外|特殊情况|特殊情形|例外|不含|不包括|另有规定)[^。；]{0,80}")
WHEN = re.compile(r"(?:凡|因|对于|如|若|当|在|自|经|符合|有下列|未按)[^；，。]{1,50}(?:的|时|后|前|内|起|者|期间|条件|情况)")
NUMBER = r"(?:[0-9]+(?:\.[0-9]+)?|[一二三四五六七八九十百两]+)"
UNIT = r"(?:个工作日|工作日|小时|个月|学分|学年|学期|学时|周岁|周|元|日|天|年(?!级)|人|名|%|％)"
LIMIT = re.compile(
    rf"(?:\d{{4}}年)?{NUMBER}月{NUMBER}日|{NUMBER}{UNIT}(?:以上|以下)?[至到—-]{NUMBER}{UNIT}(?:以内|以下)?"
    rf"|{NUMBER}(?:[至到—-]{NUMBER})?{UNIT}|(?<=绩点为){NUMBER}"
)


def mentions(text):
    # Preserve mention order, taking the longest alias at each position.
    return [VOCABULARY[m[0]] for m in ENTITY.finditer(text)]


def entity_links(sentence):
    """Connect neighbours only on an explicit enumeration or a short source predicate."""
    spans = list(ENTITY.finditer(sentence))
    for first, second in zip(spans, spans[1:]):
        phrase = sentence[first.end():second.start()]
        if phrase in {"、", "和", "与", "及", "以及", "或", "或者"}:
            phrase = "并列提及"
        elif len(phrase) > 20 or BOUNDARY.search(phrase) or not LINK.search(phrase):
            continue
        yield VOCABULARY[first[0]], phrase, VOCABULARY[second[0]]


def numeric_facts(sentence, topic):
    """Yield only complete labels, never a fixed-width suffix of the previous clause."""
    previous = 0
    subject = topic
    for match in LIMIT.finditer(sentence):
        prefix = sentence[previous:match.start()].rstrip()
        previous = match.end()
        names = mentions(prefix)
        if names:
            subject = names[-1]
        # A colon can introduce a value directly, e.g. "申请时限：3天".
        prefix = re.sub(r"(?:（[^（）]*）|\([^()]*\))\s*为?$", "", prefix.rstrip("：:"))
        label = BOUNDARY.split(prefix)[-1].strip()
        label = re.sub(r"^(?:\d+[.．]|[一二三四五六七八九十]+[.．])\s*", "", label)
        if (len(label) < 2 or label in {"以上", "以下", "以内", "其中", "其他", "并于", "且在", "以上至", "做好"}
                or not re.match(r"[\u3400-\u9fff]", label)):
            continue
        if label.endswith("下") and match[0] in {"一学期", "一学年"}:
            # “下一学期” indicates the next term, not a one-term duration.
            continue
        if sentence[match.end():].startswith("总学时的"):
            # The fraction that follows is the actual limit, not the term itself.
            continue
        yield subject, label, match[0]


def annotate(clause):
    heading = clause.get("policyTitle") or clause["heading"]
    topic = next(iter(mentions(heading)), heading)
    raw = []
    for sentence in re.split(r"[。；\n]", clause["text"]):
        if not sentence:
            continue
        attrs = {key: [s for s in rule.findall(sentence) if balanced(s)]
                 for key, rule in (("conditions", WHEN), ("exceptions", EXCEPT))}
        # A topic shared by two clauses is not a predicate. Keep explicit
        # relations only; the full text remains available to lexical search.
        for part in BOUNDARY.split(sentence):
            modal = MODAL.search(part)
            if modal and not LIMIT.fullmatch(modal[2]):
                local = mentions(part[:modal.start()])
                raw.append(dict(subject=local[-1] if local else topic,
                                relation=modal[1], target=modal[2], **attrs))
        for entity, label, value in entity_links(sentence):
            raw.append(dict(subject=entity, relation=label, target=value, **attrs))
        for entity, label, value in numeric_facts(sentence, topic):
            raw.append(dict(subject=entity, relation=label, target=value, **attrs))
    rows = extract_structured_triples(clause["text"], doc_id=clause["docId"], clause_id=clause["clauseId"],
                                      effective_year=clause["effectiveYear"], raw=raw)
    # Preserve only source phrases in condition/exception attributes. A missing
    # extraction leaves the original clause searchable via BM25.
    seen = set()
    for row in rows:
        if not balanced(row["relation"]) or not balanced(row["target"]):
            continue
        k = (row["subject"], row["relation"], row["target"],
             tuple(row["conditions"]), tuple(row["exceptions"]))
        if k not in seen:
            yield row
            seen.add(k)


def balanced(phrase):
    return all(phrase.count(left) == phrase.count(right) for left, right in ("（）", "()", "《》"))


def read_clauses():
    """Read the exact source rows for provenance checks before enrichment."""
    return [json.loads(s) for s in (HERE / "clauses.jsonl").read_text("utf8").splitlines()]


def build():
    sources = {doc["docId"]: doc for doc in json.loads((HERE / "sources.json").read_bytes())}
    clauses = []
    for row in read_clauses():
        source = sources[row["docId"]]
        clauses.append(dict(row, policyTitle=source["title"], policyScope=source["scope"]))
    facts = [f for row in clauses for f in annotate(row)]
    return PolicyGraphIndex(facts, clauses, aliases=ALIASES)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path, help="new or empty output directory")
    args = p.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    index = build()
    peak = max(map(len, index.by_entity.values()), default=0)
    print(len(index.triples), "edges", len(index.clauses), "clauses", peak, "max degree")
    print("JSON", index.to_json(args.directory/"graph.json"))
    print("SQLite", index.to_sqlite(args.directory/"graph.sqlite"))

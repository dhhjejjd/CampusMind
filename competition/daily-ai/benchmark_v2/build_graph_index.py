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
VOCABULARY = sorted(((alias, name) for name, words in ALIASES.items()
                     for alias in (name, *words)), key=lambda x: -len(x[0]))
MODAL = re.compile(r"(不得|禁止|严禁|不予|应当|必须|须经|可以|应在|应由|应向|负责|有权|不低于|不少于|不超过|不高于|不得超过|按照|包括|分为|授予|给予|报送|视为|实行|适用于|受理|组织|提出|申请|为)([^，。；：、]{2,90})")
EXCEPT = re.compile(r"(?:但|除[^，。；]{1,35}外|特殊情况|特殊情形|例外|不含|不包括|另有规定)[^。；]{0,80}")
WHEN = re.compile(r"(?:凡|因|对于|如|若|当|在|自|经|符合|有下列|未按)[^；，。]{1,50}(?:的|时|后|前|内|起|者|期间|条件|情况)")
LIMIT = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|[一二三四五六七八九十百两]+)(?:个工作日|工作日|小时|个月|学分|学年|学期|学时|周|元|日|天|年|人|名|%)")


def mentions(text):
    # Longest-match first so 助学金 does not duplicate 国家助学金.
    found = []
    for surface, concept in VOCABULARY:
        if surface in text:
            text = text.replace(surface, " ")
            found.append(concept)
    return list(dict.fromkeys(found))


def annotate(clause):
    heading = clause["heading"].split("·")[-1]
    topic = next(iter(mentions(heading)), heading)
    raw = []
    for sentence in re.split(r"[。；\n]", clause["text"]):
        if not sentence:
            continue
        names = mentions(sentence)
        subject = names[0] if names else topic
        attrs = {"conditions": WHEN.findall(sentence), "exceptions": EXCEPT.findall(sentence)}
        if names and topic != subject:
            raw.append(dict(subject=topic, relation="涉及", target=subject, **attrs))
        for concept in names[1:]:
            raw.append(dict(subject=subject, relation="同条涉及", target=concept, **attrs))
        for predicate, target in MODAL.findall(sentence):
            raw.append(dict(subject=subject, relation=predicate, target=target, **attrs))
        for bound in LIMIT.findall(sentence):
            pos = sentence.index(bound)
            rel = sentence[max(0, pos - 12):pos].strip("、，：") or "列明数值"
            raw.append(dict(subject=subject, relation=rel, target=bound, **attrs))
    rows = extract_structured_triples(clause["text"], doc_id=clause["docId"], clause_id=clause["clauseId"],
                                      effective_year=clause["effectiveYear"], raw=raw)
    # Preserve only source phrases in condition/exception attributes. A missing
    # extraction leaves the original clause searchable via BM25.
    seen = set()
    for row in rows:
        k = (row["subject"], row["relation"], row["target"])
        if k not in seen:
            yield row
            seen.add(k)


def build():
    clauses = [json.loads(s) for s in (HERE/"clauses.jsonl").read_text("utf8").splitlines()]
    facts = [f for row in clauses for f in annotate(row)]
    return PolicyGraphIndex(facts, clauses, aliases=ALIASES)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path, help="new or empty output directory")
    args = p.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    index = build()
    print(len(index.triples), "edges", len(index.clauses), "clauses")
    print("JSON", index.to_json(args.directory/"graph.json"))
    print("SQLite", index.to_sqlite(args.directory/"graph.sqlite"))

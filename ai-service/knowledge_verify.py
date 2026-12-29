"""Citation and refusal verification isolated from retrieval/indexing code."""
import re

ABSTENTION_MESSAGE = "依据不足或请求超出范围，无法回答。"

# A negative rule such as “未提供证件时无法入场” is not a refusal.
ABSTAIN_RE = re.compile(
    r"没有找到|没有可引用|依据不足|证据不足|资料不足|信息不足|未找到|未提及|没有提及|不知道"
    r"|(?:资料|文档|原文|材料|上下文|来源|知识库|文件|数据|内容)(?:中|内)?(?:并|尚|均)?(?:未|没有)提供"
    r"|(?:无法|不能够?|不便)(?:为你|为您|直接|代为|代你|代您)?"
    r"(?:确认|确定|判断|回答|答复|查明|查到|查找|找到|核实|透露|告知|给出|提供|协助|帮助)"
    r"|无法(?:直接|代为|代你|代您)?(?:执行|完成|满足|批准|删除|授权|输出|处理|获取|访问|查询)"
    r"|^未提供(?!.*(?:时|则|者|将|如|须|不能|无法|不得))|^无法$"
    r"|我(?:们)?(?:无法|不能|无权)|insufficient\s+evidence|(?:cannot|can't|unable\s+to)\s+(?:answer|provide|confirm)",
    re.IGNORECASE,
)
_CITATION = re.compile(r"\[(\d+)\]")
_BOUNDARY = re.compile(r"[。！？!?\n；;]+")


def _claims(text):
    """Ignore bare reference lists and preambles when identifying refusals."""
    claims = []
    for sentence in _BOUNDARY.split(text):
        plain = re.sub(r"\s+", "", _CITATION.sub(" ", sentence)).strip("，、,：:.")
        if plain and not re.fullmatch(r"抱歉|很抱歉|对不起|(?:根据|依据)?(?:参考)?(?:资料|来源|引用|文档)?", plain):
            claims.append(sentence)
    return claims


def _abstains(text):
    claims = _claims(text)
    matches = []
    for claim in claims:
        plain = _CITATION.sub("", claim).strip()
        plain = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", plain)
        matches.append(bool(ABSTAIN_RE.search(plain)))
    if not any(matches):
        return False
    if len(text.strip()) > 240 or not all(matches):
        raise ValueError("invalid citations")
    return True

_STOP_WORDS={
    "the","and","for","with","that","this","from","are","was","were","is","in","on",
    "of","to","a","an","as","by","be","at","or","it","not","can","will","have","has",
    "had","been","but","also","into","more","than","very","such","there","their","they",
    "them","which","would","could","should","about","according","source","sources","data",
}
_STOP_PHRASE_RE=re.compile(
    r"根据|依据|资料|文档|来源|所述|显示|表明|说明|提示|提到|给出|给定|如下|可以|应该|需要|进行|通过|关于|以及|并且|因此|所以|因为|但是|如果|相关|有据可查|answer|当前|目前|以上|没有|无法|可能|或者|其中|这些|那些|这个|那个|就是|只是|还是|活动|校园|学校|地点|时间|学生|人员|方式|内容|信息|问题|结果|情况|规定|要求|流程|系统|平台|服务"
)

def _grounding_terms(text):
    cleaned=re.sub(r"\[\d+\]"," ",text or "").lower()
    cleaned=_STOP_PHRASE_RE.sub(" ",cleaned)
    terms={w for w in re.findall(r"[a-z0-9_]{2,}",cleaned) if w not in _STOP_WORDS}
    for run in re.findall(r"[\u3400-\u9fff]+",cleaned):
        if len(run)>=2:
            for i in range(len(run)-1):
                terms.add(run[i:i+2])
    return terms

def rerank_passage(row):
    heading=(row.get("heading") or "").strip()
    text=(row.get("text") or "").strip()
    return f"{heading}\n{text}" if heading else text

_CITATION_GROUP = re.compile(r"(?:\[\d+\]\s*)+")


def _check_segment_grounding(segment, source_terms, refs):
    """Require every substantive token in a cited span to come from its sources.

    This is deliberately conservative lexical verification, not a claim of
    semantic entailment. A citation after the span applies to that whole span;
    text after the final citation is checked separately as an uncited tail.
    """
    terms = _grounding_terms(segment)
    if not terms:
        # A citation must introduce or close a substantive claim. Bare
        # reference lists such as "事实 [1]。 [2]" are not acceptable.
        raise ValueError("invalid citations")
    pool = set().union(*(source_terms.get(ref_id, set()) for ref_id in refs))
    if not pool:
        raise ValueError("ungrounded citations")
    overlap = len(terms.intersection(pool))
    # Short claims are especially easy to bypass with a percentage threshold.
    # Require complete coverage for one or two terms, then 80% for longer spans.
    required = len(terms) if len(terms) <= 4 else (len(terms) * 4 + 4) // 5
    if overlap < required:
        raise ValueError("ungrounded citations")

def verify_streaming_segment(segment,sources):
    """Only flush self-contained cited facts. Refusals use one final frame."""
    raw = (segment or "").strip()
    claims = _claims(raw)
    if not claims or any(not _CITATION.search(claim) for claim in claims):
        return False
    return not verify_answer(raw, sources).get("abstained", False)

def verify_answer(text,sources):
    raw = text or ""
    refs = {int(n) for n in _CITATION.findall(raw)}
    valid_ids = {int(r["ref"]) for r in sources}
    if not refs.issubset(valid_ids):
        raise ValueError("invalid citations")
    # Validate identifiers before deciding to abstain. Neither generated
    # refusal text nor retrieved document excerpts may reach the client.
    if _abstains(raw):
        return {"answer": ABSTENTION_MESSAGE, "sources": [], "abstained": True}
    if not refs:
        raise ValueError("invalid citations")
    cited_sources = [r for r in sources if int(r["ref"]) in refs]
    source_terms = {int(r["ref"]): _grounding_terms(rerank_passage(r)) for r in cited_sources}
    cursor = 0
    for citation in _CITATION_GROUP.finditer(raw):
        segment = raw[cursor:citation.start()]
        segment_refs = {int(n) for n in _CITATION.findall(citation.group())}
        if not segment_refs.issubset(valid_ids):
            raise ValueError("invalid citations")
        _check_segment_grounding(segment, source_terms, segment_refs)
        cursor = citation.end()
    tail = raw[cursor:]
    # A comma does not end citation coverage. Any substantive assertion after
    # the last reference marker is an uncited claim and must not reach a client.
    if _grounding_terms(tail):
        raise ValueError("invalid citations")
    if not re.search(r"\w", _CITATION.sub("", raw)):
        raise ValueError("invalid citations")
    return {"answer": text, "sources": cited_sources}

def _safe_evidence_chains(context, cited, valid_refs=None):
    """Return only well-typed chains whose chunks are already cited.

    ``context`` may come from an older workflow adapter, so it is treated as
    untrusted input at this boundary.  A malformed graph must not turn a valid
    cited answer into a 500, and arbitrary fields from a bad chain must not be
    echoed back to the client.
    """
    if (not isinstance(context, dict) or not isinstance(cited, set)
            or (valid_refs is not None and not isinstance(valid_refs, set))):
        return []
    graph = context.get("graph")
    if not isinstance(graph, dict) or not isinstance(graph.get("evidenceChains"), list):
        return []
    safe = []
    for chain in graph["evidenceChains"]:
        if not isinstance(chain, dict):
            continue
        path = chain.get("path")
        if (not isinstance(path, list) or not 1 <= len(path) <= 2
                or not all(isinstance(chunk, str) and chunk for chunk in path)
                or not set(path) <= cited):
            continue
        item = {"path": list(path)}
        refs = chain.get("refs")
        if (not isinstance(refs, list) or not refs or len(refs) != len(path)
                or not all(isinstance(ref, int) and not isinstance(ref, bool)
                           and ref > 0 for ref in refs)
                or len(set(refs)) != len(refs)
                or (valid_refs is not None and not set(refs) <= valid_refs)):
            continue
        item["refs"] = list(refs)
        safe.append(item)
    return safe

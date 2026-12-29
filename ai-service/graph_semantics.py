import hashlib
import json
import math
import os
import re
import unicodedata
from functools import lru_cache

from backends import generate
from content import keywords, rrf
from graph_index import PolicyGraphIndex, extract_structured_triples

_OUTER_PAIRS=(
    ("(",")"),("[","]"),("{","}"),
    ('"','"'),("'","'"),("“","”"),("‘","’"),("`","`"),
    ("「","」"),("『","』"),("《","》"),("【","】"),("（","）"),
)
_LOOSE_QUOTES="'\"“”‘’`"

_HQ_PAREN_RE=re.compile(r"\s*[\(（](?:总馆|主馆|本部|主楼|总楼)[\)）]$")
_BRANCH_MARKER_RE=re.compile(r"[东西南北分副]|[\(（].+[\)）]")

_ENTITY_SYNONYMS={
    "图书馆总馆":"图书馆",
    "图书馆主馆":"图书馆",
    "校图书馆":"图书馆",
    "图书馆本部":"图书馆",
    "中心图书馆":"图书馆",
    "总图书馆":"图书馆",
    "校图书馆总馆":"图书馆",
    "校图书馆主馆":"图书馆",
    "校图书馆本部":"图书馆",
    "综合体育馆":"体育馆",
    "主体育馆":"体育馆",
    "校体育馆":"体育馆",
    "体育馆总馆":"体育馆",
    "体育馆主馆":"体育馆",
    "体育馆本部":"体育馆",
    "中心体育馆":"体育馆",
    "公共报告厅组":"报告厅组",
    "报告厅组":"报告厅组",
    "中心报告厅组":"报告厅组",
    "主报告厅组":"报告厅组",
    "校报告厅组":"报告厅组",
    "南教":"南侧教学楼",
    "北教学楼":"北教楼",
    "北教":"北教楼",
    "北教学主楼":"北教楼",
    "北教主楼":"北教楼",
    "主田径场":"田径场",
    "标准田径场":"田径场",
    "校田径场":"田径场",
    "中心田径场":"田径场",
    "田径运动场":"田径场",
    "大学生活动中心":"学生活动中心",
    "校学生活动中心":"学生活动中心",
    "学校医院":"校医院",
    "校园医院":"校医院",
    "行政办公楼":"行政楼",
    "主行政楼":"行政楼",
    "校行政楼":"行政楼",
}

_CANONICAL_ALIAS_GROUPS={
    "图书馆":("图书馆","图书馆总馆","图书馆主馆","校图书馆","图书馆本部"),
    "体育馆":("体育馆","综合体育馆","主体育馆","校体育馆"),
    "报告厅组":("报告厅组","公共报告厅组","中心报告厅组"),
    "南侧教学楼":("南侧教学楼","南教"),
    "北教楼":("北教楼","北教学楼","北教"),
    "教学楼B":("教学楼B",),
    "实验楼A":("实验楼A",),
    "田径场":("田径场","主田径场","标准田径场"),
    "学生活动中心":("学生活动中心","大学生活动中心"),
    "校医院":("校医院","学校医院","校园医院"),
    "行政楼":("行政楼","行政办公楼","主行政楼"),
}

_MENTION_PATTERNS=(
    (re.compile(r"校?图书馆\s*[\(（](?:总馆|主馆|本部)[\)）]"),"图书馆"),
    (re.compile(r"校?图书馆(?:总馆|主馆|本部)"),"图书馆"),
    (re.compile(r"(?:中心|总)图书馆(?![东西南北分副])"),"图书馆"),
    (re.compile(r"校图书馆(?![东西南北分副\(（])"),"图书馆"),
    (re.compile(r"校?体育馆\s*[\(（](?:总馆|主馆|本部)[\)）]"),"体育馆"),
    (re.compile(r"校?体育馆(?:总馆|主馆|本部)"),"体育馆"),
    (re.compile(r"(?:综合|主|中心)体育馆(?![东西南北分副])"),"体育馆"),
    (re.compile(r"校体育馆(?![东西南北分副\(（])"),"体育馆"),
    (re.compile(r"(?:公共|中心|主|校)报告厅组"),"报告厅组"),
    (re.compile(r"报告厅组"),"报告厅组"),
    (re.compile(r"南教学(?:主)?楼|南侧教学楼"),"南侧教学楼"),
    (re.compile(r"南教(?![楼学区师育室])"),"南侧教学楼"),
    (re.compile(r"北教学(?:主)?楼|北教主楼"),"北教楼"),
    (re.compile(r"北教(?![楼学区师育室])"),"北教楼"),
    (re.compile(r"文理(?:教学|主|大)楼"),"教学楼B"),
    (re.compile(r"实验楼(?:科研|教学)?"),"实验楼A"),
    (re.compile(r"(?:主|标准|校|中心)田径场|田径运动场"),"田径场"),
    (re.compile(r"(?:大|校)学生活动中心"),"学生活动中心"),
    (re.compile(r"(?:学校|校园)医院"),"校医院"),
    (re.compile(r"行政办公楼|(?:主|校)行政楼"),"行政楼"),
)

_CONCEPT_CLUSTERS=(
    ("lost_found",("失物招领","遗失物品","找回"),(
        "失物招领","招领","失物","丢东西","丢了","遗失","落下","忘带","忘拿","捡到","拾获","找回","寻物","丢失",
    )),
    ("open_hours",("开放时间","闭馆","开馆"),(
        "开放时间","开馆","闭馆","关门","开门","营业时间","几点关","几点开","到几点","作息时间","开放时段","服务时间","早几点","晚几点",
    )),
    ("booking",("预约","预订","订场"),(
        "预约","预订","预定","订场","约场","订球场","约场地","场地预约","申请场地","场地借用","借用场地","座位预约","选座",
    )),
    ("checkin_verify",("签到","入场","核验"),(
        "签到","入场","核验","检票","刷脸","人脸识别","验票","通行核验","准入","身份核查",
    )),
    ("borrow_book",("借阅","借书","还书"),(
        "借书","还书","借阅","续借","外借","图书归还","逾期还书","借期",
    )),
    ("repair_fault",("报修","维修","故障"),(
        "报修","维修","故障","损坏","坏了","抢修","检修","维护申报",
    )),
    ("campus_card",("校园卡","一卡通","刷卡"),(
        "校园卡","一卡通","学生卡","教工卡","刷卡","补卡","挂失卡",
    )),
    ("network_wifi",("校园网","无线网","联网"),(
        "校园网","无线网","wifi","eduroam","上网","宽带","断网","网络认证",
    )),
    ("medical_clinic",("校医院","就医","门诊"),(
        "校医院","医务室","看病","就医","急诊","门诊","挂号",
    )),
    ("dining_canteen",("食堂","就餐","餐饮"),(
        "食堂","餐厅","就餐","用餐","供餐","打饭","夜宵",
    )),
    ("registration_signup",("报名","参赛","申请"),(
        "报名","参赛","报名表","注册参赛","招募志愿者",
    )),
    ("seat_study",("自习","阅览室","研讨间"),(
        "自习","阅览室","研讨间","研修间","静音仓","学习座位",
    )),
    ("shuttle_bus",("校车","班车","发车"),(
        "校车","班车","摆渡车","发车","停靠站","时刻表",
    )),
    ("tuition_finance",("缴费","学费","报销"),(
        "缴费","学费","住宿费","报销","财务处","发票",
    )),
    ("safety_lab",("安全准入","实训安全","防护"),(
        "安全准入","实验室安全","实训安全","防护规范","危化品","安全考试",
    )),
    ("schedule_conflict",("换场","改期","冲突"),(
        "换场","改期","时间冲突","场地冲突","调换场地","延期举办",
    )),
)

_STOP_CHARS=frozenset("的了着过吗呢吧啊呀哦嘛么什怎哪谁几请问")
_FILLER_BIGRAMS=frozenset({
    "请问","去哪","哪里","在哪","什么","时候","怎么","如何","多少","一下","可以","能否","是否","几点",
})
_VECTOR_DIMS=256
_VECTOR_NOISE_FLOOR=0.18

def normalize_entity(text):
    value=unicodedata.normalize("NFKC",str(text or "")).strip()
    changed=True
    while changed and value:
        changed=False
        stripped=value.strip().strip(_LOOSE_QUOTES).strip()
        if stripped!=value:
            value=stripped
            changed=True
        for left,right in _OUTER_PAIRS:
            if len(value)>=2 and value.startswith(left) and value.endswith(right):
                value=value[len(left):len(value)-len(right)].strip()
                changed=True
    return re.sub(r"\s+"," ",value).strip()

def canonicalize_entity(text):
    value=normalize_entity(text)
    if not value:
        return ""
    value=_HQ_PAREN_RE.sub("",value).strip()
    direct=_ENTITY_SYNONYMS.get(value.casefold())
    if direct is not None:
        return direct
    if not _BRANCH_MARKER_RE.search(value):
        if value.endswith(("总馆","主馆","本部")) and len(value[:-2])>=2 and value[:-2].endswith("馆"):
            value=value[:-2]
        if value.startswith("校") and len(value[1:])>=3 and value[1:].endswith("馆"):
            value=value[1:]
    return _ENTITY_SYNONYMS.get(value.casefold(),value)

def entity_key(text):
    return canonicalize_entity(text).casefold()

def _canonicalize_text_entities(text):
    value=normalize_entity(text)
    if not value:
        return ""
    whole=canonicalize_entity(value)
    if whole!=value:
        return whole
    for pattern,target in _MENTION_PATTERNS:
        value=pattern.sub(target,value)
    return value

def _expand_query_terms(query):
    raw=normalize_entity(query)
    if not raw:
        return []
    q_low=raw.lower()
    q_canon=_canonicalize_text_entities(raw).lower()
    out=[]
    seen=set()
    def add(tok):
        t=str(tok or "").strip().lower()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    whole_canon=canonicalize_entity(raw).lower()
    if whole_canon and whole_canon!=q_low and len(whole_canon)<=32:
        add(whole_canon)
    for canon,aliases in _CANONICAL_ALIAS_GROUPS.items():
        canon_low=canon.lower()
        guard=re.compile(re.escape(canon_low)+r"(?![东西南北分副])")
        if guard.search(q_canon):
            for alias in aliases:
                add(alias)
    for bg in sorted(_cjk_bigrams(q_canon)-_FILLER_BIGRAMS):
        add(bg)
    for tok in keywords(q_canon)+keywords(q_low):
        if len(tok)==1 and tok in _STOP_CHARS:
            continue
        add(tok)
    return out[:24]

def _matched_concepts(text):
    low=unicodedata.normalize("NFKC",str(text or "")).casefold()
    hits=[]
    for cid,anchors,triggers in _CONCEPT_CLUSTERS:
        if any(trig in low for trig in triggers):
            hits.append((cid,anchors))
    return hits

def _hash_accumulate(vec,feature,weight):
    dims=len(vec)
    digest=hashlib.blake2b(feature.encode("utf-8"),digest_size=16).digest()
    idx1=int.from_bytes(digest[0:4],"little")%dims
    sign1=1.0 if (digest[4]&1)==0 else -1.0
    idx2=int.from_bytes(digest[8:12],"little")%dims
    sign2=1.0 if (digest[12]&1)==0 else -1.0
    scaled=weight*0.7071067811865475
    vec[idx1]+=sign1*scaled
    vec[idx2]+=sign2*scaled

@lru_cache(maxsize=4096)
def _cached_semantic_vector(text,dims,use_dense):
    canon=_canonicalize_text_entities(text).casefold()
    if not canon:
        return tuple(0.0 for _ in range(dims))
    concepts=_matched_concepts(canon)
    if use_dense:
        try:
            from backends import encode
            expanded=canon
            if concepts:
                expanded=canon+" "+" ".join(a for _,anchors in concepts for a in anchors)
            dense=[float(x) for x in encode([expanded])[0]]
            norm=math.sqrt(sum(x*x for x in dense))
            if norm>1e-12:
                return tuple(x/norm for x in dense)
            return tuple(0.0 for _ in dense)
        except Exception:
            pass
    counts={}
    def bump(feat,base_w):
        prev_n, _ = counts.get(feat,(0,base_w))
        counts[feat]=(prev_n+1,base_w)
    for tok in keywords(canon):
        if re.match(r"^[a-z0-9_]+$",tok):
            bump("kw:"+tok,1.45 if len(tok)>=2 else 0.7)
        else:
            bump("ch:"+tok,0.05 if tok in _STOP_CHARS else 0.32)
    for run in re.findall(r"[\u3400-\u9fff]+",canon):
        n=len(run)
        if n>=2:
            for i in range(n-1):
                bg=run[i:i+2]
                bump("bi:"+bg,0.12 if bg in _FILLER_BIGRAMS else 1.4)
        if n>=3:
            for i in range(n-2):
                tg=run[i:i+3]
                bump("tri:"+tg,1.55)
    for cid,anchors in concepts:
        bump("concept:"+cid,2.8)
        for anchor in anchors:
            bump("anchor:"+anchor,1.45)
            for bg in _cjk_bigrams(anchor):
                bump("bi:"+bg,0.85)
    vec=[0.0]*dims
    for feat,(cnt,base_w) in counts.items():
        w=base_w*(1.0+0.35*math.log(cnt)) if cnt>1 else base_w
        _hash_accumulate(vec,feat,w)
    norm=math.sqrt(sum(v*v for v in vec))
    if norm<=1e-12:
        return tuple(0.0 for _ in range(dims))
    return tuple(v/norm for v in vec)

def semantic_vector(text,dims=_VECTOR_DIMS):
    d=int(dims)
    if d<=0:
        raise ValueError("dims must be positive")
    raw=unicodedata.normalize("NFKC",str(text or "")).strip()
    if not raw:
        return [0.0]*d
    use_dense=os.getenv("GRAPH_DENSE_ENCODER","").strip()=="1" and d==_VECTOR_DIMS
    return list(_cached_semantic_vector(raw,d,use_dense))

def cosine_similarity(vec_a,vec_b):
    if not vec_a or not vec_b or len(vec_a)!=len(vec_b):
        return 0.0
    dot=0.0
    na=0.0
    nb=0.0
    for a,b in zip(vec_a,vec_b):
        fa=float(a)
        fb=float(b)
        dot+=fa*fb
        na+=fa*fa
        nb+=fb*fb
    if na<=1e-12 or nb<=1e-12:
        return 0.0
    sim=dot/(math.sqrt(na)*math.sqrt(nb))
    return max(-1.0,min(1.0,sim))

def _cjk_bigrams(text):
    value=unicodedata.normalize("NFKC",str(text or "")).lower()
    bigrams=set()
    for run in re.findall(r"[\u3400-\u9fff]+",value):
        if len(run)>=2:
            for i in range(len(run)-1):
                bigrams.add(run[i:i+2])
    return bigrams

def _meaningful_terms(text):
    return {t for t in keywords(text) if not (len(t)==1 and t in _STOP_CHARS)}

def _idf_map(doc_sets):
    total=len(doc_sets)
    if not total:
        return {}
    df={}
    for s in doc_sets:
        for tok in s:
            df[tok]=df.get(tok,0)+1
    return {tok:math.log((total+1)/(count+1))+1.0 for tok,count in df.items()}\n
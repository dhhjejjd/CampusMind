"""Snapshot-local retrieval for policy clauses. No document or query label allowlists."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import unicodedata
from collections import Counter, defaultdict
from heapq import nsmallest
from pathlib import Path


def normal(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text))).strip().casefold()


def terms(text):
    # CJK bigrams never straddle punctuation or word boundaries.
    for part in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", normal(text)):
        if part.isascii() or len(part) == 1:
            yield part
        else:
            for pos in range(len(part) - 1):
                yield part[pos:pos + 2]


def _strings(values):
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(v.strip() for v in values if isinstance(v, str) and 0 < len(v.strip()) <= 180))[:12]


def extract_structured_triples(text, *, doc_id, clause_id, effective_year=None, raw=None):
    """Validate model/curator output. Only the ingestion layer assigns provenance."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    if isinstance(raw, dict):
        raw = raw.get("triples")
    result = []
    for item in (raw if isinstance(raw, list) else []):
        if isinstance(item, list) and len(item) == 3:
            item = dict(zip(("subject", "relation", "target"), item))
        if not isinstance(item, dict):
            continue
        fields = [item.get(k) for k in ("subject", "relation", "target")]
        if not all(isinstance(f, str) and 0 < len(f.strip()) <= 120 for f in fields):
            continue
        a, rel, b = (f.strip() for f in fields)
        if normal(a) == normal(b):
            continue
        year = item.get("effectiveYear") or effective_year
        if not re.fullmatch(r"(?:19|20)\d\d", str(year)) or (
            year != effective_year and str(year) not in text
        ):
            year = None
        result.append(dict(subject=a, relation=rel, target=b, conditions=_strings(item.get("conditions")),
                           exceptions=_strings(item.get("exceptions")), effectiveYear=int(year) if year else None,
                           docId=doc_id, clauseId=clause_id))
    return result


def _rank(scores):
    return sorted(scores, key=lambda key: (-scores[key], key))


def _pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


_PROPERTIES = [
    (r"几天|工作日|期限|时限|多少日|多久|多少天|天数|几日|延长", r"(工作)?[天日]"),
    (r"金额|标准|每年|补助|资助|钱|元|工资|时薪|酬金|奖额", r"元"),
    (r"比例|排名|百分|%|名次|前十", r"%|百分之"),
    (r"工时|小时|时长|多久", r"小时|工时"),
    (r"人数|几人|名额|几名|委员数", r"[人名]"),
    (r"申请|审批|谁批|批准|谁签|由谁|找谁", r"批|辅导员|领导|教务处|学院"),
    (r"学分|绩点", r"学分|绩点"),
    (r"年限|学年|几年|多少年", r"年"),
    (r"同时|兼得|叠加|同一", r"同时|同一|兼得"),
]


def _property_match(query, edge):
    claim = edge["relation"] + edge["target"]
    return any(re.search(q, query) and re.search(v, claim) for q, v in _PROPERTIES)


class PolicyGraphIndex:
    """Build from one authorized version snapshot. Reject rather than label mixed data."""

    # The query can expand at most 12 * (20 + 20 ** 2) paths, regardless of hub degree.
    _MAX_ROOTS = 12
    _FANOUT = 20
    # These are question scaffolding or institution-wide words.  They are
    # useful to BM25, but are too common to justify spending an adaptive
    # bridge slot on their own.
    _ADAPTIVE_COMMON_TERMS = frozenset({
        "学生", "学校", "高校", "国家", "规定", "办法", "制度", "按照", "是否",
        "可以", "应当", "通常", "一般", "原则", "分别", "各自", "哪些", "多少",
        "什么", "如何", "需要", "相关", "比较", "版本", "旧版", "新版", "现行",
        "修订", "对照", "区别", "问题", "回答", "材料", "条款", "要求",
    })

    def __init__(self, triples, clauses, aliases=None):
        self.clauses = {row["clauseId"]: dict(row) for row in clauses}
        if len(self.clauses) != len(clauses):
            raise ValueError("duplicate clause")
        tenants = {(c.get("owner_uid"), c.get("scope")) for c in clauses}
        if len(tenants) > 1:
            raise ValueError("mixed scope")
        self.tenant = next(iter(tenants), (None, None))
        self.aliases = aliases or {}
        self.triples = list(triples)
        self.by_clause = defaultdict(list)
        self.by_entity = defaultdict(set)
        for i, fact in enumerate(self.triples):
            cid = fact["clauseId"]
            source = self.clauses.get(cid)
            if source is None or source["docId"] != fact["docId"]:
                raise ValueError("orphan fact")
            for attr in ("owner_uid", "scope", "version"):
                if attr in fact and fact[attr] != source.get(attr):
                    raise ValueError("fact outside snapshot")
            self.by_clause[cid].append(i)
            for name in ("subject", "target"):
                self.by_entity[normal(fact[name])].add(i)
        self.postings = defaultdict(dict)
        self.lengths = {}
        for cid, c in self.clauses.items():
            counts = Counter(terms(c.get("heading", "") + " " + c["text"]))
            self.lengths[cid] = max(1, counts.total())
            for term, freq in counts.items():
                self.postings[term][cid] = freq
        self.average = sum(self.lengths.values()) / max(1, len(clauses))

    def _bm25(self, query):
        scores = defaultdict(float)
        for term in dict.fromkeys(terms(query)):
            matches = self.postings.get(term, {})
            weight = math.log((len(self.clauses) + 1) / (len(matches) + 0.5))
            for cid, tf in matches.items():
                scores[cid] += weight * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * self.lengths[cid] / self.average))
        return scores

    def bm25_search(self, query, limit=8):
        return [self.clauses[cid].copy() for cid in _rank(self._bm25(query))[:limit]]

    def _nodes(self, query):
        q = normal(query)
        found = {name for name in self.by_entity if len(name) >= 2 and name in q}
        for name, forms in self.aliases.items():
            if any(normal(token) in q for token in forms):
                found.add(normal(name))
        return found

    def _step(self, node, path, seen):
        # Edges are facts. A path of length two contains exactly two real edges.
        for i in self.by_entity.get(node, ()):
            fact = self.triples[i]
            a, b = normal(fact["subject"]), normal(fact["target"])
            other = b if a == node else a
            if other in seen or any(self.triples[j]["clauseId"] == fact["clauseId"] for j in path):
                continue
            yield other, (*path, i)

    def _walk(self, root, query_terms, *, query=None, affinity=None):
        """Inspect all eligible edges but only expand the strongest branches."""
        query_terms = frozenset(query_terms)
        if affinity is None:
            affinity = {}
        if query is None:
            query = " ".join(sorted(query_terms))

        def ranked(node, path, seen):
            def order(step):
                end, ids = step
                fact = self.triples[ids[-1]]
                key = (ids[-1], end)
                if key not in affinity:
                    claim = " ".join((fact["relation"], end, *(fact.get("conditions") or ()),
                                      *(fact.get("exceptions") or ()), str(fact.get("effectiveYear") or "")))
                    affinity[key] = len(query_terms.intersection(terms(claim))) + _property_match(query, fact)
                # For equally relevant facts, prefer new documents, then stable source IDs.
                same_doc = bool(path) and self.triples[path[0]]["docId"] == fact["docId"]
                return -affinity[key], same_doc, fact["clauseId"], end, ids[-1]

            return nsmallest(self._FANOUT, self._step(node, path, seen), key=order)

        expanded = set()
        for mid, first in ranked(root, (), {root}):
            yield mid, first
            if mid not in expanded:
                expanded.add(mid)
                yield from ranked(mid, first, {root, mid})

    def _paths(self, query, coarse, scored):
        roots = self._nodes(query).intersection(self.by_entity)
        start = set()
        for cid in coarse[:10]:
            for i in self.by_clause[cid]:
                t = self.triples[i]
                start.update((normal(t["subject"]), normal(t["target"])))
        best, chains = {}, {}
        peak = max(scored.values(), default=1)
        qterms = set(terms(query))
        affinity = {}
        # Keep both explicitly named entities and the strongest BM25 anchors.
        anchors = {normal(self.triples[i]["subject"]) for cid in coarse[:3]
                   for i in self.by_clause[cid][:3]}
        candidates = (roots | anchors) if roots else start
        ordered = sorted((r for r in candidates if len(r) >= 2),
                         key=lambda r: (r not in roots, r not in anchors, -len(r), r))
        for root in ordered[:self._MAX_ROOTS]:
            for end, ids in self._walk(root, qterms, query=query, affinity=affinity):
                row = self.triples[ids[-1]]
                cid = row["clauseId"]
                adjustment = 0
                if len(ids) == 2:
                    adjustment = 0.6 if self.triples[ids[0]]["docId"] != row["docId"] else -0.25
                # Distinguish an on-topic predicate from a branch sharing only the hub.
                match = affinity[ids[-1], end]
                value = (1.0 + 0.6 * (root in roots) + 1.7 * (end in roots) + adjustment
                         + bool(match) + 0.32 * min(match, 5) + scored.get(cid, 0) / peak)
                if value > best.get(cid, 0):
                    best[cid] = value
                    chains[cid] = dict(clauseId=cid, root=root, path=[self.triples[i]["clauseId"] for i in ids],
                                       edges=list(ids))
        return best, chains

    def _facets(self, query, graph):
        """Rank predicate matches independently for each part of a compound request."""
        facets = re.split(r"[，,。？?；;、和]|以及|分别|同时|另外|然后|还要|(?<!参)与|(?<!涉)及(?!格|时)", normal(query))
        facets = [f.strip() for f in facets if len(f.strip()) >= 2] or [query]
        scores = defaultdict(float)
        for part in facets[:10]:
            expanded = part + " " + " ".join(sorted(self._nodes(part)))
            local = self._bm25(expanded)
            peak = max(local.values(), default=1)
            for cid in graph:
                scores[cid] = max(scores[cid], local.get(cid, 0) / peak)
        return scores

    def _graph_rank(self, query, graph):
        local = self._facets(query, graph)
        roots = self._nodes(query)
        years = set(re.findall(r"(?:19|20)[0-9]{2}", query))
        normalized = normal(query)
        query_terms = set(terms(query))
        scores = {}
        for cid, score in graph.items():
            row = self.clauses[cid]
            edges = [self.triples[i] for i in self.by_clause[cid]]
            names = {normal(e[k]) for e in edges for k in ("subject", "target")}
            overlap = len(names & roots)
            attrs = sum(_property_match(query, e) for e in edges)
            era = str(row.get("effectiveYear")) in years
            # Policy applicability is explicit metadata, distinct from tenant scope.
            scope = normal(row.get("policyScope") or "")
            bonus = bool(scope and scope in normalized)
            expired = bool(row.get("until") and not era)
            shared = query_terms.intersection(terms(row.get("heading", "")))
            scores[cid] = (0.7 * score + 4 * local[cid] + 0.6 * min(overlap, 4) + min(attrs, 2)
                           + era + 2.5 * bonus - 2.5 * expired + 0.2 * min(5, len(shared)))
        return _rank(scores)

    def search(self, query, *, limit=8):
        scored = self._bm25(query)
        coarse = _rank(scored)[:80]
        graph, chains = self._paths(query, coarse, scored)
        ranking = self._graph_rank(query, graph)[:80]
        fused = defaultdict(float)
        for weight, candidates in ((1, coarse), (1.5, ranking)):
            for pos, cid in enumerate(candidates, 1):
                fused[cid] += weight / (6 + pos)
        ordered = _rank(fused)[:limit]
        return {"evidence": [dict(self.clauses[cid], score=round(fused[cid], 9)) for cid in ordered],
                "evidenceChains": [chains[cid] for cid in ordered if cid in chains]}

    @staticmethod
    def _adaptive_parts(query):
        parts = re.split(r"[，,。？?；;、和]|以及|分别|同时|另外|然后|还要|(?<!参)与|(?<!涉)及(?!格|时)",
                         normal(query))
        return [part.strip() for part in parts if len(part.strip()) >= 2] or [normal(query)]

    @staticmethod
    def _version_root(doc_id):
        return re.sub(r"^old(?=[a-z])", "", str(doc_id).casefold())

    def _adaptive_overlap(self, query_terms, clause):
        body = set(terms(clause.get("heading", "") + " " + clause["text"]))
        return len(query_terms.intersection(body))

    def _adaptive_signal(self, query, clause):
        """Return topic evidence independent of generic question wording."""
        query_terms = {
            item for item in terms(query)
            if item not in self._ADAPTIVE_COMMON_TERMS
        }
        body = normal(clause.get("heading", "") + " " + clause["text"])
        body_terms = set(terms(body))
        lexical = len(query_terms.intersection(body_terms))
        entities = sum(
            1 for entity in self._nodes(query)
            if entity not in self._ADAPTIVE_COMMON_TERMS and entity in body
        )
        return lexical + 2 * entities

    def _adaptive_version_candidates(self, query, parts, scored, core):
        """Find corresponding clauses from explicitly compared regulation versions."""
        years = {int(year) for year in re.findall(r"(?:19|20)[0-9]{2}", query)}
        comparison = bool(years) or bool(re.search(r"新旧|旧版|现行|之前|之后|版本|修订|比较|对照|区别", query))
        if not comparison or not years:
            return []
        topic = re.sub(r"(?:19|20)[0-9]{2}年?|新旧|旧版|现行|之前|之后|版本|修订|比较|对照|区别|分别", " ", query)
        topic_terms = set(terms(topic))
        topic_scores = self._bm25(topic)
        families = defaultdict(list)
        for cid, clause in self.clauses.items():
            if clause.get("effectiveYear") is not None:
                families[self._version_root(clause["docId"])].append((cid, clause))
        covered = {self._version_root(self.clauses[cid]["docId"]): set()
                   for cid in core}
        for cid in core:
            clause = self.clauses[cid]
            year = clause.get("effectiveYear")
            if year is not None:
                covered[self._version_root(clause["docId"])].add(int(year))
        candidates = []
        for root, rows in families.items():
            available = {int(clause["effectiveYear"]) for _, clause in rows}
            targets = years.intersection(available)
            if len(available) < 2 or not targets:
                continue
            for year in sorted(targets):
                if year in covered.get(root, set()):
                    continue
                for _, clause in rows:
                    if int(clause["effectiveYear"]) != year:
                        continue
                    overlap = self._adaptive_signal(topic, clause)
                    cid = clause["clauseId"]
                    candidates.append((-overlap, -topic_scores.get(cid, 0), -scored.get(cid, 0), cid))
        candidates.sort()
        return [cid for neg_overlap, _, _, cid in candidates[:8] if -neg_overlap >= 1]

    def search_adaptive_v2(self, query, limit=10):
        """Keep BM25 anchors fixed and spend only spare slots on graph/version evidence."""
        if limit <= 0:
            return {"evidence": [], "evidenceChains": []}
        scored = self._bm25(query)
        bm25_ordered = _rank(scored)
        core = bm25_ordered[:min(6, limit)]
        parts = self._adaptive_parts(query)
        years = set(re.findall(r"(?:19|20)[0-9]{2}", query))
        version = len(years) >= 2 or bool(re.search(r"新旧|旧版|现行|版本|修订|比较|对照", query))
        # A single confident lexical request has no missing facet or version lane.
        if len(parts) < 2 and not version:
            chosen = bm25_ordered[:limit]
            return {"evidence": [dict(self.clauses[cid], score=round(scored.get(cid, 0), 9)) for cid in chosen],
                    "evidenceChains": []}

        order = list(core)
        core_set = set(core)
        chain_by_id = {}
        facet_rankings = []
        facet_missing = False
        for part in parts:
            expanded = part + " " + " ".join(sorted(self._nodes(part)))
            ranked = _rank(self._bm25(expanded))
            facet_rankings.append(ranked)
            if ranked and not any(cid in core_set for cid in ranked[:3]):
                facet_missing = True

        graph, all_chains = {}, {}
        if len(parts) >= 2:
            graph, all_chains = self._paths(query, bm25_ordered[:80], scored)

        strong_bridge = any(
            len(chain.get("path", ())) == 2
            and len(chain["path"]) == 2
            and self.clauses[chain["path"][0]]["docId"]
            != self.clauses[chain["path"][-1]]["docId"]
            and self._adaptive_signal(query, self.clauses[cid]) >= 2
            for cid, chain in all_chains.items()
        )
        # If one document already covers every requested facet in the BM25
        # anchors and no strong cross-document bridge exists, graph evidence
        # would only consume non-anchor slots.
        if (len(parts) >= 2 and not version and not facet_missing
                and not strong_bridge
                and len({self.clauses[cid]["docId"] for cid in core}) == 1):
            chosen = bm25_ordered[:limit]
            return {"evidence": [dict(self.clauses[cid], score=round(scored.get(cid, 0), 9))
                                 for cid in chosen],
                    "evidenceChains": []}

        def add(cid, chain=None):
            if cid is None or cid in order or len(order) >= limit:
                return
            order.append(cid)
            if chain is not None:
                chain_by_id[cid] = chain

        missing_facet_candidates = set()
        for part, ranked in zip(parts, facet_rankings):
            if not ranked:
                continue
            if not any(cid in core_set for cid in ranked[:3]):
                candidate = ranked[0]
                # A facet may only consume a spare slot when its clause has
                # topic signal beyond generic words such as “学校/规定”.
                if self._adaptive_signal(part, self.clauses[candidate]) >= 1:
                    missing_facet_candidates.add(candidate)
                    add(candidate, all_chains.get(candidate))

        for cid in self._adaptive_version_candidates(query, parts, scored, core):
            add(cid)

        if len(parts) >= 2:
            graph_ranked = self._graph_rank(query, graph)[:80]
            for cid in graph_ranked:
                chain = all_chains.get(cid)
                if chain is None or len(chain.get("path", ())) != 2 or cid in core_set:
                    continue
                path = chain["path"]
                if self.clauses[path[0]]["docId"] == self.clauses[path[-1]]["docId"]:
                    continue
                overlap = self._adaptive_signal(query, self.clauses[cid])
                if overlap >= 2 or cid in missing_facet_candidates:
                    add(cid, chain)

        return {
            "evidence": [dict(self.clauses[cid], score=round(scored.get(cid, 0), 9)) for cid in order],
            "evidenceChains": [chain_by_id[cid] for cid in order if cid in chain_by_id],
        }

    def to_json(self, path):
        data = {"schema": 2, "clauses": list(self.clauses.values()), "facts": self.triples, "aliases": self.aliases}
        encoded = (_pack(data) + "\n").encode()
        with Path(path).open("xb") as f:
            f.write(encoded)
        return hashlib.sha256(encoded).hexdigest()

    @classmethod
    def from_json(cls, path):
        obj = json.loads(Path(path).read_bytes())
        if obj["schema"] != 2:
            raise ValueError("unsupported schema")
        return cls(obj["facts"], obj["clauses"], obj["aliases"])

    def to_sqlite(self, path):
        """Publish a closed database without exposing a partially written target."""
        target = Path(path)
        if os.path.lexists(target):
            raise FileExistsError(target)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
        try:
            self._write_sqlite(tmp)
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
            # Serialize the final existence check and rename across builders.
            # Do not reserve the public path with a zero-byte placeholder.
            guard = target.with_name(f".{target.name}.publish")
            with guard.open("xb"):
                pass
            try:
                if os.path.lexists(target):
                    raise FileExistsError(target)
                os.replace(tmp, target)
            finally:
                guard.unlink()
            return digest
        finally:
            tmp.unlink(missing_ok=True)

    def _write_sqlite(self, path):
        db = sqlite3.connect(path)
        try:
            with db:
                db.execute("PRAGMA foreign_keys = ON")
                db.execute("CREATE TABLE clause (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
                db.execute("CREATE TABLE fact (id INTEGER PRIMARY KEY, clause TEXT REFERENCES clause(id), "
                           "subject TEXT, relation TEXT, target TEXT, data TEXT NOT NULL)")
                db.execute("CREATE INDEX head ON fact(subject)")
                db.execute("CREATE INDEX tail ON fact(target)")
                db.executemany("INSERT INTO clause VALUES (?,?)", [(k, _pack(c)) for k, c in self.clauses.items()])
                db.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?)",
                               [(i, r["clauseId"], r["subject"], r["relation"], r["target"], _pack(r))
                                for i, r in enumerate(self.triples)])
        finally:
            db.close()

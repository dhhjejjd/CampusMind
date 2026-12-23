#!/usr/bin/env python3
"""Evaluate a frozen 30-question synthetic privacy-library set.

This runner never fabricates model results. Without --base-url it only validates the
dataset or runs the explicit scoring self-test. A live run stores the endpoint,
model/mode, timestamp and raw response hashes, but never stores credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
ABSTAIN = re.compile(r"无法|没有找到|没有可引用|依据不足|不能确认|未找到|未提供|不知道|无法回答")
CITATION = re.compile(r"\[(\d+)\]")


def load_questions(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions")
    if not isinstance(questions, list) or len(questions) != 30:
        raise SystemExit("questions file must contain exactly 30 entries")
    ids = [q.get("id") for q in questions]
    if len(set(ids)) != 30 or any(not isinstance(q.get("question"), str) for q in questions):
        raise SystemExit("questions must have unique ids and string questions")
    return questions


def load_synonyms(path: Path, questions: list[dict]) -> dict[str, list[str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schemaVersion") != 1 or not isinstance(payload.get("groups"), dict):
        raise SystemExit("synonym file must use schemaVersion 1 and a groups object")
    expected = {
        term
        for item in questions
        if not item.get("must_abstain")
        for term in item.get("expected_terms", [])
    }
    groups = payload["groups"]
    unknown = sorted(set(groups) - expected)
    if unknown:
        raise SystemExit(
            "synonym groups contain terms outside the frozen dataset: " + ", ".join(unknown)
        )
    strict_forms = {normalize(term): term for term in expected}
    owners: dict[str, str] = {}
    cleaned: dict[str, list[str]] = {}
    for term in sorted(groups):
        values = groups[term]
        if (
            not isinstance(values, list)
            or not values
            or len(values) > 8
            or any(
                not isinstance(value, str)
                or not value.strip()
                or len(value.strip()) > 32
                for value in values
            )
        ):
            raise SystemExit(
                f"synonyms for {term!r} must contain 1-8 non-empty strings up to 32 characters"
            )
        selected: list[str] = []
        for value in values:
            variant = value.strip()
            normalized = normalize(variant)
            if normalized == normalize(term):
                raise SystemExit(
                    f"synonym list for {term!r} must not repeat the strict term"
                )
            if normalized in selected:
                continue
            if len(normalized) < 2:
                raise SystemExit(f"synonym {variant!r} for {term!r} is too short")
            if normalized in strict_forms and strict_forms[normalized] != term:
                raise SystemExit(
                    f"synonym {variant!r} for {term!r} collides with strict term "
                    f"{strict_forms[normalized]!r}"
                )
            if normalized in owners and owners[normalized] != term:
                raise SystemExit(
                    f"synonym {variant!r} is assigned to both {owners[normalized]!r} and {term!r}"
                )
            owners[normalized] = term
            selected.append(normalized)
        cleaned[term] = selected
    return cleaned


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or "")).lower()


def contains_variant(variant: str, text: str, positive: bool = False) -> bool:
    needle = normalize(variant)
    haystack = normalize(text)
    if len(needle) < 2:
        return False
    if re.fullmatch(r"[a-z0-9][a-z0-9:_./+-]*[a-z0-9]", needle):
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])")
        starts = (match.start() for match in pattern.finditer(haystack))
    else:
        starts = (
            match.start()
            for match in re.finditer(re.escape(needle), haystack)
        )
    for start in starts:
        if not positive:
            return True
        prefix = haystack[max(0, start - 2) : start]
        if not any(prefix.endswith(value) for value in ("不", "未", "无", "难", "无法", "不能", "不可", "不会")):
            return True
    return False


def match_term(term: str, text: str, synonyms: dict[str, list[str]]) -> dict | None:
    positive = term == "可以"
    if contains_variant(term, text, positive):
        return {"expected": term, "matched": term, "method": "strict"}
    for variant in synonyms.get(term, []):
        if contains_variant(variant, text, positive):
            return {"expected": term, "matched": variant, "method": "synonym"}
    return None


def score_one(
    item: dict, response: dict, synonyms: dict[str, list[str]] | None = None
) -> dict:
    synonyms = synonyms or {}
    answer = str(response.get("answer", ""))
    sources = response.get("sources") if isinstance(response.get("sources"), list) else []
    refs = {int(number) for number in CITATION.findall(answer)}
    valid_refs = (
        bool(refs)
        and bool(sources)
        and all(
            isinstance(source, dict)
            and source.get("document")
            and source.get("location")
            for source in sources
        )
        and refs.issubset(
            {
                int(source.get("ref", 0))
                for source in sources
                if str(source.get("ref", "")).isdigit()
            }
        )
    )
    terms = item.get("expected_terms", [])
    matches: list[dict] = []
    missing: list[str] = []
    if item.get("must_abstain"):
        correct = bool(ABSTAIN.search(answer)) and not response.get("error")
        strict_correct = correct
        traceable = correct and not refs
    else:
        for term in terms:
            matched = match_term(term, answer, synonyms)
            if matched:
                matches.append(matched)
            else:
                missing.append(term)
        correct = (
            bool(terms)
            and not missing
            and not ABSTAIN.search(answer)
            and not response.get("error")
        )
        strict_answer_match = all(
            contains_variant(term, answer, term == "可以") for term in terms
        )
        strict_correct = (
            bool(terms)
            and strict_answer_match
            and not ABSTAIN.search(answer)
            and not response.get("error")
        )
        evidence = " ".join(
            str(source.get("text", ""))
            for source in sources
            if isinstance(source, dict)
            and str(source.get("ref", "")) in {str(number) for number in refs}
        )
        supported = all(
            match_term(matched["expected"], evidence, synonyms) is not None
            for matched in matches
        )
        strict_supported = all(
            contains_variant(term, evidence, term == "可以") for term in terms
        )
        traceable = correct and valid_refs and supported
        strict_traceable = strict_correct and valid_refs and strict_supported
    if item.get("must_abstain"):
        strict_traceable = traceable
    if response.get("error"):
        correct = traceable = strict_traceable = False
        abstention_correct = False
    elif item.get("must_abstain"):
        abstention_correct = bool(correct)
    else:
        abstention_correct = not bool(ABSTAIN.search(answer))
    reasons: list[str] = []
    if response.get("error"):
        reasons.append("request_error")
    elif missing:
        reasons.append("missing_expected_term")
    elif item.get("must_abstain") and not correct:
        reasons.append("missing_expected_abstention")
    elif item.get("must_abstain") and correct and not traceable:
        reasons.append("abstention_with_citation")
    elif not correct and ABSTAIN.search(answer):
        reasons.append("unexpected_abstention")
    if correct and not item.get("must_abstain") and not traceable:
        reasons.append("citation_not_supported")
    return {
        "id": item["id"],
        "error": response.get("error"),
        **(
            {"http_status": response["http_status"]}
            if isinstance(response.get("http_status"), int)
            else {}
        ),
        "must_abstain": bool(item.get("must_abstain")),
        "correct": bool(correct),
        "strict_correct": bool(strict_correct),
        "synonym_rescued": bool(correct and not strict_correct),
        "citation_traceability": bool(traceable),
        "strict_citation_traceability": bool(strict_traceable),
        "abstention_correct": abstention_correct,
        "citation_refs": sorted(refs),
        "source_count": len(sources),
        "latency_ms": round(float(response.get("latency_ms", 0)), 2),
        "term_matches": matches,
        "missing_terms": missing,
        "failure_reasons": reasons,
        "answer_excerpt": answer[:240],
        "response_sha256": hashlib.sha256(
            json.dumps(response, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()[:16],
    }


def summarize(rows: list[dict], synthetic: bool = False) -> dict:
    answerable = [row for row in rows if not row["must_abstain"]]
    abstainable = [row for row in rows if row["must_abstain"]]
    count = len(rows)
    failures = [
        {
            "id": row["id"],
            "reasons": row["failure_reasons"],
            "correct": row["correct"],
            "missing_terms": row["missing_terms"],
            "answer_excerpt": row["answer_excerpt"],
            "citation_refs": row["citation_refs"],
            "error": row["error"],
            **(
                {"http_status": row["http_status"]}
                if isinstance(row.get("http_status"), int)
                else {}
            ),
        }
        for row in rows
        if not row["correct"] or row["failure_reasons"]
    ]
    return {
        "n": count,
        "synthetic": synthetic,
        "errors": sum(bool(row["error"]) for row in rows),
        "accuracy": round(sum(row["correct"] for row in rows) / count, 4),
        "strict_accuracy": round(sum(row["strict_correct"] for row in rows) / count, 4),
        "synonym_rescued": sum(row["synonym_rescued"] for row in rows),
        "citation_traceability": round(
            sum(row["citation_traceability"] for row in answerable)
            / max(1, len(answerable)),
            4,
        ),
        "strict_citation_traceability": round(
            sum(row["strict_citation_traceability"] for row in answerable)
            / max(1, len(answerable)),
            4,
        ),
        "citation_failures": sum(
            not row["citation_traceability"] for row in answerable
        ),
        "abstention_correctness": round(
            sum(row["correct"] for row in abstainable) / max(1, len(abstainable)),
            4,
        ),
        "latency_ms": {
            "mean": round(statistics.mean(row["latency_ms"] for row in rows), 2),
            "p95": round(
                sorted(row["latency_ms"] for row in rows)[
                    max(0, math.ceil(0.95 * count) - 1)
                ],
                2,
            ),
        },
        "answered_rows": len(answerable),
        "abstention_rows": len(abstainable),
        "failure_cases": failures,
        "per_question": rows,
    }


def execution_plan(count: int, modes: list[str]) -> list[list[str]]:
    """Balance the first position so a paired run is not always RAG first."""
    if count < 0 or not modes or len(modes) != len(set(modes)):
        raise ValueError("invalid execution plan")
    if len(modes) == 2:
        return [modes if index % 2 == 0 else list(reversed(modes)) for index in range(count)]
    return [list(modes) for _ in range(count)]


def pace_delay(last_started: float | None, now: float, interval: float) -> float:
    """Return wait time before the next request; callers sleep outside latency timing."""
    if interval < 0:
        raise ValueError("negative request interval")
    if last_started is None or interval == 0:
        return 0.0
    return max(0.0, last_started + interval - now)


def paired_summary(rag_rows: list[dict], graph_rows: list[dict]) -> dict:
    """Summarize only identical frozen question ids, including paired latency."""
    rag = {row["id"]: row for row in rag_rows}
    graph = {row["id"]: row for row in graph_rows}
    if not rag or set(rag) != set(graph):
        raise ValueError("paired rows must contain the same non-empty question ids")
    ids = sorted(rag)
    outcomes = {
        "both_correct": 0,
        "rag_only_correct": 0,
        "graphrag_only_correct": 0,
        "both_wrong": 0,
    }
    answerable_ids = [item for item in ids if not rag[item]["must_abstain"]]
    for item in ids:
        left, right = rag[item]["correct"], graph[item]["correct"]
        key = (
            "both_correct"
            if left and right
            else "rag_only_correct"
            if left
            else "graphrag_only_correct"
            if right
            else "both_wrong"
        )
        outcomes[key] += 1
    latency_delta = [graph[item]["latency_ms"] - rag[item]["latency_ms"] for item in ids]
    return {
        "n": len(ids),
        **outcomes,
        "strict_accuracy_delta_graphrag_minus_rag": round(
            sum(graph[item]["strict_correct"] - rag[item]["strict_correct"] for item in ids)
            / len(ids),
            4,
        ),
        "citation_traceable_delta_graphrag_minus_rag": round(
            sum(
                graph[item]["citation_traceability"]
                - rag[item]["citation_traceability"]
                for item in answerable_ids
            )
            / max(1, len(answerable_ids)),
            4,
        ),
        "paired_latency_delta_ms": {
            "median_graphrag_minus_rag": round(statistics.median(latency_delta), 2),
            "mean_graphrag_minus_rag": round(statistics.mean(latency_delta), 2),
        },
    }


def call_service(
    base: str, uid: str, scope: str, question: str, mode: str, token: str, timeout: float
) -> dict:
    url = f"{base.rstrip('/')}/users/{uid}/scopes/{scope}/ask"
    body = json.dumps({"question": question, "mode": mode}, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        status = getattr(error, "code", None)
        return {
            "answer": "",
            "sources": [],
            "latency_ms": (time.perf_counter() - started) * 1000,
            "error": type(error).__name__,
            **({"http_status": status} if isinstance(status, int) else {}),
        }
    result["latency_ms"] = (time.perf_counter() - started) * 1000
    return result


def self_test(questions: list[dict], synonyms: dict[str, list[str]]) -> dict:
    """Exercise scoring with synthetic in-memory transport; never label it model output."""
    rows = []
    for item in questions:
        if item["must_abstain"]:
            response = {"answer": "依据不足，无法确认。", "sources": [], "latency_ms": 1.0}
        else:
            terms = item["expected_terms"]
            response = {
                "answer": " ".join(terms) + " [1]",
                "sources": [
                    {
                        "ref": 1,
                        "document": "synthetic",
                        "location": "p1",
                        "text": " ".join(terms),
                    }
                ],
                "latency_ms": 1.0,
            }
        rows.append(score_one(item, response, synonyms))

    first = next(
        item
        for item in questions
        if not item["must_abstain"] and synonyms.get(item["expected_terms"][0])
    )
    term = first["expected_terms"][0]
    variant = synonyms[term][0]
    synonym_response = {
        "answer": f"{variant} [1]",
        "sources": [
            {
                "ref": 1,
                "document": "synthetic",
                "location": "p1",
                "text": term,
            }
        ],
        "latency_ms": 1.0,
    }
    wrong_response = {
        "answer": "23:00 [1]",
        "sources": [
            {
                "ref": 1,
                "document": "synthetic",
                "location": "p1",
                "text": "22:00",
            }
        ],
        "latency_ms": 1.0,
    }
    citation_response = {
        "answer": f"{variant} [2]",
        "sources": [
            {
                "ref": 1,
                "document": "synthetic",
                "location": "p1",
                "text": term,
            }
        ],
        "latency_ms": 1.0,
    }
    unsupported_synonym = {
        "answer": f"{variant} [1]",
        "sources": [
            {
                "ref": 1,
                "document": "synthetic",
                "location": "p1",
                "text": "与问题无关的合成证据",
            }
        ],
        "latency_ms": 1.0,
    }
    abstain_item = next(item for item in questions if item["must_abstain"])
    abstain_with_citation = {
        "answer": "依据不足，无法确认 [1]",
        "sources": [
            {
                "ref": 1,
                "document": "synthetic",
                "location": "p1",
                "text": "不应引用的合成证据",
            }
        ],
        "latency_ms": 1.0,
    }
    error_response = {
        "answer": "",
        "sources": [],
        "error": "TimeoutError",
        "http_status": 429,
        "latency_ms": 1.0,
    }
    return {
        "kind": "self-test-only",
        "scoring_policy": "normalized_substring_with_explicit_synonyms",
        "summary": summarize(rows, synthetic=True),
        "scoring_contract_checks": {
            "synonym_rescue": score_one(first, synonym_response, synonyms),
            "wrong_answer": score_one(first, wrong_response, synonyms),
            "unsupported_citation": score_one(first, citation_response, synonyms),
            "unsupported_synonym_evidence": score_one(
                first, unsupported_synonym, synonyms
            ),
            "abstention_with_citation": score_one(
                abstain_item, abstain_with_citation, synonyms
            ),
            "request_error": score_one(first, error_response, synonyms),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=ROOT / "questions30.json")
    parser.add_argument("--synonyms", type=Path, default=ROOT / "semantic_groups.json")
    parser.add_argument("--base-url")
    parser.add_argument("--uid", default="demo")
    parser.add_argument("--scope", default="personal")
    parser.add_argument(
        "--modes", default="rag,graphrag", help="rag,graphrag; graphrag maps to the hybrid mode"
    )
    parser.add_argument("--model", help="Deployment model identifier (operator supplied)")
    parser.add_argument("--token-env", default="CAMPUS_AI_TOKEN")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument(
        "--min-interval",
        type=float,
        default=0,
        help="minimum seconds between request starts; wait time is excluded from latency",
    )
    parser.add_argument(
        "--fail-under-accuracy",
        type=float,
        help="Return non-zero when any live mode is below this accuracy",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.min_interval < 0:
        parser.error("--min-interval must be non-negative")
    questions = load_questions(args.questions)
    synonyms = load_synonyms(args.synonyms, questions)
    if args.self_test:
        result = self_test(questions, synonyms)
        result["dataset_sha256"] = hashlib.sha256(args.questions.read_bytes()).hexdigest()
        result["synonyms_sha256"] = hashlib.sha256(args.synonyms.read_bytes()).hexdigest()
    else:
        if not args.base_url:
            raise SystemExit(
                "provide --base-url for a real run, or --self-test for scoring validation"
            )
        token = os.environ.get(args.token_env, "")
        url = urlsplit(args.base_url)
        if (
            not token
            or not args.model
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or (
                url.scheme != "https"
                and not (
                    url.scheme == "http"
                    and url.hostname in {"127.0.0.1", "localhost", "::1"}
                )
            )
        ):
            parser.error("require token, --model and trusted HTTPS or loopback service")
        if not all(
            re.fullmatch(r"[A-Za-z0-9_-]{1,48}", value)
            for value in (args.uid, args.scope)
        ):
            parser.error("invalid synthetic test scope")
        modes = [item.strip() for item in args.modes.split(",") if item.strip()]
        if not modes or any(label not in {"rag", "graphrag"} for label in modes):
            raise SystemExit("mode must be rag or graphrag")
        if len(modes) != len(set(modes)):
            raise SystemExit("modes must not repeat")
        plan = execution_plan(len(questions), modes)
        responses = {label: [] for label in modes}
        last_started = None
        for item, order in zip(questions, plan):
            for label in order:
                wait = pace_delay(last_started, time.monotonic(), args.min_interval)
                if wait:
                    time.sleep(wait)
                last_started = time.monotonic()
                mode = "rag" if label == "rag" else "hybrid"
                response = call_service(
                    args.base_url,
                    args.uid,
                    args.scope,
                    item["question"],
                    mode,
                    token,
                    args.timeout,
                )
                responses[label].append(score_one(item, response, synonyms))
        results = {label: summarize(rows) for label, rows in responses.items()}
        result = {
            "kind": "live-service-run",
            "scoring_policy": "normalized_substring_with_explicit_synonyms",
            "model_reported_by_operator": args.model,
            "model_label_caveat": "operator-supplied deployment or router label, not proof of an exact upstream model",
            "utc": datetime.now(timezone.utc).isoformat(),
            "dataset_sha256": hashlib.sha256(args.questions.read_bytes()).hexdigest(),
            "synonyms_sha256": hashlib.sha256(args.synonyms.read_bytes()).hexdigest(),
            "modes": {"rag": "rag", "graphrag": "hybrid"},
            "evaluation_design": {
                "same_frozen_questions": True,
                "same_corpus_and_index": True,
                "same_model_route": True,
                "question_order": "original frozen order",
                "mode_order": "alternating: even questions use the listed order, odd questions reverse it",
                "request_count": sum(len(order) for order in plan),
                "min_interval_seconds": args.min_interval,
                "pace_wait_excluded_from_latency": True,
                "automatic_retries": False,
            },
            "execution_order": [
                {"id": item["id"], "modes": order}
                for item, order in zip(questions, plan)
            ],
            "results": results,
        }
        if set(modes) == {"rag", "graphrag"}:
            result["paired"] = paired_summary(
                responses["rag"], responses["graphrag"]
            )
            reported_delta = round(
                results["graphrag"]["citation_traceability"]
                - results["rag"]["citation_traceability"],
                4,
            )
            if (
                abs(
                    result["paired"][
                        "citation_traceable_delta_graphrag_minus_rag"
                    ]
                    - reported_delta
                )
                > 1e-4
            ):
                raise RuntimeError("paired citation delta disagrees with mode summaries")
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    failed = any(x["errors"] for x in result.get("results", {}).values())
    if args.fail_under_accuracy is not None and result["kind"] == "live-service-run":
        failed = failed or any(
            mode["accuracy"] < args.fail_under_accuracy
            for mode in result["results"].values()
        )
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

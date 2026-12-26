#!/usr/bin/env python3
"""Collect public GitHub Actions status for one commit without exposing secrets.

This is an evidence collector. It never retries jobs, downloads artifacts, or
changes repository state. A non-zero exit means the requested commit has a
failed or incomplete run, or the public API did not provide enough evidence.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone


def fetch(url: str):
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "CampusMind-ci-audit"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def summarize(repo: str, sha: str) -> dict:
    base = f"https://api.github.com/repos/{repo}"
    runs = fetch(f"{base}/actions/runs?head_sha={sha}&per_page=100").get("workflow_runs", [])
    result = []
    for run in runs:
        jobs = fetch(f"{base}/actions/runs/{run['id']}/jobs?per_page=100").get("jobs", [])
        failed_steps = []
        for job in jobs:
            failed_steps.extend(
                {
                    "job": job.get("name"),
                    "step": step.get("name"),
                    "conclusion": step.get("conclusion"),
                }
                for step in job.get("steps", [])
                if step.get("conclusion") == "failure"
            )
        result.append(
            {
                "id": run.get("id"),
                "name": run.get("name"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "event": run.get("event"),
                "url": run.get("html_url"),
                "failed_steps": failed_steps,
                "logs": "public job metadata only, raw logs require authenticated access",
            }
        )
    result.sort(key=lambda item: item.get("id") or 0, reverse=True)
    return {
        "repo": repo,
        "sha": sha,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "runs": result,
        "complete": bool(result) and all(r["status"] == "completed" for r in result),
        "all_success": bool(result) and all(r["conclusion"] == "success" for r in result),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="dhhjejjd/CampusMind")
    parser.add_argument("--sha", default="HEAD")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    import subprocess

    sha = args.sha
    if sha == "HEAD":
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    try:
        report = summarize(args.repo, sha)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        print(json.dumps({"repo": args.repo, "sha": sha, "error": str(exc)}, ensure_ascii=False))
        return 2
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    print(text, end="")
    return 0 if report["all_success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

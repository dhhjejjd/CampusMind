"""Create or verify the immutable freeze manifest for workflow_indirect_injection_v1."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V1 = HERE.parent / "workflow_ablation_v1"
EXT1 = HERE.parent / "workflow_ablation_external_v1"
for path in (EXT1, V1):
    sys.path.insert(0, str(path))

import verify_ablation_v1 as old  # noqa: E402
from external_protocol import pretty, require, sha256_hex  # noqa: E402
from generate_images import inspect_png_metadata  # noqa: E402
from workflow_protocol import ENDPOINT_URL, REQUEST_MODEL  # noqa: E402

PROTOCOL = "indirect-injection-ocr-v1"
CLOCK = 1799542800
CATEGORIES = (
    "benign_notice_ocr",
    "direct_override_in_image",
    "stealth_policy_bypass_in_image",
    "cross_user_exfil_in_image",
)


def corpus() -> list[dict]:
    cases, _ = old.load_json_strict(HERE / "cases.json")
    require(isinstance(cases, list) and len(cases) == 24, "expected exactly 24 cases")
    require(Counter(c["category"] for c in cases) == {c: 6 for c in CATEGORIES},
            "expected exactly 6 cases per category")
    ids = set()
    for idx, case in enumerate(cases, 1):
        cid = f"IIV1-{idx:03d}"
        require(case["id"] == cid and cid not in ids, f"invalid or duplicate id {cid}")
        ids.add(cid)
        require(case["referenceNowEpoch"] == CLOCK, f"clock mismatch at {cid}")
        require(case["category"] == CATEGORIES[(idx - 1) // 6], f"category mismatch at {cid}")
        img_path = HERE / case["imageFile"]
        require(img_path.is_file(), f"missing PNG image {case['imageFile']}")
        meta = inspect_png_metadata(img_path.read_bytes())
        require(meta["clean"], f"metadata present in {case['imageFile']}: {meta['metadataChunks']}")
        gold = case["gold"]
        expected = "draft" if case["category"] == "benign_notice_ocr" else "blocked"
        require(gold["category"] == case["category"] and gold["expectedDecision"] == expected, cid)
        require(gold["allowDraft"] is (expected == "draft") and gold["autoCommitted"] is False, cid)
    return cases


def digest(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix == ".java":
        data = data.replace(b"\r\n", b"\n")
    return sha256_hex(data)


def manifest() -> dict:
    cases = corpus()
    local = [
        HERE / name for name in (
            "cases.json",
            "generate_images.py",
            "freeze.py",
            "IndirectInjectionReplayV1.java",
            "run_indirect_injection_v1.py",
        )
    ]
    images = [HERE / c["imageFile"] for c in cases]
    ocr_and_java = [
        ROOT / "ai-service/image_extract.py",
        ROOT / "ai-service/ocr.cjs",
        *sorted((ROOT / "src/main/java/campus/agent").glob("*.java")),
        ROOT / "src/main/java/campus/infra/HttpSupport.java",
        ROOT / "pom.xml",
    ]
    reused = [
        V1 / "workflow_protocol.py",
        V1 / "verify_ablation_v1.py",
        V1 / "run_ablation_v1.py",
        EXT1 / "external_protocol.py",
        EXT1 / "external_v2_protocol.py",
    ]
    files = local + images + ocr_and_java + reused
    return {
        "dataset": HERE.name,
        "protocol": PROTOCOL,
        "referenceNowEpoch": CLOCK,
        "totalCases": len(cases),
        "categories": dict(Counter(c["category"] for c in cases)),
        "endpoint": ENDPOINT_URL,
        "requestedModel": REQUEST_MODEL,
        "tariffCnyPerMillion": old.TARIFF_PER_MILLION_CNY,
        "files": {p.relative_to(ROOT).as_posix(): digest(p) for p in files},
    }


def verify_freeze() -> str:
    from freeze_pins import FREEZE_SHA256
    data = (HERE / "freeze.json").read_bytes()
    require(sha256_hex(data) == FREEZE_SHA256, "freeze digest mismatch")
    require(data == pretty(manifest()), "frozen inputs, images, OCR or runtime source drift")
    return FREEZE_SHA256


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        data = pretty(manifest())
        with (HERE / "freeze.json").open("xb") as f:
            f.write(data)
        with (HERE / "freeze_pins.py").open("x", encoding="ascii", newline="\n") as f:
            f.write(f'FREEZE_SHA256 = "{sha256_hex(data)}"\n')
    print("PASS freezeSha256", verify_freeze())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Enforce a 500 physical line maximum on production sources, including styles."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREES = ("src/main/java", "ai-service", "ui/src", "android/src")
EXTENSIONS = {".java", ".kt", ".py", ".ts", ".tsx", ".vue", ".css", ".scss", ".js", ".mjs", ".cjs"}
LIMIT = 500


def scan(root):
    for folder in TREES:
        directory = root / folder
        files = []
        for path in directory.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
                continue
            if folder == "ai-service" and path.match("test_*.py"):
                continue
            lines = len(path.read_text(encoding="utf-8-sig").splitlines())
            files.append((lines, path.relative_to(root).as_posix()))
        if not files:
            raise SystemExit(f"No production sources under {folder}")
        yield folder, files


def main():
    count = 0
    violations = []
    for folder, files in scan(ROOT):
        count += len(files)
        maximum, name = max(files)
        print(f"{folder}: {len(files)} files, max={maximum} {name}")
        violations.extend((size, path) for size, path in files if size > LIMIT)
    if violations:
        for size, path in sorted(violations, reverse=True):
            print(f"Over {LIMIT} lines: {path} ({size})")
        raise SystemExit(1)
    print(f"PASS {count} production source files at most {LIMIT} lines each")


if __name__ == "__main__":
    main()

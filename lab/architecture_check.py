"""Fail on campus wildcard imports, infra boundary violations and package cycles.

Source edges include explicit/unused imports and fully qualified references.
--classes adds independent class-file edges from the JDK's jdeps. --report
changes verbosity only. Neither pass infers reflection or runtime wiring.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


INFRA = "campus.infra"
INFRA_CLIENTS = {
    "campus", "campus.agent", "campus.community", "campus.event", "campus.venue", "campus.study",
    "campus.web", "campus.schedule", "campus.access", "campus.booking",
}

# Java translates eligible Unicode escapes before interpreting comments.
ESCAPE = re.compile(r"\\\\|\\u+([0-9a-fA-F]{4})")
NON_CODE = re.compile(
    r'//[^\r\n]*|/\*.*?\*/|"""(?:\\.|[^"\\]|"(?!""))*"""'
    r"""|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", re.S,
)
IDENT = r"(?:[^\W\d]|\$)[\w$]*"
QUALIFIED = rf"{IDENT}(?:\s*\.\s*{IDENT})*"
DECLARATION = re.compile(r"(?<![\w$])(package|import)(?![\w$])")
NAME = re.compile(rf"\s+(static\s+)?({QUALIFIED})(\s*\.\s*\*)?\s*;")
REFERENCE = re.compile(rf"(?<![\w$]){IDENT}(?:\s*\.\s*{IDENT})+")


@dataclass(frozen=True)
class Dependency:
    source: str
    target: str
    location: str
    kind: str
    name: str

    @property
    def is_wildcard(self) -> bool:
        return self.name.endswith(".*")

    def __str__(self) -> str:
        return f"{self.location}: {self.kind} {self.name} ({self.source} -> {self.target})"


def parse(path: Path, root: Path) -> tuple[str, list[tuple[str, str, str]]]:
    """Extract names after removing non-code, retaining physical source locations."""
    relative = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8-sig")
    # Preserve physical LF offsets. Escaped line terminators still end // comments.
    def translate(match: re.Match) -> str:
        return chr(int(match[1], 16)).replace("\n", "\r") if match[1] else match[0]

    text = ESCAPE.sub(translate, text)
    text = NON_CODE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), text)
    if any(token in text for token in ('"', "'", '/*')):
        raise ValueError(f"{relative}: unterminated literal or comment")

    def location(start: int) -> str:
        return f"{relative}:{text.count(chr(10), 0, start) + 1}"

    package = None
    names = []
    body = list(text)
    for keyword in DECLARATION.finditer(text):
        where = location(keyword.start())
        match = NAME.match(text, keyword.end())
        if not match:
            raise ValueError(f"{where}: cannot parse {keyword[0]}")
        static, name, star = match.groups()
        name = re.sub(r"\s", "", name)
        if keyword[0] == "package":
            if package or static or star:
                raise ValueError(f"{where}: invalid package declaration")
            package = name
        elif name == "campus" or name.startswith("campus."):
            names.append((where, "import static" if static else "import", name + (".*" if star else "")))
        body[keyword.start():match.end()] = " " * (match.end() - keyword.start())
    if not package or (package != "campus" and not package.startswith("campus.")):
        raise ValueError(f"{relative}: missing or unexpected campus package")
    for ref in REFERENCE.finditer("".join(body)):
        name = re.sub(r"\s", "", ref[0])
        if name.startswith("campus."):
            names.append((location(ref.start()), "reference", name))
    return package, names


def package_for_import(name: str, packages: set[str]) -> str:
    # Resolve nested types and static members to the longest declared package.
    candidate = name
    while candidate not in packages and "." in candidate:
        candidate = candidate.rsplit(".", 1)[0]
    if candidate not in packages:
        raise ValueError(f"no declared package for {name}")
    return candidate


def jdk_tool(name: str) -> str:
    executable = shutil.which(name)
    if not executable and os.getenv("JAVA_HOME"):
        executable = shutil.which(name, path=str(Path(os.environ["JAVA_HOME"]) / "bin"))
    if not executable:
        raise ValueError(f"{name} unavailable; set JAVA_HOME or PATH to a JDK")
    return executable


def verify_origins(classes: Path, files: set[str], sources: set[str]) -> None:
    """Check the class-file source attribute, including secondary and anonymous classes."""
    javap = jdk_tool("javap")
    names = sorted(name.replace(".", "/") for name in files)
    # Batch relative paths to avoid one JVM per file and the Windows command length limit.
    for start in range(0, len(names), 100):
        batch = names[start:start + 100]
        result = subprocess.run(
            [javap, "-J-Duser.language=en", "-J-Dfile.encoding=UTF-8", "-v",
             *(name + ".class" for name in batch)],
            cwd=classes, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
        )
        if result.returncode:
            raise ValueError("javap failed to inspect compiled class origins")
        blocks = re.split(r"(?m)^Classfile ", result.stdout)[1:]
        if len(blocks) != len(batch):
            raise ValueError("incomplete javap output")
        for name, block in zip(batch, blocks):
            owner = re.search(r"(?m)^\s*this_class:\s+#\d+\s+// (\S+)$", block)
            source = re.search(r'(?m)^SourceFile: "([^"/\\]+)"$', block)
            # javap quotes binary names with a hyphen, e.g. "campus/package-info".
            if not owner or owner[1] not in (name, f'"{name}"') or not source:
                raise ValueError(f"invalid class identity or missing SourceFile: {name}")
            path = name.rpartition("/")[0] + "/" + source[1]
            if path not in sources:
                raise ValueError(f"unexpected compiled source: {path} ({name}), rebuild from clean sources")


def class_dependencies(classes: Path, expected: set[str], packages: set[str],
                       sources: set[str]) -> list[Dependency]:
    """Read all internal class references. Never silently pass an empty/partial scan."""
    files = {p.relative_to(classes).with_suffix("").as_posix().replace("/", ".")
             for p in (classes / "campus").rglob("*.class")}
    missing = expected - files
    if not files or missing:
        raise ValueError(f"missing compiled classes in {classes}: {sorted(missing)}")
    result = subprocess.run(
        [jdk_tool("jdeps"), "-verbose:class", "-filter:none", str(classes.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
    )
    if result.returncode:
        raise ValueError(f"jdeps failed ({result.returncode}): {(result.stderr or result.stdout)[:500]}")
    seen = set()
    uses = []
    for match in re.finditer(r"^[ \t]+(campus\.\S+)\s+->\s+(\S+)", result.stdout, re.M):
        owner, target = match.groups()
        seen.add(owner)
        package = owner.rsplit(".", 1)[0]
        if package not in packages or owner not in files:
            raise ValueError(f"unexpected compiled class: {owner}, rebuild from clean sources")
        if target.startswith("campus."):
            if target not in files:
                raise ValueError(f"unresolved campus class: {owner} -> {target}")
            uses.append(Dependency(package, target.rsplit(".", 1)[0],
                                   owner.replace(".", "/") + ".class", "jdeps", target))
    if files - seen:
        raise ValueError(f"incomplete jdeps output for {sorted(files - seen)}")
    verify_origins(classes, files, sources)
    return uses


def tarjan(packages: set[str], edges: dict[str, set[str]]) -> list[list[str]]:
    """Return SCCs. Component member order does not imply an edge."""
    indices = {}
    low = {}
    stack = []
    active = set()
    components = []

    def visit(node: str) -> None:
        indices[node] = low[node] = len(indices)
        stack.append(node)
        active.add(node)
        for child in sorted(edges[node]):
            if child not in indices:
                visit(child)
                low[node] = min(low[node], low[child])
            elif child in active:
                low[node] = min(low[node], indices[child])
        if low[node] == indices[node]:
            component = []
            while True:
                child = stack.pop()
                active.remove(child)
                component.append(child)
                if child == node:
                    break
            components.append(sorted(component))

    for package in sorted(packages):
        if package not in indices:
            visit(package)
    return sorted(components)


def check(source_root: Path, classes: Path | None = None):
    files = sorted(source_root.rglob("*.java"))
    if not files:
        raise ValueError(f"no Java sources in {source_root}")
    units = {path: parse(path, source_root) for path in files}
    packages = {package for package, _ in units.values()}
    uses = [Dependency(package, package_for_import(name, packages), location, kind, name)
            for package, names in units.values() for location, kind, name in names]
    if classes is not None:
        expected = {package + "." + path.stem for path, (package, _) in units.items()
                    if path.name != "package-info.java"}
        sources = {package.replace(".", "/") + "/" + path.name for path, (package, _) in units.items()}
        uses.extend(class_dependencies(classes, expected, packages, sources))
    edges = {package: set() for package in packages}
    for use in uses:
        if use.source != use.target:
            edges[use.source].add(use.target)
    cycles = [c for c in tarjan(packages, edges) if len(c) > 1]
    upward = [use for use in uses if use.source == INFRA and use.target != INFRA]
    return files, packages, uses, edges, cycles, upward


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).parents[1] / "src/main/java")
    parser.add_argument("--classes", type=Path, help="also verify clean compiled output, e.g. target/classes")
    parser.add_argument("--report", action="store_true", help="print all edges and SCCs, retaining strict exit status")
    args = parser.parse_args(argv)
    try:
        files, packages, uses, edges, cycles, upward = check(args.root, args.classes)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"architecture scan failed: {exc}", file=sys.stderr)
        return 2
    wildcards = [use for use in uses if use.is_wildcard]
    unauthorized = [use for use in uses if use.target == INFRA
                    and use.source != INFRA and use.source not in INFRA_CLIENTS]
    edge_count = sum(map(len, edges.values()))
    mode = "source + jdeps" if args.classes else "source"
    print(f"{mode}: {len(files)} Java files, {len(packages)} packages, {edge_count} package edges, "
          f"{len(wildcards)} wildcard imports, {len(upward)} infra upward references, "
          f"{len(unauthorized)} forbidden infra inbound references, {len(cycles)} cyclic SCCs")
    if args.report:
        print("Package edges:")
        for source in sorted(edges):
            for target in sorted(edges[source]):
                print(f"  {source} -> {target}")
        print("Strongly connected components:")
        for component in tarjan(packages, edges):
            print(f"  [{', '.join(component)}]" + (" CYCLE" if len(component) > 1 else ""))
    for group, items in (("wildcard", wildcards), ("infra outbound", upward), ("infra inbound", unauthorized)):
        for use in items:
            print(f"{group}: {use}", file=sys.stderr)
    for component in cycles:
        print(f"cyclic SCC: [{', '.join(component)}]", file=sys.stderr)
        # Cite one concrete witness per edge inside this SCC.
        witnesses = {}
        for use in uses:
            if use.source != use.target and use.source in component and use.target in component:
                witnesses.setdefault((use.source, use.target), use)
        for key in sorted(witnesses):
            print(f"  {witnesses[key]}", file=sys.stderr)
    if wildcards or unauthorized or upward or cycles:
        return 1
    print("PASS architecture boundaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

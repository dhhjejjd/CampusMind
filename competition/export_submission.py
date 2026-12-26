"""Export a deterministic, history-free CampusMind source tree. No network or Git writes."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from competition import candidate206 as source

display = importlib.import_module("competition.blind-review.export")
blind = importlib.import_module("competition.blind-review.check")
ROOT = source.ROOT
OUT = "outputs/submission-source"
WEB = "src/main/webapp/"
ASSETS = WEB + "assets/"
DDL = "src/test/resources/study-help.sql"
ANDROID_PROFILE = "android/assets/profiles/blind-review.json"
# Production inference modules only. No experiments, accounts, caches, models, or generated builds.
EXTRAS = """LICENSE
ai-service/app.py ai-service/backends.py ai-service/content.py ai-service/face.py
ai-service/face_ticket.py ai-service/graph_rag.py ai-service/knowledge.py ai-service/portable.py
ai-service/portable-requirements.txt ai-service/preflight.py ai-service/requirements.txt
ai-service/store.py ai-service/tts.py ai-service/worker.py
campus-inference/package.json campus-inference/server.mjs campus-inference/download.py
campus-inference/health.py local-llm/package.json local-llm/server.mjs
src/test/java/campus/AndroidRoutesTest.java
src/test/java/campus/AgentActionCards319Test.java src/test/java/campus/AgentContract319Test.java
src/test/java/campus/StudyMemoryTest.java src/test/java/campus/Diagnosis297Test.java
src/test/java/campus/AiControllerTest.java src/test/java/campus/ArchitectureHardening344Test.java
src/test/java/campus/Clarification224Test.java src/test/java/campus/HelpDiagnosis246Test.java
src/test/java/campus/HelpDiagnosis271Test.java src/test/java/campus/Routing283Test.java
""".split()
MODULES = {
    "Arrival230": "ArrivalCheck", "DevicePrivacy220": "DevicePrivacy", "Learning185": "LearningHub",
    "Practice248": "PracticeSession", "Review229": "ReviewSchedule", "StudyCard261": "StudyCard",
    "arrival230": "arrivalCheck", "decision254": "arrivalDecision", "helpHandoff216": "helpHandoff",
    "learning185": "learningResources", "notice186": "noticeParser", "noticePlan186": "noticePlan",
    "noticeTime227": "noticeTime", "practice248": "practiceSessions", "profileMemory220": "profileMemory",
    "wishPriority233": "wishPriority", "today180": "dailySummary", "topics217": "topics",
}
BATCH = re.compile(r"\b(?:" + "|".join(MODULES) + r")\b")
TEST_RENAMES = {
    "Ocr200.md": "OcrGuide.md",
    "Home257Test": "HomeLayoutTest",
    "Lesson255Test": "LessonContractTest",
    "Move260Test": "MoveWorkflowTest",
    "Resume245Test": "ResumeFlowTest",
    "AgentActionCards319Test": "AgentActionCardsTest",
    "AgentContract319Test": "AgentContractTest",
    "ArchitectureHardening344Test": "ArchitectureHardeningTest",
    "Clarification224Test": "ClarificationTest",
    "Diagnosis297Test": "DiagnosisTest",
    "HelpDiagnosis246Test": "HelpDiagnosisPolicyTest",
    "HelpDiagnosis271Test": "HelpDiagnosisSafetyTest",
    "Routing283Test": "RoutingTest",
    "StudyCards261Test": "StudyCardsTest",
    "WishShort256Test": "WishShortTest",
}
TEST_BATCH = re.compile(r"(?:" + "|".join(map(re.escape, TEST_RENAMES)) + r")")
NAMES = {
    "知行校园": "CampusMind", "ZHIXING CAMPUS": "CampusMind",
    "zhixing-campus": "campusmind-review", "zx-": "cm-review-",
    "南教楼": "教学楼A", "文理楼": "教学楼B", "讲堂群": "公共讲堂",
    "逸夫实验楼": "实验楼A", "逸夫楼": "实验楼",
}
LEGACY = re.compile(r"zhixing|知行校园|\bzx-|南教楼|文理楼|讲堂群|逸夫|topics217", re.I)
LEGACY_ROUTE = re.compile(r"/([a-z][a-z0-9-]*)\.jsp\b")
CLIENT_PREFIXES = ("ui/", "android/", WEB)
ROUTE_ANNOTATION = re.compile(r"@(Get|Post|Put|Delete|Patch|Request)Mapping\s*\(([^)]*)\)", re.S)
ROUTE_LITERAL = re.compile(r'"((?:/)[^"]*)"')
CLIENT_ROUTE_LITERAL = re.compile(r'"(/(?:api|compat)/[^"]*)"')
# These are exactly the Vue bindings, form references and TS type in the reviewed source.
# The scanner also flags expressions such as password: pass.value as literal secrets.
EXPRESSIONS = {
    "ui/src/DeviceKey.vue": ("password=res.value",),
    "ui/src/FaceLogin.vue": ("password:[]}>",),
    "ui/src/Login.vue": ("password: replacement.value,", "password: newPass.value,",
                         "password: pass.value }", """@password="switchTo('login')"/"""),
    "ui/src/services/AccountDesk.vue": ("password:f.password}", "password:this.pw}"),
    ASSETS+"account.js": ("password:f.password}",),
}
README = """# CampusMind · 匿名源码审阅版

本快照独立于开发仓库和历史提交，供源码构建与审查。不是安装包。未经许可不得直接提交。
在全新目录使用 Node.js 24、JDK 21（目标 Java 17）和 Maven 3.9 以上版本。

    npm ci --ignore-scripts --no-audit --no-fund
    npm run build
    mvn -B package

产物为 target/ROOT.war。首次构建须能访问依赖仓库或使用预热缓存。
Android 另需 Windows、Python 3、JAVA_HOME 和独立的 CAMPUS_ANDROID_TOOLS 目录。
核对依赖来源、模型许可与本地演示签名权限后可运行 python android/tools/bootstrap.py 和 python android/build.py。
推理服务附源代码与依赖声明，未提供模型、密钥、已配置服务或外部调用权限。

本版使用合成路网、空账号表、建表脚本和中性资源。未附真实导览、摄影及模型资产。
仅在独立环境构建。会话签发标识、浏览器存储键和示范场馆名与标准部署隔离，禁止与标准部署混用。
单元测试覆盖所列模块，真实地图、容器集成、真人与真机测试不在本快照内。
SHA256.txt 用于检查复制损坏，不能证明授权、匿名、来源或原创性。
正式提交前仍须核对第三方许可、公开代码关联、画面与元数据、团队授权和参赛资格。
"""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read(root: Path, name: str) -> str:
    path = source.safe_path(root, name)
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 4_000_000,
            "unapproved input type or size")
    return path.read_text("utf-8-sig")


def scan(name: str, text: str) -> None:
    source.member(name)
    require(not LEGACY.search(name + "\n" + text) and not BATCH.search(name),
            "non-neutral source identifier")
    # FastAPI route templates are not home-directory paths. Scope the exception to the literal pattern.
    inspected = text.replace('"/users/{uid}/', '"/route/{uid}/') if name == "ai-service/app.py" else text
    source.inspect(name, inspected)
    for value in EXPRESSIONS.get(name, ()):
        inspected = inspected.replace(value, "")
    require(not blind.scan_text(name + "\n" + inspected, name), "blind review scan failed for " + name)


def rename(text: str) -> str:
    text = BATCH.sub(lambda m: MODULES[m[0]], text)
    return TEST_BATCH.sub(lambda m: TEST_RENAMES[m[0]], text)


def transform(name: str, text: str) -> str:
    if name.startswith(("ui/", "android/", "src/test/")):
        text = rename(text)
    if name.startswith(("ui/", "src/", "android/")):
        for old, new in NAMES.items():
            text = text.replace(old, new)
    text = text.replace("lab/study-help.sql", DDL)
    if name == "android/build.py":
        text = text.replace("profile=os.environ.get('CAMPUS_PROFILE','standard')", "profile='blind-review'")
        require("profile='blind-review'" in text, "unknown Android profile selection")
    if name == "ui/src/campusProfile.ts":
        # Lock fallback and selection as well as the profile JSON. Search parameters, local storage
        # and a missing config response must not switch the review snapshot into standard mode.
        text = text.replace("fallback.standard", "fallback['blind-review']")
        text = text.replace("activeName: CampusProfileName = 'standard'", "activeName: CampusProfileName = 'blind-review'")
        text, n = re.subn(r"function explicitName\(\): CampusProfileName \| undefined \{.*?\n\}",
                          "function explicitName(): CampusProfileName | undefined {\n  return 'blind-review'\n}",
                          text, flags=re.S)
        require(n == 1, "unknown web profile selection")
    if name == "ui/twin/panel.js":
        # Never pass route names to a map provider from this isolated review build.
        text, n = re.subn(r"  function updateGoogle\(\) \{.*?\n  \}", """  function updateGoogle() {
    flat.hidden = mode === '3d'
    zoomBar.hidden = flat.hidden
    google.hidden = maps.hidden = directions.hidden = true
  }""", text, flags=re.S)
        require(n == 1, "unknown external map integration")
        text = text.replace("mode = next\n", "mode = next === 'google' ? 'flat' : next\n")
        text, n = re.subn(r"    if \(next === 'google'\) \{.*?\n    \}", "", text, flags=re.S)
        require(n == 1, "unknown external map configuration")
    if name == ASSETS + "place-guide.js":
        text = re.sub(r', "photo": "library-(?:main|east)\.webp"', "", text)
    if name == "ui/src/GeoScene.ts":
        # Models are not included. Do not generate failing GLB requests in the synthetic preview.
        text = text.replace("const VENUE_ASSETS:", "const externalModels = false\nconst VENUE_ASSETS:")
        text = text.replace("if (name && VENUE_ASSETS[name])", "if (externalModels && name && VENUE_ASSETS[name])")
        text = text.replace("  venueLoader.load('/assets/campus-world", "  if (externalModels) venueLoader.load('/assets/campus-world")
    text = text.replace("/assets/campus-overview-map.webp", "/assets/placeholder.svg")
    text = re.sub(r"/assets/twin-materials/(?:plaza|athletics)\.webp", "/assets/placeholder.svg", text)
    if name.startswith(CLIENT_PREFIXES):
        # The review export omits legacy JSP forwarding shells. Clients therefore use the
        # equivalent Spring compatibility routes that remain part of the buildable source.
        text = LEGACY_ROUTE.sub(r"/compat/\1", text)
    return text


def route_pattern(route: str) -> re.Pattern[str]:
    pieces = ["^"]
    cursor = 0
    for match in re.finditer(r"\{([^}]+)\}", route):
        pieces.append(re.escape(route[cursor:match.start()]))
        spec = match.group(1)
        pieces.append("(?:" + spec.split(":", 1)[1] + ")" if ":" in spec else "[^/]+")
        cursor = match.end()
    pieces.append(re.escape(route[cursor:]) + "$")
    return re.compile("".join(pieces))


def verify_client_routes(parts: dict[str, bytes]) -> None:
    # Ignore comments and non-path literals. AndroidRoutesTest also checks
    # composed paths with Spring's own mapping resolver after compilation.
    tokens = re.compile(r'//[^\r\n]*|/\*.*?\*/|"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|'
                        r"'(?:\\.|[^'\\])*'", re.S)
    patterns = []
    for name, data in parts.items():
        if not name.startswith("src/main/java/") or not name.endswith(".java"):
            continue
        text = tokens.sub(lambda m: m[0] if m[0].startswith('"/') else ' ', data.decode())
        if not re.search(r"@(?:Rest)?Controller\b", text):
            continue
        for kind, args in ROUTE_ANNOTATION.findall(text):
            methods = set(re.findall(r"RequestMethod\.(\w+)", args)) if kind == "Request" else {kind.upper()}
            for route in ROUTE_LITERAL.findall(args):
                if route.startswith(("/api/", "/compat/")):
                    patterns.append((route_pattern(route), methods))

    def exists(path: str, verb: str = "") -> bool:
        return any(pattern.fullmatch(path) and (not verb or not methods or verb in methods)
                   for pattern, methods in patterns)

    for name, data in parts.items():
        if not name.startswith(CLIENT_PREFIXES):
            continue
        text = data.decode()
        legacy = LEGACY_ROUTE.search(text)
        require(legacy is None, f"unresolved JSP route in {name}: {legacy.group(0) if legacy else ''}")
        if name.startswith("android/"):
            for raw in CLIENT_ROUTE_LITERAL.findall(text):
                path = raw.split("?", 1)[0]
                if path in {"/api/", "/compat/"} or path.endswith("/"):
                    continue
                require(exists(path), f"Android route has no backend mapping: {name}: {path}")
                if name.startswith("android/src/"):
                    require(path.startswith("/api/"), "Android must use API routes")
                    if path.startswith(("/api/auth/", "/api/attendance/")):
                        require(path in {"/api/auth/" + v for v in ("login", "logout", "me", "refresh", "register")}
                                | {"/api/attendance/" + v for v in ("issue", "status", "verify")},
                                "unreviewed Android action")
        for path in re.findall(r"/compat/[a-z][a-z0-9-]*", text):
            require(exists(path), f"compat route has no backend mapping: {name}: {path}")

    library = parts["android/src/LibraryApi.java"].decode()
    require('return "/personal/"+id;' in library and 'checked(row)+"/preview"' in library
            and 'api.base+ROOT+path' in library, "review Android knowledge URL composition")
    for verb, paths in {
        "GET": "student-chat todo study-help peer-study personal-plan rounds knowledge/personal/id/preview",
        "POST": "student-chat study-help demand peer-study study-lab personal-plan rounds",
        "PUT": "knowledge/personal/id", "DELETE": "knowledge/personal/id",
    }.items():
        for suffix in paths.split():
            require(exists("/api/" + suffix, verb), f"missing Android mapping: {verb} {suffix}")


def synthetic_assets(root: Path) -> dict[str, str]:
    profiles = display.collect(root)
    config = display.SYNTHETIC_CONFIG
    geo = {"notice": "合成路网，非实地导航", "boundary": [[60, 100], [1380, 100], [1380, 1460], [60, 1460]],
           "green": [], "buildings": [], "roads": [], "points": {}, "pois": []}
    kinds = ("arena", "field", "library", "library", "hall", "hall")
    landmarks = []
    for i, v in enumerate(config["venues"], 1):
        x, y = 320 + (i-1) % 3 * 400, 400 + (i-1) // 3 * 680
        footprint = [[x-90, y-65], [x+90, y-65], [x+90, y+65], [x-90, y+65]]
        geo["buildings"].append([i, footprint, 3])
        geo["points"][str(i)] = [x, y+85]
        geo["pois"].append(dict(id=i, name=v["name"], pos=[x, y], anchor=i, gap=20))
        landmarks.append(dict(id=v["id"], name=v["name"], x=(x-720)/20, z=(y-740)/20,
                              w=8, d=6, h=5, kind=kinds[i-1]))
    for i, gate, x, y in [(7, "北门", 720, 100), (8, "东门", 1380, 1165)]:
        geo["points"][str(i)] = [x, y]
        geo["pois"].append(dict(id=i, name=gate, pos=[x, y], anchor=i, gap=0))
    geo["roads"] = [[a, b, "footway"] for a, b in [(1, 2), (2, 3), (4, 5), (5, 6), (6, 8), (2, 7), (1, 4), (3, 6)]]
    return {
        "README.md": README,
        "LICENSE.txt": read(root, "LICENSE"),
        ANDROID_PROFILE: profiles["android/campus-profile.json"].decode(),
        ASSETS + "campus-profile.json": profiles["web/campus-profile.json"].decode(),
        ASSETS + "campus-config.json": profiles["web/campus-config.json"].decode(),
        ASSETS + "campus-geo.json": display.canonical(geo).decode(),
        ASSETS + "campus-landmarks.json": display.canonical({"buildings": landmarks}).decode(),
        WEB + "WEB-INF/guides.json": "[]\n",
    }


def collect(root: Path) -> dict[str, bytes]:
    original = source.collect(root)
    inputs = {name: data.decode() for name, data in original.items()
              if name not in {"SHA256.txt", "README.md"} and not name.lower().endswith(".jsp")}
    inputs.update({name: read(root, name) for name in EXTRAS})
    inputs.update(synthetic_assets(root))
    inputs[DDL] = inputs.pop("lab/study-help.sql")
    parts = {}
    seen = set()
    for path, text in sorted(inputs.items()):
        key = rename(path) if path.startswith(("ui/", "android/", "src/test/")) else path
        require(key.casefold() not in seen, "output path collision")
        seen.add(key.casefold())
        require(PurePosixPath(key).parts[0] in {"src", "ui", "ai-service", "android",
                "campus-inference", "local-llm"} or "/" not in key, "unexpected source directory")
        value = transform(path, text)
        scan(key, value)
        parts[key] = value.encode()
    verify_client_routes(parts)
    parts["SHA256.txt"] = "".join(hashlib.sha256(b).hexdigest() + "  " + key + "\n"
                                 for key, b in sorted(parts.items())).encode("ascii")
    return parts


def verify(tree: Path, parts: dict[str, bytes]) -> None:
    def inaccessible(error):
        raise error
    observed = set()
    expected_dirs = {p.as_posix() for name in parts for p in PurePosixPath(name).parents}
    for path, dirs, files in os.walk(tree, followlinks=False, onerror=inaccessible):
        for name in dirs + files:
            key = (Path(path) / name).relative_to(tree).as_posix()
            p = source.safe_path(tree, key)
            if name in dirs:
                require(key in expected_dirs, "unexpected directory")
                continue
            require(key in parts, "unexpected output")
            info = p.stat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == len(parts[key])
                    and p.read_bytes() == parts[key], "output content changed")
            observed.add(key)
    require(observed == parts.keys(), "incomplete output")


def export(root: Path, out: str, parts: dict[str, bytes], verify_only: bool) -> None:
    source.member(out)
    require(out.startswith("outputs/"), "choose a new subdirectory of outputs/")
    parent = source.safe_path(root, PurePosixPath(out).parent.as_posix(), not verify_only)
    target = root / out
    if verify_only:
        verify(source.safe_path(root, out), parts)
        return
    require(not os.path.lexists(target), "refusing to replace an existing directory")
    with tempfile.TemporaryDirectory(dir=parent, prefix="source-review-") as tmp:
        tree = Path(tmp) / "tree"
        tree.mkdir()
        for name, data in parts.items():
            source.member(name)
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        verify(tree, parts)
        tree.rename(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=OUT, help="new directory under outputs/")
    parser.add_argument("--verify", action="store_true", help="check the exact source tree before building")
    args = parser.parse_args()
    parts = collect(ROOT)
    export(ROOT, args.out, parts, args.verify)
    print("VERIFIED" if args.verify else "EXPORTED", len(parts), "files",
          "sha256(manifest)=" + hashlib.sha256(parts["SHA256.txt"]).hexdigest(),
          "submissionReady=false")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, UnicodeError) as error:
        print("Source export blocked:", type(error).__name__, file=sys.stderr)
        raise SystemExit(2)

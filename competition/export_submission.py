"""Export a deterministic, history-free CampusMind source tree. No network or Git writes."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from competition import candidate206 as source

display = importlib.import_module("competition.blind-review.export")
blind = importlib.import_module("competition.blind-review.check")
ROOT = source.ROOT
# This is deliberately a review-only artifact location.  It is ignored by Git
# and can be replaced with an absolute, outside-the-repository directory by
# callers that need a hand-off bundle.
OUT = "outputs/blind-submission"
WEB = "src/main/webapp/"
ASSETS = WEB + "assets/"
DDL = "src/test/resources/study-help.sql"
WORKFLOW_DDL = {
    "local-schema.sql": "src/test/resources/workflow-schema.sql",
    "lab/20261129-identity.sql": "src/test/resources/workflow-identity.sql",
}
# Pin the reviewed DDL only, not the source databases or their sample records.
DDL_SHA256 = {
    "local-schema.sql": "a9c4dfa4260f7c6f7f9549341879f93c2a9193985c290492d5c94d56462007ab",
    "lab/20261129-identity.sql": "5cd96e1734842a944fbc3b7a972f2a3b0a3fe10c7c15219b7f2d0ab8ffd69b15",
}
ANDROID_PROFILE = "android/assets/profiles/blind-review.json"
# Production inference modules only. No experiments, accounts, caches, models, or generated builds.
EXTRAS = """LICENSE
ai-service/app.py ai-service/app_runtime.py ai-service/backends.py ai-service/content.py ai-service/face.py
ai-service/face_handlers.py ai-service/face_ticket.py ai-service/graph_rag.py ai-service/graph_index.py
ai-service/graph_parsing.py ai-service/graph_ranking.py ai-service/graph_semantics.py
ai-service/knowledge.py ai-service/knowledge_verify.py ai-service/portable.py ai-service/policy_guard.py
ai-service/image_extract.py ai-service/ocr.cjs
ai-service/policy_snapshot.py ai-service/policy_graph.json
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
WORLD = ASSETS + "campus-world-neutral.glb"
NEUTRAL_MAP = ASSETS + "campus-geo-neutral.json"
VENUE_NODES = ("Arena", "Track", "LibraryMain", "LibraryEast", "LectureHalls", "SouthTeaching")
BINARY_ASSETS = blind.BINARY_ASSETS
# An independent hash of the decoded, top-to-bottom RGB8 pixels of each
# reviewed frame. Re-encoding a file must not change this commitment.
FRAME_DIR = blind.FRAME_DIR
FRAME_MANIFEST = blind.FRAME_MANIFEST
FRAME_RGB_SHA256 = {
    "01-composite-partial-confirm.png": "f4131b4c137073feb3a77d8c4fdd44797d64c9a41c087599a6d06f7c64f0eb91",
    "02-undo-and-revision-guard.png": "f1d3e5efd6f949e6a9c7c78d55c41777a59eb2ced9b7cbb243c1b8563c1b89d0",
    "03-anti-hijack-qa.png": "2128ddfe02caed2082c0c3c9865e0d6eee2d01292cd0465fa5820ec14acc6b9e",
    "04-offline-ocr-preview.png": "584a7db307e732582236c5908bb9fd0181464f8e2bc0a30137500275fb049242",
    "05-3d-venue-route.png": "0a3d4566efc12b12fbbd310eef43a95394868d05a3b6711a2b369a52a49d75c7",
    "06-mobile-or-fallback.png": "bba859e501871307665e3bf545eeff253f9373d17680a2bb843cba7185b380f1",
}
FRAME_PNGS = tuple(FRAME_DIR + "/" + name for name in FRAME_RGB_SHA256)
FRAME_MEMBERS = {FRAME_MANIFEST, *FRAME_PNGS}
FRAME_LIMIT = 250 * 1024
FRAME_WIDTH, FRAME_HEIGHT = 1280, 800
BATCH = re.compile(r"\b(?:Arrival230|DevicePrivacy220|Learning185|Practice248|Review229|StudyCard261|"
    r"arrival230|decision254|helpHandoff216|learning185|notice186|noticePlan186|noticeTime227|practice248|"
    r"profileMemory220|wishPriority233|today180|topics217|goal275|tools275|split191|guard187|entry187|strategy179)\b")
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
# Match file names and raw bytes (including binary metadata). A drive path
# must start a token: https:// and the JS time regex \d:\d are not paths.
PRIVATE_ASSETS = {
    "campus-world-v3.glb", "campus-overview-source.jpg", "campus-overview-map.webp",
    "campus-panorama.webp", "campus-plan-map.webp", "library-east.webp", "library-main.webp",
}
BLOCKED_DIRS = {".git", ".github", "lab", "blender-project", "docs", "work", "outputs",
                "target", "competition", "node_modules", "__pycache__"}
REVERSE_RULES = {
    "owner": rb"dhhjejjd",
    "email": rb"codex@localhost",
    "host": rb"github\.com",
    "legacy": rb"\.zhixing-campus",
    "local_path": rb"(?<![a-z0-9_\\])[a-z]:[\\/]|/(?:home|users)/[a-z0-9_.-]+(?=[\\/\s\"'\x60]|$)",
    "private_asset": b"|".join(re.escape(asset.encode()) for asset in sorted(PRIVATE_ASSETS)),
}
REVERSE_FORBIDDEN = re.compile(
    b"|".join(b"(?P<" + key.encode() + b">" + rule + b")" for key, rule in REVERSE_RULES.items()),
    re.IGNORECASE,
)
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
README = """# CampusMind · 匿名源码审阅版

本包提供独立构建所需的项目源码和匿名演示资源，不含开发仓库及历史提交。
在全新目录使用 Node.js 24、JDK 21（目标 Java 17）和 Maven 3.9 以上版本。

    npm ci --ignore-scripts --no-audit --no-fund
    npm run typecheck
    npm run build
    mvn -B package

产物为 target/ROOT.war。首次构建须能访问依赖仓库或使用预热缓存。
Android 另需 Windows、Python 3、JAVA_HOME 和独立的 CAMPUS_ANDROID_TOOLS 目录。
核对依赖来源、模型许可与本地演示签名权限后可运行 python android/tools/bootstrap.py 和 python android/build.py。
推理服务附源代码与依赖声明，未提供模型、密钥、已配置服务或外部调用权限。

本版使用合成路网、空账号表、建表脚本和中性资源。随包提供一份项目生成的
`campus-world-neutral.glb` 与五张轻量平铺材质贴图。它们不是测绘级 BIM、
摄影测量或真实人流传感器数据，来源与许可仍需按清单人工复核。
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
    require(not blind.scan_text(name + "\n" + inspected, name), "blind review scan failed for " + name)


def rename(text: str) -> str:
    return TEST_BATCH.sub(lambda m: TEST_RENAMES[m[0]], text)


def neutral_metadata(name: str, text: str) -> str:
    """Keep dependency resolutions, integrity values, licences and attribution intact."""
    if name == "package-lock.json":
        lock = json.loads(text)
        for package in lock["packages"].values():
            # Only sponsorship links are optional. An unexpected new Git
            # dependency must fail the reverse scan, not become a broken URL.
            if "github.com" in str(package.get("funding", "")).lower():
                del package["funding"]
        return json.dumps(lock, ensure_ascii=False, indent=2) + "\n"
    if name == "android/Ocr200.md":
        return re.sub(r"\[([^\]]+)\]\(https://github\.com/[^)]+\)", r"\1", text)
    if name == "android/ZXing-LICENSE.txt":
        return text.replace("https://github.com/zxing/zxing/tree/zxing-3.5.3",
                            "Source: ZXing project, tag zxing-3.5.3")
    return text


def neutral_network(text: str, geo: dict) -> str:
    """Project the very same synthetic roads and entrances as the review GLB."""
    venues = display.SYNTHETIC_CONFIG["venues"]
    entrances = {}
    for poi, venue in zip(geo["pois"][:len(venues)], venues, strict=True):
        anchor = poi["anchor"]
        # In the reviewed synthetic map each venue ID is its road entry ID.
        require(poi["name"] == venue["name"] and type(anchor) is int and anchor == poi["id"]
                and str(anchor) in geo["points"] and anchor not in entrances, "unmatched synthetic entrance")
        entrances[anchor] = venue["id"]

    def node(i):
        return entrances.get(int(i), f"junction-{i}")

    points = {node(i): [(x-720)/20, (y-780)/20] for i, (x, y) in geo["points"].items()}
    roads = [[node(a), node(b)] for a, b, _ in geo["roads"]]
    begin = text.index("  // Hand-traced")
    end = text.index("  return { nodes, edges }", begin)
    return text[:begin] + f"""  // Synthetic entrances in the same coordinate system as the model.
  const points = {json.dumps(points)}
  for (const [id, [x, z]] of Object.entries(points)) add(id, x, z)
  for (const [a, b] of {json.dumps(roads)}) link(a, b)
  for (const b of buildings) if (!nodes.has(b.id)) throw Error('Missing demo entrance')
""" + text[end:]


def test_schema(root: Path, name: str) -> str:
    """Carry only H2 table and index definitions, never demo events, users or tickets."""
    statements = re.sub(r"(?m)^\s*--[^\n]*", "", read(root, name)).split(";")
    ddl = [sql.strip() for sql in statements if re.match(r"(?i)^\s*CREATE\s+(TABLE|INDEX)\s+", sql)]
    schema = ";\n".join(ddl) + ";\n"
    require(hashlib.sha256(schema.encode()).hexdigest() == DDL_SHA256[name],
            "unreviewed workflow test DDL")
    return schema


def transform(name: str, text: str) -> str:
    text = neutral_metadata(name, text)
    if name == ASSETS + "place-guide.js":
        require(text.startswith("const CampusPlaces="), "unknown place guide")
        venues = json.dumps(display.SYNTHETIC_CONFIG["venues"], ensure_ascii=False)
        text = "const CampusPlaces=" + venues + ";\n" + text.split("\n", 1)[1]
    if name.startswith(("ui/", "android/", "src/test/")):
        text = rename(text)
    if name.startswith(("ui/", "src/", "android/")):
        for old, new in NAMES.items():
            text = text.replace(old, new)
    text = text.replace("lab/study-help.sql", DDL)
    if name.endswith("/AgentWorkflowServiceContractTest.java"):
        for original, destination in WORKFLOW_DDL.items():
            command = f"RUNSCRIPT FROM '{original}'"
            require(text.count(command) == 1, "unknown H2 workflow fixture")
            text = text.replace(command, f"RUNSCRIPT FROM '{destination}'")
    if name == "ui/src/GeoScene.ts":
        selector = "isBlindReview() ? '/assets/campus-world-neutral.glb' : '/assets/campus-world-v3.glb'"
        require(text.count(selector) == 1, "unknown world selection")
        text = text.replace(selector, "'/assets/campus-world-neutral.glb'")
        text = text.replace("import { isBlindReview } from './campusProfile'\n", "")
    if name == "android/build.py":
        text = text.replace("profile=os.environ.get('CAMPUS_PROFILE','standard')", "profile='blind-review'")
        require("profile='blind-review'" in text, "unknown Android profile selection")
    if name == "ui/src/campusProfile.ts":
        # Lock fallback and selection as well as the profile JSON. Search parameters, local storage
        # and a missing config response must not switch the review snapshot into standard mode.
        require(text.count("fallback.standard") == 1 and
                text.count("activeName: CampusProfileName = 'standard'") == 1, "unknown profile defaults")
        text = text.replace("fallback.standard", "fallback['blind-review']")
        text = text.replace("activeName: CampusProfileName = 'standard'", "activeName: CampusProfileName = 'blind-review'")
        text, n = re.subn(r"function explicitName\(\): CampusProfileName \| undefined \{.*?\n\}",
                          "function explicitName(): CampusProfileName | undefined {\n  return 'blind-review'\n}",
                          text, flags=re.S)
        require(n == 1, "unknown web profile selection")
    if name == "ui/twin/panel.js":
        # Remove the external map controls and requests as one unit.
        text = text.replace("Crop of the university illustration", "Synthetic demo layout")
        for start, end, replacement in (
            ("  const bg = button(", "  const expand =", """  modes.append(b3, b2)
  function updatePlan() {
    flat.hidden = mode === '3d'
    zoomBar.hidden = flat.hidden
  }
"""),
            ("  const directions =", "  host.replaceChildren(root)", """  routeInfo.setAttribute('aria-live', 'polite')
  nav.append(summary, form)
  tools.append(field('楼层示意', floor))
  root.append(bar, stage, nav, tools, info, activity)
"""),
            ("    if (next === 'google') {", "    if (next === 'flat')", ""),
        ):
            begin = text.index(start)
            text = text[:begin] + replacement + text[text.index(end, begin):]
        text = text.replace("stage.append(view, flat, google,", "stage.append(view, flat,")
        text = text.replace("updateGoogle()", "updatePlan()")
        text = text.replace("      [bg, mode === 'google'],\n", "")
        text = text.replace("    if (mode === 'google' && embedKey) switchMode('flat')\n", "")
        text = text.replace("        target.add(opt(b.name, b.name))\n", "")
        text = text.replace("外部地图按名称搜索，请核对目的地。", "路线使用示范路网。")
        require("google" not in text.lower() and "/api/maps/" not in text, "external map reference")
    text = re.sub(r"/assets/(?:campus-overview-map|campus-plan-map)\.webp", "/assets/placeholder.svg", text)
    text = re.sub(r"/assets/twin-materials/(?:plaza|athletics)\.webp", "/assets/placeholder.svg", text)
    if PurePosixPath(name).parent == PurePosixPath("ui/src"):
        text = text.replace("url('/assets/placeholder.svg')", "url('./placeholder.svg')")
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
        if name in BINARY_ASSETS:
            continue
        require(not name.lower().endswith((".glb", ".gltf", ".webp", ".jpg", ".jpeg", ".png")),
                "unapproved client asset")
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


def verify_world(data: bytes, geo: dict) -> None:
    """Check the generator's two-chunk, six-root GLB, not arbitrary glTF files."""
    require(len(data) >= 28 and struct.unpack_from("<4sII", data) == (b"glTF", 2, len(data)),
            "invalid neutral GLB header")
    size, kind = struct.unpack_from("<I4s", data, 12)
    offset = 20 + size
    require(kind == b"JSON" and size % 4 == 0 and offset + 8 < len(data), "invalid GLB JSON")
    length, kind = struct.unpack_from("<I4s", data, offset)
    require(kind == b"BIN\0" and length % 4 == 0 and offset + 8 + length == len(data),
            "invalid GLB BIN")
    scene = json.loads(data[20:offset].decode(), object_pairs_hook=display.unique_object)
    # Decode JSON escapes before scanning names, generator metadata and URIs.
    metadata = json.dumps(scene, ensure_ascii=False)
    scan(WORLD, metadata)
    require(isinstance(scene, dict) and scene.get("buffers") == [{"byteLength": length}]
            and '"uri":' not in metadata and "images" not in scene and '"extras":' not in metadata,
            "unexpected external resource or metadata")
    try:
        nodes = scene["nodes"]
        roots = scene["scenes"][scene["scene"]]["nodes"]
        require(len(roots) == len(VENUE_NODES) and len(set(roots)) == len(roots),
                "missing or repeated venue")
        reached = set(roots)
        for index, suffix, poi in zip(roots, VENUE_NODES, geo["pois"]):
            node = nodes[index]
            name = "VenuePick_" + suffix
            require(node["name"] == name and sum(n.get("name") == name for n in nodes) == 1,
                    "missing or repeated venue")
            x, z = poi["pos"]
            require(node["matrix"] == [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x-720, 0, z-780, 1],
                    "model and route layout disagree")
            require(node.get("children"), "empty venue")
            for child in node["children"]:
                require(child not in reached and 0 <= child < len(nodes), "invalid venue child")
                reached.add(child)
                primitives = scene["meshes"][nodes[child]["mesh"]]["primitives"]
                require(primitives and all({"POSITION", "NORMAL", "TEXCOORD_0"} <= p["attributes"].keys()
                                           for p in primitives), "incomplete venue geometry")
        require(reached == set(range(len(nodes))), "unreachable neutral geometry")
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise ValueError("invalid neutral GLB scene") from error


def is_innovation_frame_member(name: str) -> bool:
    return name in FRAME_MEMBERS


def blocked_export_path(name: str) -> bool:
    lowered = PurePosixPath(name.casefold()).parts
    if is_innovation_frame_member(name):
        return False
    return bool(BLOCKED_DIRS.intersection(lowered))


def decode_scanlines(raw: bytes, channels: int) -> bytes:
    """Undo PNG filters on 8-bit samples, before interpreting palette indices."""
    stride = FRAME_WIDTH * channels
    pixels = bytearray()
    above = bytes(stride)
    for start in range(0, len(raw), stride + 1):
        mode = raw[start]
        require(mode <= 4, "invalid PNG row filter")
        row = bytearray(raw[start + 1:start + 1 + stride])
        if mode:
            for i in range(stride):
                a = row[i - channels] if i >= channels else 0
                b = above[i]
                if mode == 1:
                    predictor = a
                elif mode == 2:
                    predictor = b
                elif mode == 3:
                    predictor = (a + b) // 2
                else:
                    c = above[i - channels] if i >= channels else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    predictor = a if pa <= pb and pa <= pc else b if pb <= pc else c
                row[i] = (row[i] + predictor) & 255
        pixels.extend(row)
        above = row
    return bytes(pixels)


def verify_innovation_png(data: bytes) -> str:
    """Return SHA-256 of RGB8 pixels from one bounded, metadata-free static PNG."""
    require(8 < len(data) <= FRAME_LIMIT and data.startswith(b"\x89PNG\r\n\x1a\n"),
            "invalid innovation frame PNG signature or size")
    pos = 8
    idat = bytearray()
    color = None
    palette = b""
    while pos < len(data):
        require(pos + 12 <= len(data), "truncated PNG chunk")
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 12 + length
        require(end <= len(data) and kind in {b"IHDR", b"PLTE", b"IDAT", b"IEND"},
                "unapproved or metadata PNG chunk")
        payload = data[pos + 8:pos + 8 + length]
        crc, = struct.unpack_from(">I", data, pos + 8 + length)
        require((zlib.crc32(kind + payload) & 0xFFFFFFFF) == crc, "corrupt PNG chunk CRC")
        if pos == 8:
            require(kind == b"IHDR" and length == 13, "invalid PNG IHDR")
            width, height, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", payload)
            require((width, height) == (FRAME_WIDTH, FRAME_HEIGHT) and depth == 8
                    and color in (2, 3) and comp == filt == interlace == 0, "unexpected PNG pixel format")
        elif kind == b"PLTE":
            require(color == 3 and not palette and not idat and 3 <= length <= 768 and length % 3 == 0,
                    "invalid PNG PLTE")
            palette = payload
        elif kind == b"IDAT":
            require(length > 0 and (color == 2 or palette), "invalid PNG IDAT or missing palette")
            idat.extend(payload)
        else:
            require(kind == b"IEND" and length == 0 and end == len(data) and idat,
                    "unexpected PNG chunk or trailing data")
            break
        pos = end
    else:
        raise ValueError("incomplete PNG stream")
    channels = 1 if color == 3 else 3
    expected = FRAME_HEIGHT * (1 + FRAME_WIDTH * channels)
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(idat, expected + 1)
    except zlib.error as error:
        raise ValueError("invalid PNG compressed data") from error
    require(len(raw) == expected and stream.eof and not stream.unused_data and not stream.unconsumed_tail,
            "incomplete, oversized or trailing PNG pixel data")
    pixels = decode_scanlines(raw, channels)
    if color == 3:
        colors = {palette[i:i + 3] for i in range(0, len(palette), 3)}
        require(3 * len(colors) == len(palette), "duplicate PNG palette color")
        require(set(pixels) == set(range(len(palette) // 3)), "invalid or unused PNG palette entries")
        rgb = bytearray(len(pixels) * 3)
        for channel in range(3):
            rgb[channel::3] = pixels.translate(palette[channel::3].ljust(256, b"\0"))
    else:
        rgb = pixels
    require(not REVERSE_FORBIDDEN.search(palette) and not REVERSE_FORBIDDEN.search(raw)
            and not REVERSE_FORBIDDEN.search(rgb),
            "forbidden byte sequence in PNG pixel/palette data")
    return hashlib.sha256(rgb).hexdigest()


def binary_asset(root: Path, name: str, geo: dict) -> bytes:
    require(name in BINARY_ASSETS, "unapproved binary path")
    path = source.safe_path(root, name)
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 2_000_000,
            "unapproved binary file")
    data = path.read_bytes()
    if name == WORLD:
        verify_world(data, geo)
    elif name in FRAME_PNGS:
        require(verify_innovation_png(data) == FRAME_RGB_SHA256[PurePosixPath(name).name],
                "unreviewed innovation frame pixels")
    else:
        # One 256px VP8 image only, no EXIF/XMP, animation or trailing data.
        require(len(data) >= 30 and struct.unpack_from("<4sI8sI", data) ==
                (b"RIFF", len(data)-8, b"WEBPVP8 ", len(data)-20)
                and struct.unpack_from("<HH", data, 26) == (256, 256), "invalid WebP tile")
    require(hashlib.sha256(data).hexdigest() == BINARY_ASSETS[name], "unreviewed binary content")
    return data


def verify_innovation_manifest(data: bytes, frames: dict[str, bytes]) -> None:
    """Check the fixed schema against the exact six previously verified PNGs."""
    require(set(frames) == set(FRAME_PNGS) and len(frames) == 6, "incomplete innovation frame set")
    text = data.decode("utf-8")
    scan(FRAME_MANIFEST, text)
    try:
        manifest = json.loads(text, object_pairs_hook=display.unique_object)
    except RecursionError as error:
        raise ValueError("invalid innovation frame manifest") from error
    require(isinstance(manifest, dict) and isinstance(manifest.get("frames"), list)
            and len(manifest["frames"]) == 6, "incomplete innovation frame manifest")
    size = {"width": FRAME_WIDTH, "height": FRAME_HEIGHT}
    expected = {
        "schemaVersion": 1, "profile": "blind-review", "viewport": size,
        "totalFrames": 6, "totalBytes": sum(map(len, frames.values())), "frames": [],
    }
    for row, key in zip(manifest["frames"], FRAME_PNGS, strict=True):
        require(isinstance(row, dict), "invalid innovation frame record")
        caption = row.get("caption")
        require(isinstance(caption, str) and 0 < len(caption) <= 200 and caption == caption.strip()
                and caption.isprintable() and not REVERSE_FORBIDDEN.search(caption.encode()),
                "invalid innovation frame caption")
        scan(FRAME_MANIFEST, caption)  # Decoded text also covers JSON-escaped identifiers.
        name = PurePosixPath(key)
        scene = "planar-accessible-fallback" if name.name == "06-mobile-or-fallback.png" else name.stem[3:]
        blob = frames[key]
        digest = hashlib.sha256(blob).hexdigest()
        require(digest == BINARY_ASSETS.get(key), "unreviewed binary content")
        # IHDR color type is byte 25. The decoder permits PLTE only for indexed pixels.
        chunks = ["IDAT", "IEND", "IHDR"] + (["PLTE"] if blob[25] == 3 else [])
        expected["frames"].append({
            "file": name.name, "sceneId": scene, **size, "bytes": len(blob), "sha256": digest,
            "pngChunks": chunks, "caption": caption,
        })
    # JSON distinguishes 1, true and 1.0, unlike Python dictionary equality.
    try:
        require(json.dumps(manifest, sort_keys=True) == json.dumps(expected, sort_keys=True),
                "innovation frame manifest mismatch")
    except RecursionError as error:
        raise ValueError("invalid innovation frame manifest") from error
    require(hashlib.sha256(data).hexdigest() == blind.FRAME_MANIFEST_SHA256,
            "unreviewed frame manifest")


def collect_innovation_frames(root: Path) -> dict[str, bytes]:
    directory = source.safe_path(root, FRAME_DIR)
    require(directory.is_dir() and FRAME_MEMBERS == blind.FRAME_MEMBERS
            and {FRAME_DIR + "/" + p.name for p in directory.iterdir()} == FRAME_MEMBERS,
            "incomplete or unexpected innovation frame set")
    path = source.safe_path(root, FRAME_MANIFEST)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 16_384,
            "unapproved innovation frame manifest")
    # Keep the exact file bytes, including line endings, for the independent manifest pin.
    data = path.read_bytes()
    frames = {name: binary_asset(root, name, {}) for name in FRAME_PNGS}
    verify_innovation_manifest(data, frames)
    return {**frames, FRAME_MANIFEST: data}


def synthetic_assets(root: Path) -> dict[str, str]:
    profiles = display.collect(root)
    config = display.SYNTHETIC_CONFIG
    geo = json.loads(read(root, NEUTRAL_MAP), object_pairs_hook=display.unique_object)
    # Do not permit copying the standard map under a neutral filename.
    canonical = display.canonical(geo)
    require(hashlib.sha256(canonical).hexdigest() ==
            "91688e18bf236aa9b309fb6b1ddbf70f248aabf16a440c0a8bcfabe12cd3cb5a",
            "unreviewed synthetic map")
    kinds = ("arena", "field", "library", "library", "hall", "hall")
    landmarks = []
    for i, v in enumerate(config["venues"]):
        poi = geo["pois"][i]
        require(v["name"] == poi["name"], "neutral venue order changed")
        x, y = poi["pos"]
        landmarks.append(dict(id=v["id"], name=v["name"], x=(x-720)/20, z=(y-780)/20,
                              w=8, d=6, h=5, kind=kinds[i]))
    return {
        "README.md": README,
        "LICENSE.txt": read(root, "LICENSE"),
        ANDROID_PROFILE: profiles["android/campus-profile.json"].decode(),
        ASSETS + "campus-profile.json": profiles["web/campus-profile.json"].decode(),
        ASSETS + "campus-config.json": profiles["web/campus-config.json"].decode(),
        ASSETS + "campus-geo.json": canonical.decode(),
        NEUTRAL_MAP: canonical.decode(),
        ASSETS + "campus-landmarks.json": display.canonical({"buildings": landmarks}).decode(),
        WEB + "WEB-INF/guides.json": "[]\n",
    }


def collect(root: Path) -> dict[str, bytes]:
    original = source.collect(root)
    inputs = {name: data.decode() for name, data in original.items()
              if name not in {"SHA256.txt", "README.md"} and not name.lower().endswith(".jsp")}
    inputs.update({name: read(root, name) for name in EXTRAS})
    inputs.update(synthetic_assets(root))
    inputs["ui/twin/network.mjs"] = neutral_network(inputs["ui/twin/network.mjs"], json.loads(inputs[NEUTRAL_MAP]))
    inputs[DDL] = inputs.pop("lab/study-help.sql")
    for origin, target in WORKFLOW_DDL.items():
        inputs[target] = test_schema(root, origin)
    parts = {}
    seen = set()
    for path, text in sorted(inputs.items()):
        key = rename(path) if path.startswith(("ui/", "android/", "src/test/")) else path
        require(not BLOCKED_DIRS.intersection(PurePosixPath(key.casefold()).parts),
                "blocked source directory: " + key)
        require(key.casefold() not in seen, "output path collision")
        seen.add(key.casefold())
        require(PurePosixPath(key).parts[0] in {"src", "ui", "ai-service", "android",
                "campus-inference", "local-llm"} or "/" not in key, "unexpected source directory")
        value = transform(path, text)
        scan(key, value)
        parts[key] = value.encode()
    geo = json.loads(parts[NEUTRAL_MAP])
    for name in BINARY_ASSETS:
        if name in FRAME_PNGS:
            continue
        require(name.casefold() not in seen, "binary output path collision")
        parts[name] = binary_asset(root, name, geo)
    parts.update(collect_innovation_frames(root))
    verify_client_routes(parts)
    parts["SHA256.txt"] = "".join(hashlib.sha256(b).hexdigest() + "  " + key + "\n"
                                 for key, b in sorted(parts.items())).encode("ascii")
    return parts


def linked(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def inaccessible(error: OSError) -> None:
    raise error


def reverse_scan(tree: Path) -> str:
    """Search names and raw content, independently of the export manifest."""
    require(tree.is_dir() and not linked(tree), "invalid reverse scan root")

    def entries():
        for current, directories, files in os.walk(tree, followlinks=False, onerror=inaccessible):
            for name in directories + files:
                path = Path(current) / name
                rel = path.relative_to(tree).as_posix()
                require(not linked(path), "reverse blind scan: linked entry")
                if name in directories:
                    yield rel, None
                else:
                    require(path.is_file() and path.stat().st_nlink == 1, "reverse blind scan: irregular file")
                    yield rel, path.read_bytes()

    return scan_entries(entries())


def scan_entries(entries) -> str:
    files_checked = 0
    counts = dict.fromkeys(REVERSE_RULES, 0)
    members = set()
    gallery = False
    for name, data in entries:
        if data is None and name in {"docs", FRAME_DIR}:
            gallery = True
            continue
        require(not blocked_export_path(name) and (data is not None or name not in FRAME_MEMBERS),
                "reverse blind scan: blocked entry")
        for value in (name.encode("utf-8"), data):
            if value is not None:
                for match in REVERSE_FORBIDDEN.finditer(value):
                    counts[match.lastgroup] += 1
        if data is not None:
            require(name not in members, "reverse blind scan: duplicate entry")
            members.add(name)
            files_checked += 1
    require(not blind.check_frame_set(members, required=gallery), "reverse blind scan: incomplete frame set")
    require(files_checked > 0, "empty reverse scan")
    report = f"REVERSE_SCAN_FILES={files_checked} HITS={sum(counts.values())} " + " ".join(
        f"{key}={value}" for key, value in counts.items())
    require(not any(counts.values()), "reverse blind scan failed: " + report)
    return report


def verify(tree: Path, parts: dict[str, bytes]) -> str:
    require(tree.is_dir() and not linked(tree), "missing or linked review tree")
    tree = tree.resolve()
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
    return run_blind_check(tree, len(parts)) + "\n" + reverse_scan(tree)


def output_target(root: Path, out: str, create_parent: bool) -> Path:
    """Only the top-level outputs mount may be a Windows junction."""
    root = root.resolve()
    raw = Path(out)
    require(".." not in raw.parts and raw.name and not raw.name.startswith("."), "unsafe output path")
    if raw.is_absolute():
        require(not raw.is_relative_to(root) and not raw.resolve().is_relative_to(root),
                "absolute paths must be outside the repository")
        target = raw
    else:
        require(PurePosixPath(out).as_posix() == out and out.startswith("outputs/")
                and "\\" not in out and ":" not in out and not any(p.startswith(".") for p in raw.parts),
                "choose outputs/blind-submission or an absolute external directory")
        mount = root / "outputs"
        require(not mount.is_symlink(), "symlink output mount")
        base = mount.resolve()
        require(base == mount or not base.is_relative_to(root), "output mount points into sources")
        target = base.joinpath(*raw.parts[1:])
    require(target.parent.resolve() == target.parent, "linked output parent")
    if os.path.lexists(target):
        require(not linked(target), "refusing a linked output")
    if create_parent:
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(target.parent.is_dir(), "output parent is unavailable")
    return target


def run_blind_check(tree: Path, expected: int) -> str:
    checker = ROOT / "competition/blind-review/check.py"
    result = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(checker), str(tree)],
        cwd=ROOT, text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    output = result.stdout.strip()
    require(result.returncode == 0 and output == f"BLIND_REVIEW_CLEAN={expected}",
            "blind review scan failed or skipped files: " + output)
    return output


def export(root: Path, out: str, parts: dict[str, bytes], verify_only: bool, *, archive: bool = False) -> str:
    target = output_target(root, out, not verify_only)
    bundle = target.with_name(target.name + ".zip")
    if verify_only:
        report = verify(target, parts)
        if archive:
            report += "\n" + check_archive(bundle, parts)
        return report
    require(not os.path.lexists(target) and not (archive and os.path.lexists(bundle)),
            "refusing to replace existing output, use --verify or a new --out")
    # Both gates run on a complete, same-volume staging tree before publication.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="source-review-") as tmp:
        tree = Path(tmp) / "tree"
        tree.mkdir()
        for name, data in parts.items():
            source.member(name)
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        report = verify(tree, parts)
        if archive:
            staged = Path(tmp) / "source.zip"
            staged.write_bytes(source.pack(parts))
            report += "\n" + check_archive(staged, parts)
            # Publish the verified ZIP without overwriting a concurrent output.
            os.link(staged, bundle)
        try:
            tree.rename(target)
        except OSError:
            if archive and staged.samefile(bundle):
                bundle.unlink()
            raise
    return report


def check_archive(bundle: Path, parts: dict[str, bytes]) -> str:
    require(bundle.is_file() and not linked(bundle) and bundle.stat().st_nlink == 1
            and bundle.stat().st_size <= blind.MAX_ARCHIVE_FILE, "missing or invalid archive")
    data = bundle.read_bytes()
    source.verify(data, parts)
    with zipfile.ZipFile(bundle) as checked:
        reverse = scan_entries((item.filename, checked.read(item)) for item in checked.infolist())
    return (f"ZIP_{run_blind_check(bundle, len(parts))} SHA256={hashlib.sha256(data).hexdigest()}"
            f"\nZIP_{reverse}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=OUT, help="new directory under outputs/ or absolute external path")
    parser.add_argument("--verify", action="store_true", help="check the exact source tree before building")
    parser.add_argument("--zip", action="store_true", help="also create or verify a sibling ZIP")
    args = parser.parse_args()
    parts = collect(ROOT)
    print(export(ROOT, args.out, parts, args.verify, archive=args.zip))
    print("VERIFIED" if args.verify else "EXPORTED", len(parts), "files",
          "sha256(manifest)=" + hashlib.sha256(parts["SHA256.txt"]).hexdigest())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, UnicodeError) as error:
        print("Source export blocked:", error, file=sys.stderr)
        raise SystemExit(2)

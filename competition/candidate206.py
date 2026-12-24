"""Create and verify a deterministic, internal source review candidate. No network or publication."""
import argparse
import hashlib
import io
import json
import os
from functools import lru_cache
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile
import zipfile

if __package__:
    from .audit.check import Audit, rules
else:
    from audit.check import Audit, rules

ROOT = Path(__file__).resolve().parents[1]
OUT = "outputs/contest206/internal"
ARCHIVE = "CampusMind-source-review.zip"
STAMP = (2000, 1, 1, 0, 0, 0)
# Frozen file names, never Git history, globbed directories or files inferred from a local build.
INPUTS = """
. build-ui.cjs init.sql package-lock.json package.json pom.xml
android AndroidManifest.xml Ocr200.md ZXing-LICENSE.txt build.py
android/res/drawable campus.xml
android/res/xml network.xml
android/src CampusProfile.java PosterMatch.java ScheduleCheck.java ResumeTasks.java SitePair.java Api.java CameraScan.java ChatTurn.java EdgeRoute.java EntryPass.java GateProtocol.java HelpApi.java HelpCapture.java HelpCrop.java HelpCropCamera.java HelpOcr.java HelpOcrText.java HelpPage.java HomeCard.java ShareDraft.java Library.java LibraryApi.java Main.java PeerApi.java PeerOfferRows.java PeerPage.java PlanApi.java PlanPage.java QrCodec.java RoundApi.java RoundPage.java StudyRoom.java StudyRoomState.java TaskNotice.java TicketAction.java Today.java
android/tests Move260Test.java Resume245Test.java SitePairTest.java HelpApiTest.java Lesson255Test.java Home257Test.java HelpProbe.java PeerOfferProbe.java PeerOfferTest.java StudyRoomProbe.java StudyRoomStateTest.java
android/tools SitePoster.java HelpCropProbe.java Sign.java bootstrap.py
lab study-help.sql
src/main/java/campus/agent AgentActionCards.java JourneyIntent.java ModelService.java MoveAnswer.java PlanAssistant.java StudentChat.java StudentIntent.java VenueAgent.java WorkAssistant.java
src/main/java/campus/config Api.java BuildInfo.java CampusApplication.java CampusPools.java Preparation.java Result.java
src/main/java/campus/controller AiController.java BoardMetrics.java BookingController.java CampusController.java CatalogController.java Demand.java EventController.java EventDocuments.java NoticeDraftController.java OpsController.java PasskeyController.java PeerStudy.java PhaseController.java RoundController.java StudyCards.java StudyHelp.java StudyLab.java
src/main/java/campus/model AssistantAlerts.java AssistantPreference.java AssistantTodo.java CardLesson.java Eligibility.java EventDesk.java EventPreparation.java NoticePlan.java PrepCanvas.java PublicCatalog.java RoundBinding.java RoundCommand.java TicketActions.java
src/main/java/campus/security CampusSecurity.java CampusTokens.java CloudGateway.java FaceDevice.java Identity.java
src/main/java/campus/service Accounts.java AiGateway.java Attendance.java BoardReads.java Buddies.java CampusForum.java CampusRelay.java EventCommands.java EventHelp.java EventQueries.java EventReview.java GuideSearch.java HelpDiagnosis.java HotEvents.java Live.java MixPlanner.java PersonalCard.java PersonalPlan.java PlanReview.java RehearsalSnapshot.java RehearsalSolver.java RoleAgent.java RoomMinutes.java RosterExport.java RoundConfirmation.java RoundService.java SessionRegistry.java SessionRoom.java StaffShift.java StudentBooking.java StudentRecommendations.java StudentResume.java StudyBank.java StudyMatch.java StudyMemory.java StudyPair.java StudyReview.java VenueDirectory.java VenueImpact.java WishBudget.java WishChange.java Wishes.java WishFollow.java WishLinks.java WishMix.java WishPlanning.java WishSplit.java Workflow.java
src/main/resources application.properties log4j2.xml rounds.sql
src/main/webapp alerts.jsp board-metrics.jsp buddies.jsp canvas.jsp classic.html demand.jsp display.html event-desk.jsp event-review.jsp forum.jsp guides.jsp help.jsp peer-study.jsp personal-plan.jsp plan-ai.jsp preference.jsp preparation.jsp release.jsp room-minutes.jsp room-screen.html room.jsp shifts.jsp student-chat.jsp student-intent.jsp student-resume.jsp study-help.jsp study-lab.jsp todo.jsp wish-follow.jsp wish-links.jsp wishes.jsp study-card.jsp work-assistant.jsp
src/main/webapp/WEB-INF buddies.sql canvas.sql forum.sql room.sql study-help.sql wishes.sql
src/main/webapp/assets account.js attendance.js board-metrics.js buddies.js campus-layout.css campus3d.js canvas-desk.js catalog.js editorial.css element-plus-LICENSE.txt entry-redirect.js event-desk.js event-review.js forum-desk.js guides.js help.js model-draft.js personal-plan.js place-guide.js preparation.js public-overview.css public-overview.js session-room.js shifts.js student-agent.js student-chat.css student-chat.js twin.css venues.js wishes.js work-assistant.css work-assistant.js workbench.css workbench.js
src/test/java/campus AgentActionCards319Test.java AgentContract319Test.java AiControllerTest.java BoardReadsTest.java Clarification224Test.java CloudGatewayTest.java Diagnosis297Test.java GatewayPolicyTest.java HelpDiagnosis246Test.java HelpDiagnosis271Test.java HelpDiagnosisTest.java LiveTest.java MixPlannerTest.java ModelServiceTest.java NoticeDraftTest.java PeerTimeTest.java RehearsalSnapshotTest.java RehearsalSolverTest.java Routing283Test.java StudyBankTest.java StudyCards261Test.java StudyContrastTest.java StudyEraseTest.java StudyMatchTest.java StudyMemoryTest.java StudyReviewTest.java StudyWindowTest.java VenueGraphTest.java WishBudgetTest.java WishChangeTest.java WishShort256Test.java WishSplitTest.java
src/test/java/campus/controller CatalogRecoveryTest.java PublicCatalogTest.java
src/test/java/campus/model TicketActionsTest.java
src/test/java/campus/security FaceDeviceTest.java
src/test/java/campus/service PlanReviewTest.java VenueImpactTest.java
ui index.html release.properties tsconfig.json vite.config.ts
ui/src App.vue main.ts
ui/src/assets/styles access.css experience.css services.css shore.css style.css theme.css
ui/src/components ActionCards.vue ArrivalView.vue AssistantAlerts.vue AssistantDock.vue CalendarImport.vue Camera.vue CampusMap.vue Chart.vue ChatMarkdown.vue Collaboration.vue DemandDesk.vue DeviceKey.vue DevicePrivacy.vue Dictation.vue EventCover.vue EventServices.vue FaceLogin.vue Graph.vue HelpDesk.vue HelpReference.vue ImageReader.vue InferenceBadge.vue Itinerary.vue JourneyChoices.vue Learning.vue NoticeDraft.vue PeerDesk.vue PersonalCard.vue PlanCoach.vue PlanPulse.vue Practice.vue Rehearsal.vue Review.vue ReviewActions.vue ReviewTask.vue RoadPlans.vue RoleDesk.vue RoundInvite.vue RoundPanel.vue SeatInvite.vue StudyCard.vue StudyHints.vue StudyLab.vue TodayCopilot.vue TodoPanel.vue TransferReview.vue WorkEvidence.vue WorkQueue.vue
ui/src/components/services AccountDesk.vue BuddyPanel.vue CampusList.vue CampusPlan.vue CanvasDesk.vue EventDeskUI.vue EventReviewPanel.vue ForumDesk.vue GuidePanel.vue HelpDesk.vue ModelDraft.vue PreparationPanel.vue SessionRoomPanel.vue ShiftManager.vue VenueDesk.vue VenueImpact.vue WishBoard.vue WishMix.vue WishPlanner.vue WishTimeCheck.vue WorkbenchDialog.vue
ui/src/services actionCards.ts agentJourney.ts applications.ts arrival.ts artwork.ts assetGate.ts attendance.ts calendarImport.ts calendarMemory.ts campusProfile.ts decision.ts edgeRoute.ts faceDevice.ts geo.ts GeoScene.ts helpHandoff.ts http.ts itinerary.ts journey.ts learning.ts notice.ts noticeLedger.ts noticePlan.ts noticeTime.ts places.ts planCoach.ts planPatch.ts planReview.ts practice.ts preciseIntent.ts preferences.ts profileMemory.ts rounds.ts router.ts speech.ts store.ts ticketView.ts timeWindow.ts today.ts transfers.ts useWebSocket.ts venueStats.ts wishPriority.ts wishTime.ts
ui/src/views Apps.vue Audit.vue Chat.vue Events.vue Home.vue Knowledge.vue Login.vue Map.vue Ops.vue Planning.vue Profile.vue Screen.vue ServicePage.vue
ui/twin engine.js landscape.js models.js network.mjs panel.js
"""
BLOCKERS = ["indirect_identity_and_public_code_linkage", "manual_source_and_metadata_review",
            "third_party_licenses_and_redistribution", "team_consent_and_competition_clearance",
            "runtime_assets_and_real_device_verification"]
GUIDE = """# 内部源码审阅候选

本包未获提交授权。禁止直接提交、上传或当作可部署发行版。

在全新目录使用 JDK 21（目标 Java 17）、Maven 3.9 和 Node.js 24，依次执行以下命令。

    npm ci --ignore-scripts --no-audit --no-fund
    npm run build
    mvn -B package

产物为 target/ROOT.war。首次构建需要相应的依赖仓库或预热缓存。
Android 构建另需 Windows、Python 3、JAVA_HOME 和独立空目录 CAMPUS_ANDROID_TOOLS。
在包根目录执行 python android/tools/bootstrap.py 和 python android/build.py。
若要运行这两步，先核对下载来源、依赖校验值和本机新建演示签名的使用权限。

源码按文件白名单复制并统一换行，校名、校区、地图地址和路径已替换。
不包含账号、真实地图、原始场馆数据、图片、生成 GLB、导览内容、运维配置、签名、构建缓存或安装成品。
地图资源未随包提供时，前端保留程序化建筑回退；运行时资产仍需单独授权和核验。
空账号表、中性资源占位和仅含建表语句的数据库脚本用于源码构建。无生产服务和演示数据。
与原地图绑定的两组测试和依赖外部容器的集成测试不在包内。
第三方包、OCR 模型、Android 工具和依赖许可仍需单独核验。代码风格及公开仓库仍可能关联作者。
SHA256.txt 可用于检查意外损坏，不能证明来源、授权、匿名性或作品原创性。
"""
REPLACEMENTS = {
    "中国石油大学（华东）": "示例校园", "青岛市黄岛区长江西路66号": "示例路一号",
    "唐岛湾": "示例", "tangdao": "example", "upc-geo": "example-geo", "tdw-": "sample-",
    "import.meta.glob<string>('../assets/topics/*.webp',{query:'?url',import:'default',eager:true})":
        "({} as Record<string, string>)",
    "tiles['../assets/topics/'+idx+'.webp']": "tiles[String(idx)]",
    "../assets/images/activities.webp": "../placeholder.svg",
    "../assets/images/scenes.webp": "../placeholder.svg",
    "../assets/images/bay.webp": "../placeholder.svg",
    "../assets/images/guide.webp": "../placeholder.svg",
    "../images/bay.webp": "../placeholder.svg",
    "../images/guide.webp": "../placeholder.svg",
}
PLACEHOLDER = '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="#dce7ef"/></svg>\n'
SYNTHETIC = {
    "README.md": GUIDE, "src/main/resources/demo-accounts.tsv": "# No accounts supplied.\n",
    "ui/src/assets/data/venueExtensions.json": '[{"id":"sample-room","name":"示例教室","seats":10,"kind":"teaching","facilities":"","anchor":1,"ways":[],"note":""}]\n',
    "ui/src/placeholder.svg": PLACEHOLDER,
    "src/main/webapp/assets/placeholder.svg": PLACEHOLDER,
}
MEDIA_SUFFIXES = {".webp", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".glb"}
MEDIA_ROOTS = ("ui/src/assets", "src/main/webapp/assets", "android/res/drawable")
MEDIA_REF = re.compile(
    r"(?P<prefix>(?:/|\.\./|\./)?assets/(?:[A-Za-z0-9_.-]+/)*|\.\./images/)"
    r"[A-Za-z0-9_.$+{}*-]+\.(?:webp|jpe?g|png|gif|bmp|svg|glb)",
    re.IGNORECASE,
)
MEDIA_SUFFIX_REF = re.compile(r"\.(?:webp|jpe?g|gif|bmp|svg|glb)\b", re.IGNORECASE)
FORBID = re.compile(r"(?i)(?:https?://[^/\s]+:[^/\s]+@|(?:ghp_|github_pat_|xox[baprs]-)[a-z0-9_-]{12,}|"
                    r"(?:^|[\s'\"=])(?:[a-z]:[\\/]+users[\\/]|/(?:home|users)/)[a-z0-9_.-]+[\\/]|"
                    r"(?:\b[A-Z0-9._%+-]+@[\w.-]+\.(?:com|org|cn|edu|net)\b)|"
                    r"(?<!\d)1[3-9]\d{9}(?!\d)|石油大学|唐岛湾|黄岛区|青岛市|upc\.edu|tangdao)")
HARD = {"school", "campus", "key_material", "coordinates", "metadata", "office_author"}


def require(ok):
    if not ok:
        raise ValueError("review check failed")


def allowed():
    paths = []
    for line in INPUTS.strip().splitlines():
        parent, *names = line.split()
        paths.extend((PurePosixPath(parent) / n).as_posix() for n in names)
    require(len(paths) == len(set(p.casefold() for p in paths)) and not (set(paths) & SYNTHETIC.keys()))
    return sorted(paths)


def member(path):
    require(bool(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]*", path)))
    require(all(s and not s.startswith(".") and not s.endswith(".") for s in path.split("/")))


def safe_path(root, relative, create=False):
    member(relative)
    p = root
    for part in relative.split("/"):
        p = p / part
        if create and not p.exists():
            p.mkdir()
        st = p.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & 1024))
        if create:
            require(stat.S_ISDIR(st.st_mode))
    require(p.resolve().is_relative_to(root))
    return p


def redact(path, text):
    if path == "init.sql":
        # No database selection, seed users, tickets, venue anchors or data mutations.
        text = "\n".join(stmt.strip()+";" for stmt in text.split(";")
                         if re.match(r"(?is)^\s*CREATE\s+TABLE\s+", stmt)) + "\n"
        require("CREATE TABLE" in text and "study_probe" in text)
    if path == "ui/vite.config.ts":
        # Concrete media paths are already rewritten. The responsive artwork
        # transform only renamed two original image families and has no role
        # in the image-free candidate.
        text = re.sub(
            r"\n    \{\n      name: 'responsive-artwork',.*?\n    \},\n(?=    vue\()",
            "\n",
            text,
            flags=re.DOTALL,
        )
        require("responsive-artwork" not in text and "guide|bay" not in text)
    for old, replacement in REPLACEMENTS.items():
        text = text.replace(old, replacement)
    text = re.sub(r"https?://[\w.-]*upc\.edu\.cn/[^'\"<> \t\r\n]+", "https://example.invalid/", text)
    text = re.sub(
        r"`[^`\r\n]*?\.glb`",
        "`/assets/placeholder.svg`",
        text,
        flags=re.IGNORECASE,
    )
    if path == "ui/twin/engine.js":
        # The source candidate ships no models, so its URL allowlist must not
        # retain the original generated-model suffix.
        text = text.replace(".glb", ".dat")
    media_names = sorted(
        {path.name for path in original_media(ROOT)}, key=lambda value: (-len(value), value)
    )
    if media_names:
        text = re.sub(
            r"(?<![A-Za-z0-9_.-])(?:" + "|".join(map(re.escape, media_names)) + r")(?![A-Za-z0-9_.-])",
            "placeholder.svg",
            text,
            flags=re.IGNORECASE,
        )

    def media(match):
        prefix = match.group("prefix")
        return ("../" if prefix.startswith("../") else "/assets/") + "placeholder.svg"
    return MEDIA_REF.sub(media, text)


@lru_cache(maxsize=4)
def original_media(root):
    """Return repository media that must never be copied into the review candidate."""
    found = []
    for relative in MEDIA_ROOTS:
        base = safe_path(root, relative)
        for directory, dirs, names in os.walk(base, followlinks=False):
            parent = Path(directory)
            for name in dirs:
                safe_path(root, (parent / name).relative_to(root).as_posix())
            for name in names:
                path = parent / name
                if path.suffix.lower() in MEDIA_SUFFIXES:
                    safe_path(root, path.relative_to(root).as_posix())
                    found.append(path)
    return sorted(found)


def require_media_isolated(parts, root):
    """Reject original media bytes, names and live asset paths in the source candidate."""
    media = original_media(root)
    original_hashes = {hashlib.sha256(path.read_bytes()).hexdigest() for path in media}
    # Purely numeric stems are too ambiguous for a substring scan; their full paths
    # are still rejected below, and redaction explicitly removes the topic glob.
    names = {
        path.name.casefold() for path in media if not path.stem.isdigit()
    }
    allowed = {"ui/src/placeholder.svg", "src/main/webapp/assets/placeholder.svg"}
    require(not {key for key in parts if Path(key).suffix.lower() in MEDIA_SUFFIXES} - allowed)
    require(not ({hashlib.sha256(data).hexdigest() for data in parts.values()} & original_hashes))
    for key, data in parts.items():
        text = data.decode("utf-8").casefold()
        require(not any(name in text for name in names))
        require(not any(path.relative_to(root).as_posix().casefold() in text for path in media))
        original = data.decode("utf-8")
        for match in MEDIA_SUFFIX_REF.finditer(original):
            require(
                original[max(0, match.start() - 11) : match.end()].casefold()
                == "placeholder.svg"
            )


def inspect(path, text):
    member(path)
    require("\x00" not in text and "\ufffd" not in text)
    # Two reviewed syntactic false positives, a Vue event binding and an internal object-store prefix.
    scan = text
    if path == "ui/src/views/Login.vue":
        scan = scan.replace("@password=\"switchTo('login')\"", "")
    if path == "src/main/java/campus/controller/AiController.java":
        scan = scan.replace('"/users/"+segment(u.uid())', "")
    if path == "src/main/java/campus/service/AiGateway.java":
        scan = scan.replace('return "/users/"+segment(u.uid());', "")
    flags = rules(scan, ())
    require(not flags.intersection(HARD | {"profile_path", "credential_assignment", "contact"}))
    require(not FORBID.search(scan))


def collect(root):
    parts = {}
    keys = allowed()
    # A new production source requires an explicit review. Never silently add or omit it.
    for folder in ("src/main/java", "ui/src", "ui/twin", "android/src", "android/res"):
        for directory, dirs, names in os.walk(safe_path(root, folder), followlinks=False):
            parent = Path(directory).relative_to(root)
            for name in dirs:
                safe_path(root, (parent / name).as_posix())
            for name in names:
                if Path(name).suffix.lower() in {".java", ".ts", ".vue", ".js", ".mjs", ".css", ".xml"}:
                    require((parent / name).as_posix() in keys)
    for key in keys:
        p = safe_path(root, key)
        info = p.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 4_000_000)
        text = redact(key, p.read_text("utf-8-sig"))
        inspect(key, text)
        parts[key] = text.encode("utf8")
    for key, value in SYNTHETIC.items():
        inspect(key, value)
        parts[key] = value.encode("utf8")
    require_media_isolated(parts, root)
    parts["SHA256.txt"] = "".join(hashlib.sha256(data).hexdigest()+"  "+key+"\n"
                                  for key, data in sorted(parts.items())).encode("ascii")
    return parts


def pack(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(parts.items()):
            member(name)
            info = zipfile.ZipInfo(name, STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(info, data, zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def verify(blob, parts):
    # Compare canonical bytes before opening the archive. No unknown paths or unbounded expansion.
    require(blob == pack(parts))
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(not z.comment and z.namelist() == sorted(parts) and z.testzip() is None)
        for item in z.infolist():
            require(item.date_time == STAMP and not item.extra and not item.comment)
            require(z.read(item) == parts[item.filename])


def report(blob, parts, audit):
    build = parts["ui/release.properties"].decode("ascii").strip()
    require(re.fullmatch(r"build=[a-zA-Z0-9_.-]+", build))
    return {"status": "BLOCKED", "publishable": False, "blockers": BLOCKERS,
            "source_build": build.split("=", 1)[1],
            "sha256": hashlib.sha256(blob).hexdigest(), "entries": len(parts),
            "bytes": len(blob), "audit": audit, "scope": "build-only source candidate",
            "media_policy": {
                "original_raster_or_svg_files_copied": 0,
                "placeholder_svg_entries": 2,
                "asset_references": "rewritten to neutral placeholders",
            }}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare existing candidate with current allowed sources")
    args = parser.parse_args()
    parts = collect(ROOT)
    out = safe_path(ROOT, OUT, not args.verify)
    target = out / ARCHIVE
    receipt = out / "candidate206.json"
    for p in (target, receipt):
        require(not p.is_symlink() and (not p.exists() or (p.is_file() and p.stat().st_nlink == 1 and p.stat().st_size < 32_000_000)))
    payload = target.read_bytes() if args.verify else pack(parts)
    verify(payload, parts)
    with tempfile.TemporaryDirectory(prefix="review206-", dir=out) as tmp:
        copy = Path(tmp) / ARCHIVE
        copy.write_bytes(payload)
        audit = Audit()
        audit.scan(copy, "0/"+ARCHIVE)
        data = report(payload, parts, audit.report())
        expected_media_signals = sum(k.endswith(".svg") for k in SYNTHETIC)
        require(data["audit"]["hits"].get("review.media") == expected_media_signals)
        require(not any((key.startswith("review.") and key != "review.media") or key in {"private_artifact", "unsafe_entry"}
                        for key in data["audit"]["hits"]))
        encoded = (json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True)+"\n").encode("ascii")
        if args.verify:
            require(receipt.read_bytes() == encoded)
        else:
            result = Path(tmp)/receipt.name
            result.write_bytes(encoded)
            os.replace(copy, target)
            os.replace(result, receipt)
    print(json.dumps({k:v for k,v in data.items() if k!="audit"}))
    print("Audit signals for manual review:", json.dumps(data["audit"]["hits"], sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("BLOCKED: candidate not verified. Do not use any previous archive.", file=sys.stderr)
        sys.exit(2)

"""Create and verify a deterministic, internal source review candidate. No network or publication."""
import argparse
import base64
import hashlib
import io
import json
import os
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
android/src CampusProfile.java ReviewLogin.java PosterMatch.java ScheduleCheck.java ResumeTasks.java SitePair.java Api.java CameraScan.java ChatTurn.java EdgeRoute.java EntryPass.java GateProtocol.java HelpApi.java HelpCapture.java HelpCrop.java HelpCropCamera.java HelpOcr.java HelpOcrText.java HelpPage.java HomeCard.java ShareDraft.java Library.java LibraryApi.java Main.java MainChatUi.java MainLoginUi.java MainShareUi.java MainTicketUi.java MainTodayUi.java PeerApi.java PeerOfferRows.java PeerPage.java PlanApi.java PlanPage.java QrCodec.java RoundApi.java RoundPage.java StudyRoom.java StudyRoomState.java TaskNotice.java TicketAction.java Today.java
android/tests Move260Test.java PortableOriginTest.java Resume245Test.java SitePairTest.java HelpApiTest.java Lesson255Test.java Home257Test.java HelpProbe.java PeerOfferProbe.java PeerOfferTest.java StudyRoomProbe.java StudyRoomStateTest.java
android/tools Probe.java SitePoster.java HelpCropProbe.java Sign.java bootstrap.py
lab study-help.sql
src/main/java/campus AccountActions.java AgentActionCards.java AiController.java Api.java AssistantAlerts.java AssistantPreference.java AssistantTodo.java BoardMetrics.java BookingController.java BuildInfo.java CampusApplication.java CampusJobs.java CampusSecurity.java CatalogController.java CloudGateway.java EventQueries.java FaceDevice.java HelpDiagnosis.java JourneyIntent.java MixPlanner.java NoticeDraftController.java Preparation.java Result.java RoleAgent.java StudentChat.java StudentChatPlanner.java StudentChatQueries.java StudentIntent.java StudyHelp.java StudyLab.java WishBudget.java WishChange.java WishMix.java WishPlanning.java WishSplit.java Wishes.java WorkAssistant.java
src/main/java/campus/access Accounts.java Identity.java RequestAudit.java
src/main/java/campus/agent AgentWorkflowAiClient.java AgentWorkflowDailyBriefing.java AgentWorkflowGuardClient.java AgentWorkflowLlmParser.java AgentWorkflowPolicy.java AgentWorkflowPreparation.java AgentWorkflowReadModel.java AgentWorkflowService.java AgentWorkflowUtteranceParser.java AgentWorkflowSlotParser.java WorkflowIntentParser.java WorkflowModelSlots.java WorkflowSafety.java WorkflowTimeResolver.java
src/main/java/campus/booking Attendance.java TicketActions.java Workflow.java
src/main/java/campus/catalog PublicCatalog.java
src/main/java/campus/community Buddies.java CampusForum.java Demand.java MoveAnswer.java NoticePlan.java PersonalCard.java PersonalPlan.java PlanAssistant.java PlanReview.java StudentResume.java WishFollow.java WishLinks.java
src/main/java/campus/event BoardReads.java EventCommands.java EventDesk.java EventDocuments.java EventHelp.java EventPreparation.java EventReview.java HotEvents.java RosterExport.java StudentBooking.java StudentRecommendations.java
src/main/java/campus/infra CampusPools.java CampusRelay.java CampusTokens.java Eligibility.java EnrollmentCheck.java EventCache.java HttpSupport.java Jdbc.java Live.java ModelService.java RelayTasks.java RequestMetrics.java RuntimeSettings.java SessionRegistry.java Values.java
src/main/java/campus/schedule AgentProactiveRiskRadar.java VenueCapacity.java
src/main/java/campus/study CardLesson.java PeerStudy.java StudyBank.java StudyCards.java StudyInput.java StudyMatch.java StudyMemory.java StudyPair.java StudyReview.java
src/main/java/campus/venue GuideSearch.java PrepCanvas.java RehearsalSnapshot.java RehearsalSolver.java RoomMinutes.java RoundBinding.java RoundConfirmation.java RoundController.java RoundService.java SessionRoom.java StaffShift.java VenueAgent.java VenueDirectory.java VenueImpact.java
src/main/java/campus/web AgentWorkflowController.java CampusController.java EventController.java OpsController.java PasskeyController.java PhaseController.java
src/main/resources application.properties log4j2.xml rounds.sql
src/main/webapp classic.html display.html room-screen.html
src/main/webapp/WEB-INF buddies.sql canvas.sql forum.sql room.sql study-help.sql wishes.sql
src/main/webapp/assets account.js attendance.js board-metrics.js buddies.js campus-layout.css campus3d.js canvas-desk.js catalog.js editorial.css element-plus-LICENSE.txt entry-redirect.js event-desk.js event-review.js forum-desk.js guides.js help.js model-draft.js personal-plan.js place-guide.js preparation.js public-overview.css public-overview.js session-room.js shifts.js student-agent.js student-chat.css student-chat.js twin.css venues.js wishes.js work-assistant.css work-assistant.js workbench.css workbench.js
src/test/java/campus BoardReadsTest.java StudyCards261Test.java FaceDeviceTest.java GatewayPolicyTest.java HelpDiagnosisTest.java LiveTest.java MixPlannerTest.java NoticeDraftTest.java PeerTimeTest.java PublicCatalogTest.java RehearsalSnapshotTest.java RehearsalSolverTest.java StudyBankTest.java StudyContrastTest.java StudyEraseTest.java StudyMatchTest.java StudyReviewTest.java StudyWindowTest.java TicketActionsTest.java VenueGraphTest.java WishBudgetTest.java WishChangeTest.java WishShort256Test.java WishSplitTest.java
ui index.html release.properties tsconfig.json vite.config.ts
ui/src ActionCards.vue AgentTrustTimeline.vue AgentWorkflowDraftView.vue AgentWorkflowPanel.vue ChatQuickCaptureBar.vue actionCards.ts agentWorkflowPanel.css agentWorkflowRouting.ts agentWorkflowTypes.ts trustAuditExport.ts campusProfile.ts TodayCopilot.vue InferenceBadge.vue edgeRoute.ts PlanCoach.vue planCoach.ts PracticeView.vue StudyCard.vue practice.ts ArrivalView.vue decision.ts DevicePrivacyView.vue ReviewView.vue arrival.ts noticeTime.ts profileMemory.ts helpHandoff.ts ticketView.ts App.vue Apps.vue AssistantAlerts.vue AssistantDock.vue Audit.vue CalendarImport.vue Camera.vue CampusMap.vue Chart.vue Chat.vue ChatDailyBriefing.vue ChatItineraryPanel.vue ChatRescuePanel.vue ChatMarkdown.vue ChatTurnList.vue Collaboration.vue DemandDesk.vue DeviceKey.vue Dictation.vue EventCover.vue EventDetailDrawer.vue EventServices.vue Events.vue FaceLogin.vue GeoScene.ts Graph.vue HelpDesk.vue HelpReference.vue Home.vue ImageReader.vue Itinerary.vue JourneyChoices.vue Knowledge.vue KnowledgeDialogs.vue LearningView.vue Login.vue Map.vue NoticeDraft.vue Ops.vue PeerDesk.vue PersonalCard.vue PlanPulse.vue Planning.vue Profile.vue Rehearsal.vue ReviewActions.vue ReviewTask.vue RoadPlans.vue RoleDesk.vue RoundInvite.vue RoundPanel.vue Screen.vue SeatInvite.vue ServicePage.vue StudyHints.vue StudyLab.vue TodoPanel.vue TransferReview.vue WorkEvidence.vue WorkQueue.vue agentJourney.ts applications.ts artwork.ts attendance.ts calendarImport.ts calendarMemory.ts chat.css chatHelpers.ts events.css eventsHelpers.ts experience.css faceDevice.ts geo.ts geoSceneHud.ts geoSceneLandscape.ts geoScenePrimitives.ts geoSceneRoute.ts geoSceneTypes.ts http.ts itinerary.ts journey.ts knowledge.css knowledgeHelpers.ts learning.ts main.ts notice.ts noticeLedger.ts noticePlan.ts places.ts planPatch.ts planReview.ts preciseIntent.ts preferences.ts rounds.ts router.ts access.css theme.css services.css shore.css speech.ts store.ts style.css featurePanels.css responsive.css timeWindow.ts today.ts transfers.ts useChatArchive.ts useChatComposer.ts useChatItinerary.ts useChatPreferences.ts useChatRescue.ts useChatSession.ts useChatWorkflow.ts useEventCatalog.ts useWebSocket.ts venueStats.ts
ui/src/services wishPriority.ts AccountDesk.vue BuddyPanel.vue CampusList.vue CampusPlan.vue CanvasDesk.vue EventDeskUI.vue EventReviewPanel.vue ForumDesk.vue GuidePanel.vue HelpDesk.vue ModelDraft.vue PreparationPanel.vue SessionRoomPanel.vue ShiftManager.vue VenueDesk.vue VenueImpact.vue WishBoard.vue WishMix.vue WishPlanner.vue WishTimeCheck.vue WorkbenchDialog.vue wishTime.ts
ui/twin engine.js landscape.js models.js network.mjs panel.js
src/test/java/campus CatalogRecoveryTest.java
src/test/java/campus CampusSecurityChainTest.java CampusSecurityEdgeTest.java BookingFixture.java BookingAttendanceTest.java BookingAccountActionsTest.java BookingEventJourneyTest.java EventJourneyDocumentsTest.java
src/test/java/campus/community CommunityFixture.java CommunityJourneyTest.java PeerStudyJourneyTest.java StudentPrivacyTest.java StudyAssessmentTest.java
src/test/java/campus/web WebSession.java WebDatabase.java CampusControllerTest.java EventControllerTest.java PhaseControllerTest.java
src/test/java/campus/agent AgentWorkflowAiClientParseTest.java AgentWorkflowAiClientTest.java AgentWorkflowControllerParseTest.java AgentWorkflowModelFirstTest.java AgentWorkflowPolicyTest.java AgentWorkflowServiceContractTest.java
src/test/java/campus/schedule AgentProactiveRiskRadarTest.java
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
def _d(s): return base64.b64decode(s).decode("utf-8")
REPLACEMENTS = {
    _d("5Lit5Zu955+z5rK55aSn5a2m77yI5Y2O5Lic77yJ"): "示例校园", _d("6Z2S5bKb5biC6buE5bKb5Yy66ZW/5rGf6KW/6LevNjblj7c="): "示例路一号",
    _d("5ZSQ5bKb5rm+"): "示例", _d("dGFuZ2Rhbw=="): "example", _d("dXBjLWdlbw=="): "example-geo", "tdw-": "sample-",
    "./activities.webp": "./placeholder.svg", "./scenes.webp": "./placeholder.svg",
    "./bay.webp": "./placeholder.svg", "./campus-cover.webp": "./placeholder.svg",
    "./guide.webp": "./placeholder.svg",
}
PLACEHOLDER = '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="#dce7ef"/></svg>\n'
SYNTHETIC = {
    "README.md": GUIDE, "src/main/resources/demo-accounts.tsv": "# No accounts supplied.\n",
    "ui/src/venueExtensions.json": '[{"id":"sample-room","name":"示例教室","seats":10,"kind":"teaching","facilities":"","anchor":1,"ways":[],"note":""}]\n',
    "ui/src/placeholder.svg": PLACEHOLDER,
    "src/main/webapp/assets/shore-mark.svg": PLACEHOLDER,
    "src/main/webapp/assets/placeholder.svg": PLACEHOLDER,
}
FORBID = re.compile(r"(?i)(?:https?://[^/\s]+:[^/\s]+@|(?:ghp_|github_pat_|xox[baprs]-)[a-z0-9_-]{12,}|"
                    r"(?:^|[\s'\"=])(?:[a-z]:[\\/]+users[\\/]|/(?:home|users)/)[a-z0-9_.-]+[\\/]|"
                    r"(?:\b[A-Z0-9._%+-]+@[\w.-]+\.(?:com|org|cn|edu|net)\b)|"
                    r"(?<!\d)1[3-9]\d{9}(?!\d)|" + _d("55+z5rK55aSn5a2mfOWUkOWym+a5vnzpu4TlspvljLp86Z2S5bKb5biCfHVwY1wuZWR1fHRhbmdkYW8=") + ")")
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
        # A standalone comment before a CREATE belongs to the same semicolon-delimited block.
        text = re.sub(r"(?m)^[ \t]*--[ \t]+[^\r\n]*", "", text)
        text = "\n".join(stmt.strip()+";" for stmt in text.split(";")
                         if re.match(r"(?is)^\s*CREATE\s+TABLE\s+", stmt)) + "\n"
        require("CREATE TABLE" in text and "study_probe" in text)
    for old, replacement in REPLACEMENTS.items():
        text = text.replace(old, replacement)
    text = re.sub(_d("aHR0cHM/Oi8vW1x3Li1dKnVwY1wuZWR1XC5jbi9bXidcIjw+IFx0XHJcbl0r"), "https://example.invalid/", text)
    return re.sub(r"/assets/(?:example-\w+|campus-panorama|library-east|library-main|camera|wetland|sky)\.(?:jpg|webp)",
                  "/assets/placeholder.svg", text)


def inspect(path, text):
    member(path)
    require("\x00" not in text and "\ufffd" not in text)
    # Two reviewed syntactic false positives, a Vue event binding and an internal object-store prefix.
    scan = text
    if path == "ui/src/Login.vue":
        scan = scan.replace("@password=\"switchTo('login')\"", "")
    if path == "src/main/java/campus/AiController.java":
        scan = scan.replace('"/users/"+segment(u.uid())', "")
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
            "bytes": len(blob), "audit": audit, "scope": "build-only source candidate"}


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
        require(data["audit"]["hits"].get("review.media") == sum(k.endswith(".svg") for k in SYNTHETIC))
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

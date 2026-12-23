"""Keep production sources inside the responsibility-based Java and UI modules."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "src/main/java/campus"
UI = ROOT / "ui/src"

java_packages = {"controller", "service", "agent", "security", "config", "model"}
assert not list(JAVA.glob("*.java")), "production Java files leaked into campus root"
assert {p.name for p in JAVA.iterdir() if p.is_dir()} == java_packages

application = (JAVA / "config/CampusApplication.java").read_text("utf-8")
assert '@SpringBootApplication(scanBasePackages = "campus")' in application, (
    "the moved application entry point must retain component scanning across every campus package"
)
assert '@MapperScan(basePackages = "campus", annotationClass = Mapper.class)' in application, (
    "MyBatis mapper discovery must not fall back to the moved application's config package"
)

# JSPs are compiled by the servlet container rather than Maven's Java compiler.
# Resolve every fully qualified campus class they call back to its moved source.
jsp_class = re.compile(r"\bcampus(?:\.[a-z][\w$]*)*\.[A-Z][\w$]*")
for jsp in (ROOT / "src/main/webapp").glob("*.jsp"):
    for reference in jsp_class.findall(jsp.read_text("utf-8")):
        source = ROOT / "src/main/java" / Path(*reference.split(".")).with_suffix(".java")
        assert source.is_file(), f"{jsp.name} calls moved or missing class {reference}"

runtime_launchers = (ROOT / "compose.yaml", ROOT / "local_run.py")
for launcher in runtime_launchers:
    source = launcher.read_text("utf-8")
    assert "campus.model.Eligibility" in source, (
        f"{launcher.name} must launch the relocated eligibility RMI service"
    )
    assert "campus.Eligibility" not in source and "campus.security.Eligibility" not in source

java_counts = {}
for source in JAVA.rglob("*.java"):
    relative = source.relative_to(JAVA)
    assert len(relative.parts) == 2 and relative.parts[0] in java_packages
    package = f"package campus.{relative.parts[0]};"
    assert package in source.read_text("utf-8"), source
    java_counts[relative.parts[0]] = java_counts.get(relative.parts[0], 0) + 1
assert set(java_counts) == java_packages
assert sum(java_counts.values()) >= 96

assert {p.name for p in UI.iterdir() if p.is_file()} == {"App.vue", "main.ts"}
ui_layers = {"components", "views", "services", "assets"}
assert {p.name for p in UI.iterdir() if p.is_dir()} == ui_layers

for source in (UI / "services").rglob("*"):
    if source.is_file():
        assert source.suffix == ".ts", source
for layer in ("components", "views"):
    for source in (UI / layer).rglob("*"):
        if source.is_file():
            assert source.suffix == ".vue", source
for source in (UI / "assets").rglob("*"):
    if source.is_file():
        assert source.suffix in {".css", ".webp", ".json"}, source

# Iteration numbers belonged to batch history. Assets may retain responsive width suffixes.
numbered = re.compile(r"\d{3}")
for source in (UI / "components").rglob("*"):
    if source.is_file():
        assert not numbered.search(source.stem), source
for source in (UI / "views").rglob("*"):
    if source.is_file():
        assert not numbered.search(source.stem), source
for source in (UI / "services").rglob("*.ts"):
    assert not numbered.search(source.stem), source

assert (UI / "components/ArrivalView.vue").is_file()
assert (UI / "components/StudyCard.vue").is_file()
assert (UI / "services/router.ts").is_file()
assert (UI / "assets/styles/shore.css").is_file()

print(
    "PASS Java and UI responsibility layout:",
    ", ".join(f"{name}={java_counts[name]}" for name in sorted(java_counts)),
)

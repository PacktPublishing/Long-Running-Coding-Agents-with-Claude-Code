"""Regressions for source-bound listings after the pagination model split."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]

# These checks bind the printed book listings to the source files. They need the
# book manuscript and sync script, which are not part of this code repository.
pytestmark = pytest.mark.skipif(
    not ((ROOT / "manuscript").is_dir() and (ROOT / "scripts/sync_handbook_listings.py").is_file()),
    reason="manuscript and scripts are not in this repository",
)
SOURCES = (
    "companion/src/patchpilot/contract.py",
    "companion/fixtures/pagination/offset_baseline.py",
    "companion/fixtures/pagination/models.py",
    "companion/fixtures/pagination/pagination.py",
    "companion/fixtures/pagination/tenant_offset_baseline.py",
    "companion/src/patchpilot/handbook_junit.py",
    "companion/src/patchpilot/memory.py",
)


@pytest.mark.parametrize("optimized", [False, True])
def test_split_model_listing_and_drift_detection(tmp_path, optimized):
    paths = [ROOT / "scripts/sync_handbook_listings.py"]
    paths.extend(ROOT / source for source in SOURCES)
    for chapter in (1, 3, 4):
        paths.extend((ROOT / "manuscript").glob(f"chapter-{chapter:02}-*.md"))
    for source in paths:
        target = tmp_path / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    (tmp_path / "reviews/reader-polish").mkdir(parents=True)
    command = [sys.executable, *(["-O"] if optimized else []),
               str(tmp_path / "scripts/sync_handbook_listings.py")]

    def run(*args):
        return subprocess.run(command + list(args), capture_output=True, text=True)

    original_chapters = {p: p.read_text() for p in (tmp_path / "manuscript").glob("*.md")}
    generated = run()
    assert generated.returncode == 0, generated.stderr
    assert {p: p.read_text() for p in original_chapters} == original_chapters
    checked = run("--check")
    assert checked.returncode == 0, checked.stderr
    ledger = json.loads((tmp_path / "reviews/reader-polish/listing-source-ledger.json").read_text())
    assert {row["source"] for row in ledger} == set(SOURCES)
    chapter = next((tmp_path / "manuscript").glob("chapter-01-*.md")).read_text()
    assert "fixtures/pagination/models.py" in chapter
    assert "from .models import AuditEvent" in chapter
    assert "from collections.abc import Sequence" in chapter
    for source, marker in ((SOURCES[2], "@dataclass"), (SOURCES[3], "def list_events(")):
        content = (tmp_path / source).read_text()
        assert content[content.index(marker):].rstrip() in chapter

    # Both independently bound files must invalidate a previously generated listing.
    for source in (SOURCES[2], SOURCES[3]):
        path = tmp_path / source
        original = path.read_text()
        path.write_text(original.replace("event_id", "changed_event_id"))
        stale = run("--check")
        assert stale.returncode != 0
        assert "stale or absent listing" in stale.stderr
        path.write_text(original)
    assert run("--check").returncode == 0

    ledger_path = tmp_path / "reviews/reader-polish/listing-source-ledger.json"
    ledger_path.write_text("[]\n")
    stale_ledger = run("--check")
    assert stale_ledger.returncode != 0
    assert "listing source ledger is stale" in stale_ledger.stderr

    assert run().returncode == 0
    chapter_path = next((tmp_path / "manuscript").glob("chapter-01-*.md"))
    original = chapter_path.read_text()
    for marker in ("<!-- listing:pagination:begin -->", "<!-- listing:pagination:end -->"):
        chapter_path.write_text(original.replace(marker, ""))
        malformed = run("--check")
        assert malformed.returncode != 0
        assert "marker pair" in malformed.stderr
        assert run().returncode != 0
        chapter_path.write_text(original)

    # A manually corrupted listing must fail, then repair without changing prose.
    chapter_path.write_text(original.replace("class AuditEvent:", "class WrongEvent:"))
    assert run("--check").returncode != 0
    assert run().returncode == 0
    assert chapter_path.read_text() == original

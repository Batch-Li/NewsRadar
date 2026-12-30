"""Offline release workflow checks. All external commands terminate in a fixture."""

from datetime import date
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest

from scripts import release


HEAD = "c" * 40
BASE = "5" * 40
REPO = "example/newsradar"
TAG = "v1.2.3"
PRIMARY = Path("README.md")
TRANSLATION = Path("docs/i18n/README.fr.md")
LOG = Path("CHANGELOG.md")


class LocalWorkflow:
    """Supply GitHub and git responses, recording proposed writes for assertions."""

    def __init__(self):
        self.history = "feat(ui): topic selector\0fix: date sorting\0docs: notes"
        self.tagged = True
        self.issue = "38"
        self.pulls = []
        self.remote = {}
        self.commands = []

    def matching(self, *prefix):
        return [(args, opts) for args, opts in self.commands if args[:len(prefix)] == prefix]

    def output(self, *args):
        self.commands.append((args, {}))
        if args[:3] == ("git", "tag", "--merged"):
            return TAG if self.tagged else ""
        if args[:2] == ("git", "log"):
            return self.history
        if args[:2] == ("git", "rev-parse"):
            return HEAD if args[2] == "HEAD" else BASE
        if args[:2] == ("uv", "version"):
            return {"minor": "1.3.0", "patch": "1.2.4"}[args[args.index("--bump") + 1]]
        if args[:2] == ("gh", "api"):
            if any("/issues" in part for part in args):
                return self.issue
            return json.dumps(self.pulls)
        if args[:3] == ("gh", "release", "view"):
            return json.dumps(self.remote)
        if args[:3] == ("gh", "pr", "list"):
            return "[]"
        return ""

    def execute(self, cmd, **options):
        self.commands.append((tuple(cmd), options))
        if cmd[:2] == ["uv", "version"]:
            # Simulate uv synchronizing both package versions inside the temporary project.
            for file in [Path("pyproject.toml"), Path("uv.lock")]:
                file.write_text(file.read_text().replace("1.2.3", cmd[-1]))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GITHUB_SHA", HEAD)
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "event.json"))
    workflow = LocalWorkflow()
    monkeypatch.setattr(release, "output", workflow.output)
    monkeypatch.setattr(subprocess, "run", workflow.execute)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: pytest.fail("unexpected process"))
    Path("pyproject.toml").write_text('[project]\nname = "newsradar"\nversion = "1.2.3"\n')
    Path("uv.lock").write_text('[[package]]\nname = "newsradar"\nversion = "1.2.3"\n')
    LOG.write_text("# Changelog\n\n## 1.2.3 - 2026-01-19\n\n- Repaired export\n")
    TRANSLATION.parent.mkdir(parents=True)
    for path in [PRIMARY, TRANSLATION]:
        path.write_text("## Updates\n\n<!-- whats-new:start -->\n<!-- whats-new:end -->\n\nFooter\n")
    return workflow


def test_check_in_every_other_monday_reuses_open_issue(project):
    for day in (2, 9, 16, 23):
        release.remind(date(2026, 2, day))
    comments = project.matching("gh", "issue", "comment", "38")
    assert len(comments) == 2
    for day, (args, _) in zip(("2026-02-09", "2026-02-23"), comments):
        text = args[args.index("--body") + 1]
        assert day in text and "topic selector" in text and "docs: notes" not in text
    assert not project.matching("gh", "issue", "create")
    project.issue = ""
    release.remind(date(2026, 3, 9))
    assert len(project.matching("gh", "issue", "create")) == 1


def test_no_reminder_for_maintenance_only(project):
    project.history = "docs: update guide\0chore: reformat\0ci: change triggers"
    release.remind(date(2026, 2, 9))
    assert not project.matching("gh", "issue")


def test_first_release_stays_manual(project):
    project.tagged = False
    assert release.pending_changes() is None
    release.remind(date(2026, 2, 9))
    with pytest.raises(SystemExit):
        release.prepare("minor")
    assert not project.matching("gh", "release")
    assert not project.matching("git", "log")
    assert not project.matching("uv", "version")


@pytest.mark.parametrize(("history", "bump"), [
    ("feat(settings): editor", "patch"),
    ("feat!: replace format", "minor"),
    ("fix(api): migrate\n\nBREAKING CHANGE: incompatible endpoint", "patch"),
    ("docs: a note\0test: verify schema", "major"),
    ("", "minor"),
])
def test_reject_incompatible_or_empty_release(history, bump):
    with pytest.raises(SystemExit):
        release.changes(history, bump)


def test_prepare_updates_project_lock_changelog_and_whats_new(project):
    release.prepare("minor", "Choose topics")
    assert release.project_version() == "1.3.0"
    assert 'version = "1.3.0"' in Path("uv.lock").read_text()
    assert project.matching("uv", "lock", "--check")
    notes = LOG.read_text()
    assert notes.index("## 1.3.0") < notes.index("## 1.2.3")
    assert "### Added" in notes and "topic selector" in notes
    assert "### Fixed" in notes and "date sorting" in notes
    assert "docs: notes" not in notes
    for readme in (PRIMARY, TRANSLATION):
        text = readme.read_text()
        assert "v1.3.0: Choose topics" in text
        assert f"https://github.com/{REPO}/releases/tag/v1.3.0" in text
        assert text.endswith("Footer\n")


def test_sync_only_updates_missing_translations(project):
    empty_translation = TRANSLATION.read_text()
    assert release.write_whats_new("v1.3.0", "Previously reviewed")
    approved = PRIMARY.read_bytes()
    TRANSLATION.write_text(empty_translation)
    assert release.write_whats_new("v1.3.0", "Nouveautés")
    assert "Nouveautés" in TRANSLATION.read_text()
    assert PRIMARY.read_bytes() == approved
    assert not release.write_whats_new("v1.3.0", "Superseded")
    assert TRANSLATION.read_text().count("/releases/tag/v1.3.0") == 1


@pytest.mark.parametrize(("title", "headline"), [
    ("NewsRadar v1.3.0: New filters", "New filters"),
    ("v1.3.0 — New filters", "New filters"),
    ("New filters", "New filters"),
    ("v1.3.0", "New Features and Improvements"),
    (None, "New Features and Improvements"),
])
def test_sync_whats_new_from_manual_github_release(project, title, headline):
    event = {"release": {"tag_name": "v1.3.0", "name": title, "draft": False, "prerelease": False}}
    Path("event.json").write_text(json.dumps(event))
    release.sync_whats_new()
    for path in (PRIMARY, TRANSLATION):
        assert f"v1.3.0: {headline}" in path.read_text()
    release.sync_whats_new()
    (pr, _), = project.matching("gh", "pr", "create")
    assert pr[pr.index("--head") + 1] == "docs/whats-new-v1.3.0"


def test_prepare_patch_skips_whats_new(project):
    original = {path: path.read_bytes() for path in [PRIMARY, TRANSLATION]}
    project.history = "fix(storage): avoid retries"
    release.prepare("patch")
    assert release.project_version() == "1.2.4"
    assert "## 1.2.4" in LOG.read_text()
    for path, content in original.items():
        assert path.read_bytes() == content


def test_publish_only_reviewed_release_at_tested_commit(project):
    review = {
        "user": {"login": "external-contributor"}, "number": 12, "title": f"chore(release): {TAG}",
        "base": {"ref": "main"}, "merged_at": "2026-01-19", "merge_commit_sha": HEAD,
        "head": {"repo": {"full_name": REPO}, "ref": f"release/{TAG}-{BASE[:12]}"},
        "body": "Better exports\n\n<!-- release-checklist -->\nDo not publish this checklist",
    }
    project.pulls = [review]
    release.publish()
    assert not project.matching("gh", "release", "create")
    review["user"]["login"] = "github-actions[bot]"
    review["head"]["ref"] = f"release/{TAG}-aaaaaaaaaaaa"
    with pytest.raises(SystemExit):
        release.publish()
    assert not project.matching("gh", "release", "create")
    review["head"]["ref"] = f"release/{TAG}-{BASE[:12]}"
    release.publish()
    (args, options), = project.matching("gh", "release", "create", TAG)
    assert "--draft" in args and args[args.index("--target") + 1] == HEAD
    assert "Better exports" in options["input"] and "Repaired export" in options["input"]
    assert "checklist" not in options["input"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def asset_snapshot(directory, commit):
    source = directory / "NewsRadar-1.2.3-Source.zip"
    with ZipFile(source, "w") as archive:
        archive.comment = commit.encode("ascii")
        archive.writestr("README.md", "Sample release")
    inventory = "".join(f"{digest(file)}  {file.name}\n" for file in sorted(directory.iterdir())
                        if file.suffix != ".txt")
    (directory / "SHA256SUMS.txt").write_text(inventory)
    return {
        "tagName": TAG, "targetCommitish": HEAD,
        "assets": [
            {"name": file.name, "size": file.stat().st_size, "state": "uploaded",
             "digest": f"sha256:{digest(file)}"}
            for file in directory.iterdir()
        ],
    }


def test_verify_asset_inventory_and_provenance(project):
    directory = Path("dist")
    directory.mkdir()
    for filename in [
        "NewsRadar-Windows-x64-Setup.exe", "NewsRadar-Android.apk",
        "NewsRadar-macOS-arm64.dmg", "NewsRadar-macOS-Intel.dmg",
    ]:
        (directory / filename).write_bytes(filename.encode("ascii"))
    with pytest.raises(SystemExit):
        release.verify_assets(directory)
    project.remote = asset_snapshot(directory, BASE)
    with pytest.raises(SystemExit):
        release.verify_assets(directory)
    project.remote = asset_snapshot(directory, HEAD)
    release.verify_assets(directory)
    project.remote["targetCommitish"] = BASE
    with pytest.raises(SystemExit):
        release.verify_assets(directory)
    project.remote["targetCommitish"] = HEAD
    (directory / "NewsRadar-Android.apk").write_bytes(b"changed")
    with pytest.raises(SystemExit):
        release.verify_assets(directory)

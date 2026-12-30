"""Commands for the release workflow. Publishing stops at a draft for manual review."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib
from zipfile import BadZipFile, ZipFile

README = Path("README.md")
CHANGELOG = Path("CHANGELOG.md")
WHATS_NEW_START = "<!-- whats-new:start -->"
WHATS_NEW_END = "<!-- whats-new:end -->"
MAX_WHATS_NEW = 5
VERSION = r"\d+\.\d+\.\d+"
_CHECKLIST = "<!-- release-checklist -->"
_BOT = "github-actions[bot]"
_REMINDER = "<!-- newsradar-release-reminder -->"
_GENERIC = "New Features and Improvements"
_SUBJECT = re.compile(r"(?P<kind>[a-z]+)(?:\([^()\n]+\))?(?P<break>!)?:\s+(?P<what>.+)")
_GROUPS = ("Breaking Changes", "Added", "Fixed", "Performance", "Other")
_BUMPS = ("patch", "minor", "major")


def output(*args: str) -> str:
    return subprocess.check_output(args, text=True, encoding="utf-8").strip()


def _run(*args: str) -> None:
    subprocess.run(list(args), check=True)


def project_version() -> str:
    metadata = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    current = metadata["project"]["version"]
    if not re.fullmatch(VERSION, current):
        raise SystemExit("Use a three-part project version.")
    return current


def _section(message: str) -> str | None:
    parsed = _SUBJECT.fullmatch(message.splitlines()[0])
    if (parsed and parsed["break"]) or re.search(r"^BREAKING[ -]CHANGE:", message, re.M):
        return "Breaking Changes"
    kind = parsed["kind"] if parsed else ""
    if kind in {"build", "chore", "ci", "docs", "refactor", "style", "test"}:
        return None
    return {"feat": "Added", "fix": "Fixed", "perf": "Performance"}.get(kind, "Other")


def changes(history: str, bump: str | None = None) -> str:
    sections = {key: [] for key in _GROUPS}
    for message in map(str.strip, history.split("\x00")):
        if message and (key := _section(message)):
            sections[key].append("- " + message.splitlines()[0].strip())

    if bump is not None:
        if bump not in _BUMPS:
            raise SystemExit("Unknown release increment.")
        if sections["Breaking Changes"] and bump != "major":
            raise SystemExit("Select a major increment for breaking changes.")
        if sections["Added"] and bump == "patch":
            raise SystemExit("Select minor or major to include new features.")
        if not any(sections.values()):
            raise SystemExit("No release notes to generate.")

    return "\n\n".join(
        f"### {name}\n\n" + "\n".join(lines)
        for name, lines in sections.items() if lines
    )


def pending_changes(bump: str | None = None) -> str | None:
    last = "v" + project_version()
    if not output("git", "tag", "--merged", "HEAD", "--list", last):
        return None
    history = output("git", "log", "--no-merges", "--format=%B%x00", last + "..HEAD")
    return changes(history, bump)


def remind(today: date) -> None:
    # The weekly workflow can run late. Count full weeks across ISO year boundaries.
    if (today - date(2026, 12, 28)).days // 7 % 2:
        return
    notes = pending_changes()
    if notes == "":
        return
    repo = os.environ["GITHUB_REPOSITORY"]
    owner = repo.split("/")[0]
    tag = "v" + project_version()
    link = f"https://github.com/{repo}"
    if notes is None:
        summary = f"No tag for {tag} in the current history. Review the first release manually."
    else:
        summary = (
            f"[Compare {tag} with main]({link}/compare/{tag}...main) · "
            f"[Prepare a release]({link}/actions/workflows/release.yml)\n\n{notes}"
        )
    body = f"{_REMINDER}\n@{owner} Please review the release status for {today}.\n\n{summary}"
    issues = output(
        "gh", "api", "--paginate", f"repos/{repo}/issues?state=open&per_page=100",
        "--jq", f'.[] | select(.user.login == "{_BOT}" and (.pull_request == null) '
        f'and ((.body // "") | startswith("{_REMINDER}"))) | .number',
    )
    if issues:
        output("gh", "issue", "comment", issues.split()[0], "--body", body)
    else:
        output("gh", "issue", "create", "--title", "NewsRadar release review",
               "--assignee", owner, "--body", body)


def clean_headline(title: str) -> str:
    normalized = " ".join(title.split())
    text = re.sub(rf"^(?:NewsRadar )?v?{VERSION}(?:\s*[:–—-]\s*|$)", "", normalized, flags=re.I)
    if "[" in text or "]" in text:
        raise SystemExit("Remove square brackets from the release headline.")
    return text


def default_headline(notes: str) -> str:
    features = []
    for row in notes.splitlines():
        if row.startswith("- ") and (entry := _SUBJECT.fullmatch(row[2:])):
            if entry["kind"] == "feat" or entry["break"]:
                features.append(entry["what"])
    if not features:
        return _GENERIC
    first = re.sub(r"\s*\(#\d+\)$", "", features[0]).strip().rstrip(".")
    if not first:
        return _GENERIC
    return first[0].upper() + first[1:] + (" and More" if len(features) > 1 else "")


def release_label(tag: str, headline: str) -> str:
    return f"{tag}: {headline}"


def readmes() -> list[Path]:
    return [README, *sorted(Path("docs/i18n").glob("README.*.md"))]


def whats_new_sections() -> dict[Path, tuple[str, str, str]]:
    regions = {}
    for path in readmes():
        content = path.read_text(encoding="utf-8")
        prefix, start, rest = content.partition(WHATS_NEW_START)
        body, end, suffix = rest.partition(WHATS_NEW_END)
        if not start or not end or content.count(start) != 1 or content.count(end) != 1:
            raise SystemExit(f"Check the What's New markers in {path}.")
        regions[path] = (prefix + start, body, end + suffix)
    return regions


def release_title(tag: str) -> str:
    if not tag.endswith(".0"):
        return tag
    body = whats_new_sections()[README][1]
    match = re.search(rf"\[{re.escape(tag)}\s*[:—–-]\s*([^\]\n]+)\]", body)
    return release_label(tag, match[1].strip()) if match else tag


def write_whats_new(tag: str, headline: str) -> bool:
    text = release_label(tag, clean_headline(headline))
    repo = os.environ["GITHUB_REPOSITORY"]
    line = f"- **[{text}](https://github.com/{repo}/releases/tag/{tag})**"
    changed = False
    for path, (prefix, section, suffix) in whats_new_sections().items():
        if re.search(rf"\[{re.escape(tag)}(?=\s|:|\]|—|–|-)", section):
            continue
        rows = [line, *filter(str.strip, section.splitlines())]
        block = "\n".join(rows[:MAX_WHATS_NEW])
        path.write_text(f"{prefix}\n{block}\n{suffix}", encoding="utf-8")
        changed = True
    return changed


def prepare(bump: str, title: str = "") -> None:
    notes = pending_changes(bump)
    if notes is None:
        raise SystemExit(f"Publish v{project_version()} manually before preparing an increment.")
    next_version = output("uv", "version", "--bump", bump, "--dry-run", "--short", "--no-sync")
    if not re.fullmatch(VERSION, next_version):
        raise SystemExit("uv returned an invalid release version.")
    tag = f"v{next_version}"
    if output("git", "tag", "--list", tag):
        raise SystemExit(f"{tag} already exists.")
    history = CHANGELOG.read_text(encoding="utf-8")
    heading = re.search(r"(?m)^## ", history)
    if not heading or re.search(rf"(?m)^## {re.escape(next_version)}\b", history):
        raise SystemExit("Check the changelog headings before updating the release.")
    today = datetime.now(timezone.utc).date()
    entry = f"## {next_version} - {today}\n\n{notes}\n\n"
    new_history = history[:heading.start()] + entry + history[heading.start():]
    if bump != "patch":
        whats_new_sections()
        headline = clean_headline(title) or clean_headline(default_headline(notes))

    _run("uv", "lock", "--check")
    _run("uv", "version", "--no-sync", next_version)
    _run("uv", "lock", "--check")
    CHANGELOG.write_text(new_history, encoding="utf-8")
    if bump != "patch":
        write_whats_new(tag, headline)


def _reviewed_branch(pr: dict, sha: str, repo: str, tag: str) -> bool:
    head = pr.get("head") or {}
    return bool(
        pr.get("merged_at")
        and pr.get("merge_commit_sha") == sha
        and (pr.get("user") or {}).get("login") == _BOT
        and (pr.get("base") or {}).get("ref") == "main"
        and (head.get("repo") or {}).get("full_name") == repo
        and re.fullmatch(rf"release/{re.escape(tag)}-[0-9a-f]{{12}}", head.get("ref", ""))
    )


def _draft_notes(version: str, body: str) -> str:
    intro, marker, _ = body.partition(_CHECKLIST)
    if not marker:
        raise SystemExit("Release checklist marker missing from the merged pull request.")
    history = CHANGELOG.read_text(encoding="utf-8")
    first = re.split(r"(?m)^## ", history, maxsplit=2)
    if len(first) < 2 or not re.match(rf"{re.escape(version)}(?:\s|$)", first[1]):
        raise SystemExit("Latest changelog heading does not match the project version.")
    content = first[1].partition("\n")[2].strip()
    if not content:
        raise SystemExit("No changelog entries found for this release.")
    return "\n\n".join(filter(None, (intro.strip(), content)))


def publish() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    version = project_version()
    tag = f"v{version}"
    sha = output("git", "rev-parse", "HEAD")
    candidates = json.loads(output("gh", "api", f"repos/{repo}/commits/{sha}/pulls"))
    approved = [pr for pr in candidates if _reviewed_branch(pr, sha, repo, tag)]
    if not approved:
        return
    parent = output("git", "rev-parse", "HEAD^")
    expected = f"release/{tag}-{parent[:12]}"
    matching = [pr for pr in approved if pr["head"]["ref"] == expected]
    if len(matching) != 1:
        raise SystemExit("main changed after preparation. Review a fresh release PR.")
    notes = _draft_notes(version, matching[0].get("body") or "")
    remote_tag = f"refs/tags/{tag}"
    existing = output("git", "ls-remote", "--tags", "origin", remote_tag, remote_tag + "^{}")
    if existing:
        targets = dict(reversed(row.split()) for row in existing.splitlines())
        if targets.get(remote_tag + "^{}", targets.get(remote_tag)) != sha:
            raise SystemExit(f"The existing {tag} tag points to another commit.")
        return
    subprocess.run(
        ["gh", "release", "create", tag, "--target", sha, "--title", release_title(tag),
         "--draft", "--notes-file", "-"],
        input=notes, text=True, check=True,
    )


def _manifest(path: Path, files: set[str]) -> dict[str, str]:
    digests = {}
    for row in path.read_text(encoding="utf-8").splitlines():
        line = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", row)
        if not line or line[2] not in files or line[2] in digests:
            raise SystemExit("Unexpected or duplicate entry in SHA256SUMS.txt.")
        digests[line[2]] = line[1].lower()
    if digests.keys() != files:
        raise SystemExit("SHA256SUMS.txt is incomplete.")
    return digests


def verify_assets(directory: Path) -> None:
    version = project_version()
    tag = f"v{version}"
    archive = f"NewsRadar-{version}-Source.zip"
    manifest = "SHA256SUMS.txt"
    files = {
        archive, "NewsRadar-Android.apk", "NewsRadar-Windows-x64-Setup.exe",
        "NewsRadar-macOS-arm64.dmg", "NewsRadar-macOS-Intel.dmg",
    }
    expected = files | {manifest}
    paths = {p.name: p for p in directory.iterdir()}
    if paths.keys() != expected or any(
        p.is_symlink() or not p.is_file() or not p.stat().st_size for p in paths.values()
    ):
        raise SystemExit("Release folder must contain only " + ", ".join(sorted(expected)) + ".")

    checksums = _manifest(paths[manifest], files)
    commit = output("git", "rev-parse", "HEAD")
    try:
        with ZipFile(paths[archive]) as source:
            if source.comment != commit.encode("ascii"):
                raise SystemExit("Source archive was built from a different commit.")
    except BadZipFile as exc:
        raise SystemExit("Invalid source archive.") from exc

    info = json.loads(output("gh", "release", "view", tag, "--json", "tagName,targetCommitish,assets"))
    if info.get("tagName") != tag or info.get("targetCommitish") != commit:
        raise SystemExit("GitHub release and local checkout differ.")
    assets = info.get("assets") or []
    uploaded = {entry["name"]: entry for entry in assets}
    if uploaded.keys() != expected or len(assets) != len(expected):
        raise SystemExit("Remote asset inventory is incomplete or includes extra files.")
    for name, path in paths.items():
        record = uploaded[name]
        if record.get("state") != "uploaded" or record.get("size") != path.stat().st_size:
            raise SystemExit(f"{name} upload incomplete or size mismatch.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if (name in files and digest != checksums[name]) or record.get("digest") != "sha256:" + digest:
            raise SystemExit(f"{name} checksum mismatch.")
    print(f"Verified {len(expected)} assets for {tag} at {commit}.")


def sync_whats_new() -> None:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    release = event.get("release", {})
    tag = release.get("tag_name") or ""
    if release.get("prerelease") or release.get("draft") or not re.fullmatch(r"v\d+\.\d+\.0", tag):
        return
    headline = clean_headline(release.get("name") or "")
    if not write_whats_new(tag, headline or _GENERIC):
        return

    branch = f"docs/whats-new-{tag}"
    active = output("gh", "pr", "list", "--base", "main", "--head", branch,
                    "--state", "open", "--json", "number")
    if json.loads(active):
        return
    owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
    title = f"docs(readme): highlight {tag}"
    if headline:
        body = f"@{owner} Review the new entry **{release_label(tag, headline)}** in all translations."
    else:
        body = f"@{owner} {tag} was published without a subtitle. Review the proposed title before merging."

    _run("git", "add", "--", *map(str, readmes()))
    _run("git", "diff", "--cached", "--check")
    _run("git", "-c", f"user.name={_BOT}", "-c", f"user.email=41898282+{_BOT}@users.noreply.github.com",
         "commit", "-m", title)
    _run("gh", "auth", "setup-git")
    _run("git", "push", "origin", f"HEAD:refs/heads/{branch}")
    output("gh", "pr", "create", "--base", "main", "--head", branch,
           "--title", title, "--assignee", owner, "--body", body)


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    commands.add_parser("remind").set_defaults(action=lambda: remind(datetime.now(timezone.utc).date()))
    commands.add_parser("publish", help="Prepare the GitHub draft").set_defaults(action=publish)
    commands.add_parser("sync-whats-new").set_defaults(action=sync_whats_new)
    assets = commands.add_parser("verify-assets")
    assets.add_argument("directory", type=Path)
    assets.set_defaults(action=verify_assets)
    version = commands.add_parser("prepare")
    version.add_argument("bump", choices=_BUMPS)
    version.add_argument("--title", default="")
    version.set_defaults(action=prepare)
    args = vars(parser.parse_args())
    action = args.pop("action")
    action(**args)


if __name__ == "__main__":
    _main()

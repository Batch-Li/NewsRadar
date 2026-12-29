"""Build and launch the installed NewsRadar application on its target platform."""

import hashlib
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
UI = ROOT / "desktop/ui"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
READER_STYLES = ("style.css", "reader.css")
READER_SCRIPTS = ("changes.js", "library.js", "reader.js", "app.js")
BRAND_ASSETS = tuple("brands/" + file.name for file in sorted((UI / "brands").iterdir())
                     if file.suffix in {".png", ".svg"})
READER_ASSETS = (*READER_STYLES, *READER_SCRIPTS, "landscape.svg", "icon.svg", *BRAND_ASSETS)


def web_reader(target: Path, script: str):
    target.mkdir(parents=True, exist_ok=True)
    (target / "brands").mkdir(exist_ok=True)
    for asset in (script, *READER_ASSETS):
        shutil.copyfile(UI / asset, target / asset)
    html = (UI / "index.html").read_text(encoding="utf-8")
    styles = "".join(f'<link rel="stylesheet" href="{name}">' for name in READER_STYLES)
    scripts = "".join(f'<script src="{name}"></script>' for name in (script, *READER_SCRIPTS))
    html = html.replace("<style>/*STYLE*/</style>", styles + '<link rel="icon" href="icon.svg">')
    html = html.replace("<script>/*SCRIPT*/</script>", scripts)
    html = html.replace("'unsafe-inline' 'unsafe-eval'", "'self'").replace("style-src 'unsafe-inline'", "style-src 'self' 'unsafe-inline'")
    html = html.replace("img-src data:", "img-src 'self' data:")
    if script == "charts.js":
        html = html.replace("default-src 'none'", "default-src 'none'; connect-src 'self'")
        html = html.replace("<title>NewsRadar</title>", "<title>NewsRadar · 公开热榜</title>")
    (target / "index.html").write_text(html.replace("__VERSION__", VERSION), encoding="utf-8")


def site():
    """Build the public charts and keep the interactive demo on its own path."""
    import asyncio
    import json

    if __package__ is None:
        sys.path.insert(0, str(ROOT))
    from desktop.charts import fetch_public_charts

    data = asyncio.run(fetch_public_charts())
    target = OUT / "preview"
    web_reader(target, "charts.js")
    web_reader(target / "demo", "demo.js")
    (target / "charts.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def windows_installer(tmp: Path, app: Path, target: Path) -> Path:
    from PIL import Image

    stage = app.parent
    compiler = shutil.which("ISCC.exe") or Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe"
    with Image.open(ROOT / "desktop/icon.png") as icon:
        icon.save(stage / "icon.ico", format="ICO", sizes=[(i, i) for i in (16, 32, 48, 64, 128, 256)])
    for notice in (ROOT / "COPYRIGHT.md", ROOT / "third_party/licenses/Horizon-MIT.txt"):
        shutil.copyfile(notice, stage / notice.name)
    subprocess.run([compiler, "/Qp", f"/O{target}", f"/DVersion={VERSION}", f"/DInputDir={stage}",
                    ROOT / "desktop/windows.iss"], check=True)
    installer = target / "NewsRadar-Windows-x64-Setup.exe"
    installed = tmp / "installed"
    subprocess.run([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOICONS",
                    f"/DIR={installed}"], check=True, timeout=120)
    subprocess.run([installed / "NewsRadar.exe", "--smoke-test"], check=True, cwd=installed, timeout=120)
    return installer


def mac_installer(tmp: Path, app: Path, target: Path, arch: str) -> Path:
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION,
                NSHumanReadableCopyright="Copyright © 2026 Batch-Li")
    plist.write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--sign", "-", app], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    stage, mount = tmp / "image", tmp / "mounted"
    stage.mkdir()
    shutil.move(app, stage / app.name)
    (stage / "Applications").symlink_to("/Applications", target_is_directory=True)
    for notice in (ROOT / "COPYRIGHT.md", ROOT / "third_party/licenses/Horizon-MIT.txt"):
        shutil.copyfile(notice, stage / notice.name)
    dmg = target / f"NewsRadar-{arch}.dmg"
    subprocess.run(["hdiutil", "create", "-volname", "NewsRadar", "-srcfolder", stage,
                    "-fs", "HFS+", "-format", "UDZO", tmp / dmg.name], check=True)
    subprocess.run(["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount,
                    tmp / dmg.name], check=True)
    try:
        subprocess.run([mount / app.name / "Contents/MacOS/NewsRadar", "--smoke-test"],
                       check=True, cwd=tmp, timeout=120)
    finally:
        # macOS may briefly keep the freshly launched bundle open after it exits.
        import time
        for attempt in range(5):
            result = subprocess.run(["hdiutil", "detach", mount])
            if result.returncode == 0:
                break
            if result.returncode != 16 or attempt == 4:
                result.check_returncode()
            time.sleep(1 + attempt)
    shutil.copyfile(tmp / dmg.name, dmg)
    return dmg


def bundle():
    windows = sys.platform == "win32"
    if not windows and sys.platform != "darwin":
        raise SystemExit("Build on macOS or Windows")
    name = "NewsRadar"
    arch = "Windows-x64" if windows else "macOS-" + ("arm64" if platform.machine() == "arm64" else "Intel")
    expected = os.getenv("NEWSRADAR_BUILD_TARGET")
    if (expected and arch != expected) or (windows and platform.machine().lower() not in {"amd64", "x86_64"}):
        raise SystemExit(f"Unexpected build platform: {sys.platform} / {platform.machine()}")
    target = OUT / f"{name}-{arch}"
    target.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary)
        flags = [
            "--onefile" if windows else "--onedir", "--windowed", "--name", name,
            "--workpath", str(tmp / "work"), "--distpath", str(tmp / "dist"), "--specpath", temporary,
            "--paths", str(ROOT), "--icon", str(ROOT / "desktop/icon.png"), "--noupx",
            "--copy-metadata", "newsradar", "--copy-metadata", "keyring",
            "--add-data", f"{ROOT / 'profiles'}:profiles",
            "--add-data", f"{ROOT / 'data/config.cn.json'}:data",
            "--add-data", f"{ROOT / 'third_party/licenses'}:third_party/licenses",
            "--add-data", f"{ROOT / 'COPYRIGHT.md'}:.",
            "--collect-data", "opencc", "--collect-data", "certifi", "--collect-data", "trafilatura",
            "--hidden-import", "markdown.extensions.sane_lists",
            "--hidden-import", "qrcode.image.svg", "--hidden-import", "keyring.backends.null",
            "--exclude-module", "pytest", "--exclude-module", "tkinter",
        ]
        for asset in ("index.html", "translate.js", "search-page.js", *READER_ASSETS):
            flags.extend(["--add-data", f"{UI / asset}:desktop/ui/{Path(asset).parent.as_posix()}"])
        if windows:
            flags.extend(["--hidden-import", "webview.platforms.edgechromium", "--hidden-import", "webview.platforms.winforms",
                          "--collect-all", "pythonnet", "--collect-all", "clr_loader"])
        else:
            flags.extend(["--osx-bundle-identifier", "io.github.batch-li.newsradar", "--hidden-import", "webview.platforms.cocoa"])
        subprocess.run([sys.executable, "-m", "PyInstaller", *flags, str(ROOT / "desktop/launch.py")],
                       check=True, cwd=ROOT)
        app = tmp / "dist" / ("NewsRadar.exe" if windows else "NewsRadar.app")
        package = windows_installer(tmp, app, target) if windows else mac_installer(tmp, app, target, arch)
        with package.open("rb") as binary_file:
            digest = hashlib.file_digest(binary_file, "sha256").hexdigest()
        (target / "SHA256SUMS.txt").write_text(f"{digest}  {package.name}\n", encoding="utf-8")
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as file:
                file.write(f"### {arch}\n\n`{package.name}` · SHA-256\n\n`{digest}`\n")
    print(f"Built and verified {target.name}")


if __name__ == "__main__":
    site() if "--site" in sys.argv else bundle()

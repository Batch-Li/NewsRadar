"""Bundle the desktop beta on the target system and smoke-test the executable."""

from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
UI = ROOT / "desktop/ui"


def web_reader(target: Path, script: str):
    target.mkdir(parents=True, exist_ok=True)
    for asset in ["style.css", "app.js", script, "landscape.svg", "icon.svg"]:
        shutil.copyfile(UI / asset, target / asset)
    html = (UI / "index.html").read_text(encoding="utf-8")
    html = html.replace("<style>/*STYLE*/</style>", '<link rel="stylesheet" href="style.css"><link rel="icon" href="icon.svg">')
    html = html.replace("<script>/*SCRIPT*/</script>", f'<script src="{script}"></script><script src="app.js"></script>')
    html = html.replace("'unsafe-inline' 'unsafe-eval'", "'self'").replace("style-src 'unsafe-inline'", "style-src 'self' 'unsafe-inline'")
    html = html.replace("img-src data:", "img-src 'self' data:")
    if script == "charts.js":
        html = html.replace("default-src 'none'", "default-src 'none'; connect-src 'self'")
        html = html.replace("<title>NewsRadar</title>", "<title>NewsRadar · 公开热榜</title>")
    (target / "index.html").write_text(html, encoding="utf-8")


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


def bundle():
    windows = sys.platform == "win32"
    if not windows and sys.platform != "darwin":
        raise SystemExit("Build on macOS or Windows")
    name = "NewsRadar"
    arch = "Windows-x64" if windows else "macOS-" + ("arm64" if platform.machine() == "arm64" else "Intel")
    target = OUT / f"{name}-{arch}-beta"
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
            "--collect-data", "opencc", "--collect-data", "certifi", "--collect-data", "trafilatura",
            "--hidden-import", "markdown.extensions.sane_lists",
            "--hidden-import", "qrcode.image.svg", "--hidden-import", "keyring.backends.null",
            "--exclude-module", "pytest", "--exclude-module", "tkinter",
        ]
        for asset in ["index.html", "style.css", "app.js", "landscape.svg", "icon.svg"]:
            flags.extend(["--add-data", f"{UI / asset}:desktop/ui"])
        if windows:
            flags.extend(["--hidden-import", "webview.platforms.edgechromium", "--hidden-import", "webview.platforms.winforms",
                          "--collect-all", "pythonnet", "--collect-all", "clr_loader"])
        else:
            flags.extend(["--osx-bundle-identifier", "io.github.batch-li.newsradar", "--hidden-import", "webview.platforms.cocoa"])
        subprocess.run([sys.executable, "-m", "PyInstaller", *flags, str(ROOT / "desktop/launch.py")],
                       check=True, cwd=ROOT)
        app = tmp / "dist" / ("NewsRadar.exe" if windows else "NewsRadar.app")
        binary = app if windows else app / "Contents/MacOS/NewsRadar"
        subprocess.run([binary, "--smoke-test"], cwd=tmp, check=True, timeout=90)
        if windows:
            shutil.copyfile(app, target / app.name)
        else:
            subprocess.run(["ditto", "-c", "-k", "--keepParent", app, target / "NewsRadar.app.zip"], check=True)
        shutil.copyfile(ROOT / "third_party/licenses/Horizon-MIT.txt", target / "Horizon-MIT.txt")
    print(f"Built and verified {target.name}")


if __name__ == "__main__":
    site() if "--site" in sys.argv else bundle()

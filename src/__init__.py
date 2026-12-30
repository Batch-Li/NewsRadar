"""NewsRadar's Python package and release information."""

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _release() -> str:
    # A checkout may be running in an environment installed from an older wheel.
    manifest = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if manifest.is_file():
        with manifest.open("rb") as stream:
            project = tomllib.load(stream).get("project", {})
        if project.get("name") == "newsradar" and project.get("version"):
            return project["version"]

    try:
        return version("newsradar")
    except PackageNotFoundError:
        return "0+unknown"


__version__ = _release()

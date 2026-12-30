"""Publish UTF-8 files without exposing partial contents."""

import os
import tempfile
from pathlib import Path


def atomic_write_text(path: Path, content: str) -> None:
    """Stage a whole file on the destination volume, then commit it by rename."""
    staging = tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
    )
    try:
        with staging:
            staging.write(content.encode("utf-8"))
            staging.flush()
            os.fsync(staging.fileno())
        os.replace(staging.name, path)
    except BaseException:
        Path(staging.name).unlink(missing_ok=True)
        raise

"""Create a fresh private work area from the reviewed runtime included in the distribution."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path, PurePosixPath
import sys
import zipfile


def initialise(target):
    assets = Path(__file__).resolve().parents[1] / "assets"
    source = assets / "framework.zip"
    if not source.is_file():
        raise ValueError("Use a packaged skill or run the repository directly.")
    expected = (assets / "framework.sha256").read_text(encoding="ascii").strip()
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
        raise ValueError("Framework checksum mismatch.")
    with zipfile.ZipFile(source) as files:
        names = set()
        for info in files.infolist():
            name = PurePosixPath(info.filename)
            if (name.is_absolute() or ".." in name.parts or ":" in info.filename or "\\" in info.filename
                    or name.as_posix() != info.filename or name.as_posix().casefold() in names):
                raise ValueError("Invalid package path.")
            names.add(name.as_posix().casefold())
        if not names or files.testzip():
            raise ValueError("Invalid package contents.")
        target.mkdir(parents=True, exist_ok=False)
        for item in files.infolist():
            out = target / item.filename
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as f:
                f.write(files.read(item))
    return len(names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory outside the shared repository")
    try:
        count = initialise(parser.parse_args().destination)
        print(f"Ready: {count} files. Start with AGENTS.md.")
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(str(exc) if isinstance(exc, ValueError) else type(exc).__name__, file=sys.stderr)
        sys.exit(2)

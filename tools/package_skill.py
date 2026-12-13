"""Build the reviewed skill offline. The allowlist never expands to include local research files."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]
SKILL = "research-assistant"
SOURCE = ROOT / "skills" / SKILL
LOCK = ROOT / "tools" / "distribution.sha256"
BLOCKED = {"outputs", "private", "archive", "archives", "archived_runs", ".git", "node_modules", "__pycache__"}
TYPES = {".md", ".mjs", ".py", ".yaml", ".yml", ".json", ".txt", ".csv", ".tex", ".sty", ".bib", ".do"}
DENY = re.compile(
    r"(?i)(?:\b[A-Z]:[\\/]|/(?:Users|home)/|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def clean(root, name):
    rel = PurePosixPath(name)
    if (rel.is_absolute() or rel.as_posix() != name or ".." in rel.parts or ":" in name
            or "\\" in name or BLOCKED.intersection(rel.parts)
            or any(s.endswith("-personal") for s in rel.parts)
            or rel.name in {"style-profile.md", ".env"} or ".private." in name
            or (rel.suffix not in TYPES and rel.name not in {".gitkeep", ".gitignore", ".gitattributes"})):
        raise ValueError("invalid distribution path")
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError("missing or redirected distribution input")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if DENY.search(data.decode("utf-8-sig")):
        raise ValueError(f"privacy match in {name}")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    result = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if name in result:
            raise ValueError("duplicate entry")
        data = clean(ROOT, name)
        if sha(data) != digest:
            raise ValueError(f"unreviewed change in {name}")
        result[name] = data
    return result


def archive(mapping):
    out = BytesIO()
    with ZipFile(out, "w") as z:
        for name, data in sorted(mapping.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return out.getvalue()


def build():
    files = inputs()
    prefix = SOURCE.relative_to(ROOT).as_posix() + "/"
    entry = {k[len(prefix):]: v for k, v in files.items() if k.startswith(prefix)}
    if "SKILL.md" not in entry or "AGENTS.md" not in files or "scripts/init_workspace.py" not in entry:
        raise ValueError("incomplete skill")
    # Keep nested skill metadata out of discovery. Expand only when starting a private workspace.
    runtime = archive(files)
    entry["assets/framework.zip"] = runtime
    entry["assets/framework.sha256"] = (sha(runtime) + "\n").encode()
    return archive({f"{SKILL}/{k}": v for k, v in entry.items()})


if __name__ == "__main__":
    data = build()
    dest = ROOT / "outputs" / f"{SKILL}-v2.zip"
    if dest.resolve() != dest:
        sys.exit("Invalid package destination")
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(data)
    print(f"{dest.name}  sha256={sha(data)}")

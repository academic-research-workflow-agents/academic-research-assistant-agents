"""Verify that installing an offline package needs no access to research cases."""
import hashlib
import importlib.util
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest


ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reviewed_bundle(tmp_path, monkeypatch):
    builder = load("builder", ROOT / "tools/package_skill.py")
    blob = builder.build()
    assert blob == builder.build()
    with ZipFile(BytesIO(blob)) as z:
        assert z.testzip() is None
        assert [s for s in z.namelist() if s.endswith("SKILL.md")] == ["research-assistant/SKILL.md"]
        content = z.read("research-assistant/assets/framework.zip")
        assert hashlib.sha256(content).hexdigest() == z.read("research-assistant/assets/framework.sha256").decode().strip()
        z.extractall(tmp_path)
    with ZipFile(BytesIO(content)) as framework:
        entries = set(framework.namelist())
        assert framework.testzip() is None
        assert not any("outputs/" in f or "-personal/" in f or ".private." in f for f in entries)
        assert len({part for f in entries for part in Path(f).parts if part.startswith("Subagent_")}) == 7
        assert all(f.split("examples/")[1].split("/")[0] in {"example_research", "_demo_research_case"} for f in entries if "/examples/" in f)
    init = load("installer", tmp_path / "research-assistant/scripts/init_workspace.py")
    with pytest.raises(FileExistsError):
        init.initialise(tmp_path)
    assets = tmp_path / "research-assistant/assets"
    (assets / "framework.zip").write_bytes(b"untrusted")
    with pytest.raises(ValueError):
        init.initialise(tmp_path / "fail")
    assert not (tmp_path / "fail").exists()
    # A new file in a local project never gets bundled by globbing.
    (tmp_path / "private.md").write_text("local only", encoding="utf-8")
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "LOCK", tmp_path / "lock")
    builder.LOCK.write_text("0" * 64 + "  private.md\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unreviewed"):
        builder.inputs()


def test_paths_are_allowlisted(tmp_path):
    builder = load("packager", ROOT / "tools/package_skill.py")
    for name in ("../test.md", "archive/data.csv", "outputs/file.md", "style-profile.md",
                 "input.private.json", "paper.pdf", "demo-personal/s.md"):
        with pytest.raises(ValueError, match="invalid distribution path"):
            builder.clean(tmp_path, name)

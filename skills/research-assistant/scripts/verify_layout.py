"""Check the complete conversion report against the current source registry and files."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from flow import Problem, case_root, compact, decode, local, require, sha, text


def verify(root):
    manifest = decode(text(local(root, "manifests/source_manifest.json")))
    report = decode(text(local(root, "outputs/runtime/source_conversion_report.json")))
    require(manifest["content_mode"] == "layout_only" and manifest["research_case"] == root.parent.name
            and manifest["case_id"] == report["case_id"] == root.name and report["status"] == "pass",
            "invalid case or mode")
    declared, found = manifest["sources"], report["processed"]
    require(isinstance(declared, list) and declared and isinstance(found, list)
            and len(declared) == len(found), "incomplete report")
    by_id = {item["id"]: item for item in found}
    require(len(by_id) == len(found) and set(by_id) == {i["id"] for i in declared}, "source id mismatch")
    targets, flagged = set(), []
    for n, item in enumerate(declared, 1):
        entry = by_id[item["id"]]
        try:
            src = local(root, item["path"])
            dst = local(root, entry["output"])
            expected = root / "outputs/build/formatted" / item["target"]
            converter = {"latex": "byte-copy", "markdown": "pandoc:gfm-to-latex"}[item["format"]]
            require(src.is_relative_to(root / "inputs") and dst.is_relative_to(root / "outputs/build/formatted")
                    and src == local(root, entry["input"]) and dst == expected and dst not in targets,
                    "source or output mismatch")
            targets.add(dst)
            require(converter == entry["converter"] and src.read_bytes().strip() and dst.read_bytes().strip()
                    and sha(src) == entry["input_sha256"] and sha(dst) == entry["output_sha256"],
                    "empty or changed file")
            if converter == "byte-copy":
                require(entry["input_sha256"] == entry["output_sha256"], "byte copy mismatch")
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            flagged.append(n)
    return {"sources": len(declared), "flagged": len(flagged), "first": flagged[:8]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    args = parser.parse_args()
    try:
        result = verify(case_root(args.root))
        print(compact(result))
        sys.exit(1 if result["flagged"] else 0)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

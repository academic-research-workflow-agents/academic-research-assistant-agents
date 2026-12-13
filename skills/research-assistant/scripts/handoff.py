"""A short, versioned task handoff. No model calls, source copies or implicit reuse."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import sys

from flow import Problem, case_root, check_component, compact, decode, local, require, sha


def folder(root, create):
    parent = root
    for name in ("outputs", "handoffs"):
        parent = parent / name
        require(parent.resolve() == parent, "redirected handoff directory")
        if create:
            parent.mkdir(exist_ok=True)
        check_component(parent)
        require(parent.is_dir(), "missing handoff directory")
    return parent


def fingerprint(root, name):
    path = local(root, name)
    require("handoffs" not in path.relative_to(root).parts, "watch source files or reports only")
    return sha(path)


def valid_record(doc):
    require(isinstance(doc, dict) and doc.get("version") == 1, "invalid handoff format")
    for field in ("scope", "next"):
        require(isinstance(doc.get(field), str) and doc[field].strip(), "missing scope or next action")
    require(isinstance(doc.get("open"), list) and all(isinstance(s, str) and s.strip() for s in doc["open"]),
            "invalid open items")
    require(isinstance(doc.get("files"), dict) and doc["files"], "empty file list")
    require(all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in doc["files"].values()),
            "invalid file digest")
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    choices = parser.add_subparsers(dest="action", required=True)
    save = choices.add_parser("save")
    save.add_argument("--scope", required=True)
    save.add_argument("--next", required=True)
    save.add_argument("--open", action="append", default=[])
    save.add_argument("--watch", nargs="+", required=True, help="explicit relative source/report paths")
    resume = choices.add_parser("resume")
    resume.add_argument("--pin", help="expected digest from save, for a separate session")
    for sub in (save, resume):
        sub.add_argument("id", help="new task or phase id, e.g. check-02")
    args = parser.parse_args()
    root = case_root(args.root)
    require(root.is_dir() and re.fullmatch("[a-zA-Z0-9_-]{1,64}", args.id), "invalid case or handoff id")
    name = "step-" + args.id + ".json"
    if args.action == "save":
        files = {s: fingerprint(root, s) for s in args.watch}
        doc = valid_record({"version": 1, "scope": args.scope, "next": args.next,
                            "open": args.open, "files": files})
        data = (compact(doc) + "\n").encode()
        target = folder(root, True) / name
        with target.open("xb") as f:
            f.write(data)
        print(compact({"id": args.id, "pin": hashlib.sha256(data).hexdigest(),
                       "watched": len(files), "open": len(args.open)}))
        return 0
    path = folder(root, False) / name
    require(path.resolve() == path and path.is_file(), "missing or redirected handoff")
    check_component(path)
    data = path.read_bytes()
    if args.pin:
        require(args.pin == hashlib.sha256(data).hexdigest(), "handoff digest mismatch")
    doc = valid_record(decode(data.decode("utf-8")))
    stale = []
    for i, (key, expected) in enumerate(doc["files"].items(), 1):
        try:
            if fingerprint(root, key) == expected:
                continue
        except (OSError, RuntimeError, ValueError):
            pass
        stale.append(i)
    report = {"pinned": bool(args.pin), "watched": len(doc["files"]), "stale": len(stale),
              "open_count": len(doc["open"]), "record": path.relative_to(root).as_posix()}
    if stale:
        report["first_stale"] = stale[:5]
    else:
        for k in ("scope", "next", "open"):
            if len(compact(doc[k]).encode()) <= 480:
                report[k] = doc[k]
            else:
                report.setdefault("expand", []).append(k)
    print(compact(report))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

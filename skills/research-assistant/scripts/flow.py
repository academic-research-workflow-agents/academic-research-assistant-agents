"""Read-only projections of case artifacts. Python 3.10+, standard library."""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import math
import re
import stat
import sys
from collections import Counter
from pathlib import Path


class Problem(ValueError):
    pass


def require(value, message):
    if not value:
        raise Problem(message)


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def unique(items):
    result = {}
    for k, v in items:
        require(k not in result, "duplicate JSON field")
        result[k] = v
    return result


def decode(text):
    return json.loads(text, object_pairs_hook=unique, parse_constant=bad_number)


def bad_number(_):
    raise Problem("invalid JSON number")


def check_component(path):
    # A restricted Windows host may deny GetFinalPathNameByHandle on regular
    # files. Check every component without following links, including junctions.
    metadata = path.lstat()
    require(not stat.S_ISLNK(metadata.st_mode)
            and not getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400),
            "redirected path")


def case_root(value):
    root = Path(value).absolute()
    check_component(root)
    require(root.is_dir(), "expected a case directory")
    return root.resolve()


def local(root, name):
    """Never resolve agent-selected paths outside the active case."""
    path = Path(name)
    require(name and not path.anchor and ".." not in path.parts and ":" not in name,
            "expected a relative path in this case")
    candidate = root
    for part in path.parts:
        candidate /= part
        check_component(candidate)
    candidate = candidate.resolve()
    require(candidate.is_relative_to(root) and candidate.is_file(), "file outside this case")
    return candidate


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def text(path):
    return path.read_text(encoding="utf-8-sig")


def pointer(obj, key):
    if not key:
        return obj
    require(key.startswith("/"), "use a JSON pointer such as /panels")
    for part in key[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, list):
            require(part.isdecimal(), "list index expected")
            obj = obj[int(part)]
        else:
            require(isinstance(obj, dict) and part in obj, "missing JSON field")
            obj = obj[part]
    return obj


def rows(path, at="", before=None):
    if before is not None:
        require(not at, "diff takes two entire text files")
        lines = difflib.unified_diff(text(before).splitlines(keepends=True),
                                     text(path).splitlines(keepends=True),
                                     "before", "after", n=2)
        for line in lines:
            yield {"line": line}
        return
    ext = path.suffix.lower()
    require(not at or ext == ".json", "--at requires a JSON file")
    if ext in (".csv", ".tsv"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            table = csv.DictReader(f, delimiter="\t" if ext == ".tsv" else ",", strict=True)
            names = table.fieldnames
            require(names and all(names) and len(names) == len(set(names)), "empty or duplicate columns")
            for row in table:
                require(None not in row and None not in row.values(), "inconsistent column count")
                yield row
    elif ext == ".jsonl":
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    value = decode(line)
                    require(isinstance(value, dict), "JSONL object expected")
                    yield value
    elif ext == ".json":
        value = pointer(decode(text(path)), at)
        if not at and isinstance(value, dict) and isinstance(value.get("pages"), list):
            value = value["pages"]
        for row in value if isinstance(value, list) else [value]:
            yield row if isinstance(row, dict) else {"value": row}
    else:
        require(ext in {".txt", ".md", ".tex", ".bib", ".log", ".do", ".sty", ".py", ".mjs", ".yaml", ".yml"},
                "expected a UTF-8 text artifact")
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                yield {"line": line.rstrip("\n")}


def nonempty(v):
    return v is not None and bool(str(v).strip())


def number(v):
    try:
        n = float(v)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def problems(row, kind, index, seen, keys, required):
    """Return all structural problems for this row, without suppressing unsuccessful results."""
    errors = []
    if kind == "evidence":
        required = ["citation_key", "page_span", "claim_summary", "confidence", *required]
        for k in ("citation_key", "page_span", "claim_summary"):
            if not isinstance(row.get(k), str) and not (k == "page_span" and type(row.get(k)) is int):
                errors.append("invalid_" + k)
    elif kind == "pages":
        if row.get("page_index") != index:
            errors.append("page_order")
        if not isinstance(row.get("text"), str) or not row["text"].strip():
            errors.append("blank_page")
    elif kind == "models":
        required = ["model_label", *required]
        if number(row.get("ok")) != 1:
            errors.append("execution")
        n, b, s, p = (number(row.get(k)) for k in ("nobs", "coef", "se", "pvalue"))
        if n is None or n <= 0 or not n.is_integer():
            errors.append("nobs")
        if b is None:
            errors.append("coef")
        if s is None or s <= 0:
            errors.append("se")
        if p is None or not 0 <= p <= 1:
            errors.append("pvalue")
    elif kind == "panels":
        required = ["panel_id", "panel_path", *required]
        if row.get("status") != "success" or number(row.get("exception_count")) != 0:
            errors.append("panel")
    elif kind == "issues":
        if str(row.get("severity")).casefold() not in ("info", "ok"):
            errors.append("review_issue")
    if keys:
        identity = tuple(str(row.get(k, "")).strip() for k in keys)
        if any(not x or row.get(k) is None for x, k in zip(identity, keys)):
            errors.append("empty_key")
        elif identity in seen:
            errors.append("duplicate_key")
        else:
            seen.add(identity)
    for k in required:
        if not nonempty(row.get(k)):
            errors.append("missing_" + k)
    return sorted(set(errors))


def inspect(path, kind, keys=(), required=(), *, collect=False):
    at = {"panels": "/panels", "issues": "/issues", "pages": "/pages"}.get(kind, "")
    faults, seen, sources, bad = Counter(), set(), set(), []
    count = flagged = 0
    for count, row in enumerate(rows(path, at), 1):
        if kind == "evidence" and nonempty(row.get("citation_key")):
            sources.add(str(row["citation_key"]))
        errors = problems(row, kind, count, seen, keys, required)
        if errors:
            flagged += 1
            faults.update(errors)
            if collect or len(bad) < 3:
                bad.append([count, errors])
    if count == 0 and kind != "issues":
        faults["no_records"] += 1
    if kind in ("pages", "panels", "issues"):
        doc = decode(text(path))
        require(isinstance(pointer(doc, at), list), "report requires a list")
        if kind == "issues":
            if doc.get("status") != "pass":
                faults["report_not_pass"] += 1
        else:
            field = "panel_count" if kind == "panels" else "page_count"
            if doc.get(field) != count:
                faults["count_mismatch"] += 1
            if kind == "panels" and doc.get("success_count") != count:
                faults["success_count"] += 1
    result = {"rows": count, "flagged": flagged, "faults": dict(faults)}
    if kind == "evidence":
        result["sources"] = len(sources)
    if bad:
        result["first"] = bad[:3]
    return result, bad


def matches(row, where, terms):
    for key, value in where:
        if key not in row or str(row[key]) != value:
            return False
    if not terms:
        return True
    values = "\n".join(str(v) for v in row.values()).casefold()
    return any(term in values for term in terms)


def selected(args, path, before):
    filters = [part.split("=", 1) for part in args.where]
    require(all(len(part) == 2 and part[0] for part in filters), "use --where field=value")
    terms = [term.casefold() for term in args.find]
    heading, fence = 0, None
    if args.section:
        require(path.suffix.lower() == ".md" and not before, "--section takes a Markdown document")
    for n, row in enumerate(rows(path, args.at, before), 1):
        if args.section:
            line = row["line"]
            marker = re.match(r"^ {0,3}([~]{3,}|[\x60]{3,})", line)
            if marker:
                run = marker[1]
                if not fence:
                    fence = run
                elif run.startswith(fence) and not line[marker.end():].strip():
                    fence = None
            match = None if fence else re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*$", line)
            if match:
                depth = len(match[1])
                if depth <= heading:
                    heading = 0
                if not heading and args.section.casefold() in match[2].casefold():
                    heading = depth
            if not heading:
                continue
        if args.start <= n <= args.end and matches(row, filters, terms):
            if args.fields:
                require(all(k in row for k in args.fields), "missing projected column")
                row = {k: row[k] for k in args.fields}
            yield [n, row]


def page(records, header, args):
    """Page exact JSON rows. Split a single wide row losslessly into JSON text fragments."""
    signature = hashlib.sha256(compact([header, vars(args) | {"cursor": None, "root": None}]).encode()).hexdigest()[:20]
    start = offset = 0
    if args.cursor:
        parts = args.cursor.split(".")
        require(len(parts) == 3 and parts[0] == signature, "stale cursor or changed query")
        start, offset = map(int, parts[1:])
        require(start >= 0 and offset >= 0, "invalid cursor")
    result = {**header, "items": []}
    remaining = args.bytes - len(compact(result).encode()) - 120
    require(remaining >= 64, "increase --bytes for metadata")
    count = 0
    for pos, record in enumerate(records):
        count += 1
        if pos < start or "next" in result:
            continue
        raw = compact(record)
        size = len(raw.encode()) + 1
        if not offset and size <= remaining:
            result["items"].append(record)
            remaining -= size
        elif result["items"]:
            result["next"] = f"{signature}.{pos}.0"
        else:
            require(offset < len(raw), "invalid fragment")
            end = offset
            while end < len(raw):
                cost = len(compact(raw[end]).encode()) - 2
                if cost > remaining:
                    break
                remaining -= cost
                end += 1
            result["fragment"] = raw[offset:end]
            if end < len(raw):
                result["next"] = f"{signature}.{pos}.{end}"
            elif args.cursor:
                offset = 0
                remaining = 0
                # A fragment on its own page. Append a cursor only if another record exists.
                result["next"] = f"{signature}.{pos + 1}.0"
    require(not args.cursor or start < count, "cursor outside range")
    if result.get("next") == f"{signature}.{count}.0":
        del result["next"]
    result["matches"] = count
    require(len(compact(result).encode()) + 1 <= args.bytes, "increase --bytes")
    return result


KINDS = ("evidence", "pages", "models", "table", "panels", "issues")


def audit_one(root, request):
    require(isinstance(request, dict) and request.get("kind") in KINDS, "unknown audit kind")
    require(set(request) <= {"file", "kind", "key", "required"}, "unknown audit option")
    path = local(root, request["file"])
    keys, required = request.get("key", []), request.get("required", [])
    for values in (keys, required):
        require(isinstance(values, list) and all(isinstance(s, str) and s for s in values), "expected field list")
    digest = sha(path)
    result, _ = inspect(path, request["kind"], keys, required)
    require(sha(path) == digest, "input changed during audit")
    return result, digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", help="active child case")
    modes = parser.add_subparsers(dest="mode", required=True)
    view = modes.add_parser("view", help="exact records or text lines")
    view.add_argument("--at", default="", help="JSON pointer to a list or value")
    view.add_argument("--where", action="append", default=[], help="exact field=value (AND)")
    view.add_argument("--find", action="append", default=[], help="literal text in values (OR)")
    view.add_argument("--fields", nargs="+")
    view.add_argument("--start", type=int, default=1)
    view.add_argument("--end", type=int, default=sys.maxsize)
    view.add_argument("--section", help="Markdown heading substring and its subsections")
    view.add_argument("--before", help="compare against a previous text file")
    audit = modes.add_parser("audit", help="scan every record for structural problems")
    audit.add_argument("kind", choices=KINDS)
    audit.add_argument("--key", nargs="+")
    audit.add_argument("--required", nargs="+")
    audit.add_argument("--bad", action="store_true", help="page every flagged row number with reasons")
    batch = modes.add_parser("batch", help="run a JSON array of independent audit specifications")
    for mode in (audit, view, batch):
        mode.add_argument("file")
        mode.add_argument("--cursor")
        mode.add_argument("--bytes", type=int, default=2400, help="UTF-8 bytes, includes metadata")
    args = parser.parse_args(argv)
    require(args.bytes >= 512, "minimum --bytes is 512")
    root = case_root(args.root)
    path = local(root, args.file)
    digest = sha(path)
    header = {"sha256": digest}
    code = 0
    if args.mode == "view":
        require(1 <= args.start <= args.end, "invalid row range")
        before = local(root, args.before) if args.before else None
        if before:
            header["base"] = sha(before)
        result = page(selected(args, path, before), header, args)
        if before:
            require(sha(before) == header["base"], "base changed during read")
    elif args.mode == "audit":
        result, bad = inspect(path, args.kind, args.key or [], args.required or [], collect=args.bad)
        code = 1 if result["faults"] else 0
        if args.bad:
            result = page(bad, {**header, "faults": result["faults"]}, args)
        else:
            require(not args.cursor, "use --bad to page flagged rows")
            result.update(header)
    else:
        jobs = decode(text(path))
        require(isinstance(jobs, list) and jobs, "empty audit plan")
        reports = []
        h = hashlib.sha256()
        for i, job in enumerate(jobs, 1):
            try:
                report, initial = audit_one(root, job)
                h.update(initial.encode())
            except (OSError, ValueError, KeyError, TypeError, csv.Error, IndexError):
                h.update(b"?")
                report = {"faults": {"unreadable_or_invalid": 1}}
            if report["faults"]:
                code = 1
            reports.append([i, report])
        result = page(reports, {**header, "inputs": h.hexdigest(), "flagged_jobs":
                                sum(bool(r["faults"]) for _, r in reports)}, args)
    require(sha(path) == digest, "input changed during read")
    output = compact(result)
    require(len(output.encode()) + 1 <= args.bytes, "increase --bytes for summary")
    print(output)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error, OverflowError,
            RecursionError, RuntimeError) as exc:
        # Do not print private data, machine paths or source rows on failure.
        detail = str(exc) if isinstance(exc, Problem) else type(exc).__name__
        print(compact({"error": detail}), file=sys.stderr)
        sys.exit(2)

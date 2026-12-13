"""Check every quoted ledger row against a registered, case-local PDF extraction."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

from flow import Problem, case_root, compact, decode, local, page, problems, require, rows, sha, text


def load_map(root, name):
    doc = decode(text(local(root, name)))
    records = doc["sources"]
    require(isinstance(records, list), "expected a source list")
    keyed = {}
    for item in records:
        key = item["citation_key"]
        require(isinstance(key, str) and key.strip() and key not in keyed, "missing or duplicate citation key")
        keyed[key] = item
    return keyed


def from_report(root, name):
    path = Path(name)
    if path.is_absolute():
        name = str(path.relative_to(root))
    return local(root, name)


def whitespace(value):
    return " ".join(value.split())


def checked_pages(root, key, inventory, private):
    if key not in inventory or key not in private:
        return "missing_extraction", []
    entry = inventory[key]
    if entry.get("fulltext_status") not in ("extracted", "existing", "extracted_ocr", "existing_ocr_refreshed",
                                            "extracted_low_text"):
        return "review_extraction", []
    try:
        artifact = from_report(root, entry["json_path"])
        source = from_report(root, private[key]["resolved_pdf_path"])
        if source.suffix.lower() != ".pdf":
            return "invalid_source", []
        doc = decode(text(artifact))
        if key != doc["citation_key"] or doc["source_sha256"] != sha(source):
            return "stale_pdf", []
        pages = doc["pages"]
        if not pages or len(pages) != doc["page_count"] or not isinstance(pages, list):
            return "page_count", []
        data = json.dumps(pages, ensure_ascii=False, sort_keys=True).encode()
        if hashlib.sha256(data).hexdigest() != doc["pages_sha256"]:
            return "stale_pages", []
        if any(p["page_index"] != n or not isinstance(p["text"], str) for n, p in enumerate(pages, 1)):
            return "page_order", []
        return "", [whitespace(p["text"]) for p in pages]
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return "unverified_source", []


def check_span(record, pages):
    match = re.fullmatch(r"(?:pp?\.?\s*)?(\d+)(?:\s*[-–—]\s*(\d+))?", str(record.get("page_span", "")).strip(), re.I)
    if not match:
        return "manual_page_label"
    start, end = int(match[1]), int(match[2] or match[1])
    if not 1 <= start <= end <= len(pages):
        return "page_range"
    excerpt = record.get("verbatim_excerpt")
    if not isinstance(excerpt, str) or not excerpt.strip():
        return "manual_paraphrase"
    selected = pages[start - 1:end]
    if not all(selected):
        return "blank_page"
    if whitespace(excerpt) not in " ".join(selected):
        return "quote_not_found"
    return ""


def check(root, ledger):
    registered = load_map(root, "manifests/source_manifest.json")
    private = load_map(root, "manifests/source_manifest.private.json")
    inventory = load_map(root, "outputs/runtime/fulltext_inventory.json")
    grouped = defaultdict(list)
    total = 0
    for total, record in enumerate(rows(ledger), 1):
        key = record.get("citation_key")
        grouped[key if isinstance(key, str) else ""].append((total, record))
    issues = []
    for key, records in grouped.items():
        error, pages = checked_pages(root, key, inventory, private) if key in registered else ("unregistered", [])
        for n, record in records:
            faults = problems(record, "evidence", n, set(), [], [])
            reason = error or check_span(record, pages)
            if reason:
                faults.append(reason)
            if faults:
                issues.append([n, faults])
    counts = Counter(f for _, group in issues for f in group)
    if not total:
        counts["no_records"] += 1
    return ({"rows": total, "sources": len(grouped), "flagged": len(issues), "faults": dict(counts)},
            sorted(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--ledger", default="outputs/evidence/evidence_ledger.jsonl")
    parser.add_argument("--cursor")
    parser.add_argument("--bytes", type=int, default=1600)
    args = parser.parse_args()
    root = case_root(args.root)
    ledger = local(root, args.ledger)
    fingerprint = sha(ledger)
    report, issues = check(root, ledger)
    require(sha(ledger) == fingerprint, "ledger changed during verification")
    # Bind paging to the actual set of findings as well as the ledger.
    digest = hashlib.sha256((fingerprint + compact(issues)).encode()).hexdigest()
    print(compact(page(issues, {**report, "review_id": digest}, args)))
    return 1 if report["faults"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

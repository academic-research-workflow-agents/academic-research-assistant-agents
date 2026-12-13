"""Compare matched local usage ledgers. No transcripts, API calls or cost assumptions."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from flow import Problem, compact, decode, require, text


def load(path):
    entries = {}
    for line in text(path).splitlines():
        if not line.strip():
            continue
        row = decode(line)
        require(isinstance(row, dict), "expected one object per complete task")
        key = tuple(row[k] for k in ("task", "scope", "model"))
        require(all(isinstance(s, str) and s.strip() for s in key) and key not in entries,
                "invalid or duplicate task/scope/model")
        for k in ("input_tokens", "cached_input_tokens", "output_tokens"):
            require(type(row[k]) is int and row[k] >= 0, "invalid token count")
        require(row["cached_input_tokens"] <= row["input_tokens"], "cache is part of input")
        require(row["input_tokens"] + row["output_tokens"] > 0, "missing usage")
        require(row.get("review") in ("pass", "fail", "pending"), "missing independent review status")
        entries[key] = row
    require(entries, "empty ledger")
    return entries


def totals(entries):
    data = {k: sum(r[k] for r in entries.values())
            for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
    data["total"] = data["input_tokens"] + data["output_tokens"]
    data["uncached_input"] = data["input_tokens"] - data["cached_input_tokens"]
    data["uncached_plus_output"] = data["total"] - data["cached_input_tokens"]
    return data


def compare(old, new):
    require(old.keys() == new.keys(), "task, scope or model mismatch")
    a, b = totals(old), totals(new)
    pending = sum(old[k]["review"] != "pass" or new[k]["review"] != "pass" for k in old)
    ratio = a["total"] / b["total"]
    return {"tasks": len(old), "old": a, "new": b,
            "ratio": round(ratio, 4), "max_new_total": a["total"] // 100,
            "tasks_without_both_pass": pending,
            "aggregate_100x_and_reviewed": not pending and a["total"] >= 100 * b["total"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        result = compare(load(args.baseline), load(args.candidate))
        print(compact(result))
        sys.exit(0 if result["aggregate_100x_and_reviewed"] else 1)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

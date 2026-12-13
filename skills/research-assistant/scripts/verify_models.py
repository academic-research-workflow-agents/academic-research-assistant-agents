"""Reconcile planned focus terms with every model row and surface all diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import sys

from flow import Problem, case_root, compact, decode, local, page, problems, require, rows, sha, text


def anchor(key):
    return {"line": key[0], "module": key[2], "model": key[3], "term": key[6]}


def expected(spec):
    lines = (spec.get("analysis_plan") or {}).get("analysis_lines") or spec.get("analysis_lines") or []
    wanted, findings = {}, []
    ordinal = 0
    for line in lines:
        for module in line.get("modules", []):
            for model in module.get("models", []):
                ordinal += 1
                base = (line["line_id"], module["module_type"], module["name"], model["label"],
                        model["estimator"], model["depvar"])
                terms = model.get("focus_terms")
                if not isinstance(terms, list) or not terms:
                    findings.append(["plan", ordinal, ["missing_focus_terms"]])
                    continue
                for term in terms:
                    key = tuple(str(x) for x in (*base, term))
                    if key in wanted:
                        findings.append(["plan", ordinal, ["duplicate_plan_term"], anchor(key)])
                    wanted[key] = ordinal
    if not ordinal:
        findings.append(["plan", 0, ["no_planned_models"]])
    return wanted, findings


def result_rows(path, fields):
    # A quoted multiline cell can span more than one physical CSV line.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        names = reader.fieldnames or []
        require(len(set(names)) == len(names) and set(fields) <= set(names), "invalid result columns")
        previous = reader.reader.line_num
        for row in reader:
            require(None not in row and None not in row.values(), "malformed model row")
            end = reader.reader.line_num
            yield row, [previous + 1, end] if end > previous + 1 else end
            previous = end


def verify(plan, results, quality):
    wanted, findings = expected(decode(text(plan)))
    observed, positions = Counter(), {}
    fields = ("analysis_line", "module_type", "module_name", "model_label", "estimator", "depvar", "focus_term")
    total = 0
    for total, (row, line) in enumerate(result_rows(results, fields), 1):
        key = tuple(row[k] for k in fields)
        observed[key] += 1
        positions[key] = [key[3], line]
        flags = problems(row, "models", total, set(), [], [])
        if key not in wanted:
            flags.append("unmatched_result")
        if observed[key] > 1:
            flags.append("duplicate_result")
        if flags:
            details = {**anchor(key), "csv_line": line, "plan_model": wanted.get(key),
                       **{k: row.get(k) for k in ("ok", "nobs", "coef", "se", "pvalue")}}
            findings.append(["results", total, flags, details])
    planned = list(wanted)
    for index, key in enumerate(planned):
        if not observed[key]:
            neighbors = [positions[planned[i]] for i in (index - 1, index + 1)
                         if 0 <= i < len(planned) and planned[i] in positions]
            findings.append(["plan", wanted[key], ["missing_result"],
                             {**anchor(key), "plan_neighbors_csv": neighbors}])
    checks = 0
    for checks, row in enumerate(rows(quality), 1):
        findings.append(["quality", checks, ["inspect_diagnostic"], row.get("check_name")])
    return {"planned_terms": len(wanted), "rows": total, "diagnostics": checks,
            "faults": dict(Counter(flag for finding in findings for flag in finding[2]))}, findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--plan", default="outputs/specs/task_spec.json")
    parser.add_argument("--results", default="outputs/results/logs/model_results.csv")
    parser.add_argument("--quality", default="outputs/results/logs/quality_checks.csv")
    parser.add_argument("--cursor")
    parser.add_argument("--bytes", type=int, default=1600)
    args = parser.parse_args()
    root = case_root(args.root)
    files = [local(root, name) for name in (args.plan, args.results, args.quality)]
    before = list(map(sha, files))
    summary, findings = verify(*files)
    require(before == list(map(sha, files)), "model artifacts changed during review")
    summary["inputs"] = hashlib.sha256(compact(before).encode()).hexdigest()
    print(compact(page(findings, summary, args)))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError, csv.Error) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

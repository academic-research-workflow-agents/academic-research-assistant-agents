"""Offline after o200k_base is cached. Only synthetic data and tool payloads are measured."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import tiktoken


ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT
SCAN = FRAMEWORK / "Subagent_regress_stata/scripts/scan_data_assets.py"
FLOW = FRAMEWORK / "skills/research-assistant/scripts/flow.py"
RELATIVE = ("results/summaries/asset_scan_summary.json", "specs/asset_scan_summary.json")


def run(*args, env, expected=0):
    result = subprocess.run([sys.executable, "-X", "utf8", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            encoding="utf-8", env=env, timeout=120)
    if result.returncode != expected:
        raise RuntimeError(f"Unexpected exit {result.returncode} ({Path(args[0]).name})")
    return result.stdout


def compare_assets(case, files, columns, legacy_script):
    data = case / "data"
    data.mkdir(parents=True)
    for i in range(files):
        with (data / f"synthetic_{i:03d}.csv").open("w", encoding="utf-8", newline="") as f:
            table = csv.writer(f)
            table.writerow(["firm_id", "year", "cluster", *[f"indicator_{n}" for n in range(columns - 3)]])
            for j in range(8):
                table.writerow([i * 8 + j // 2, 2020 + j % 2, i % 3,
                                *[round((i + 2 * j + k) / (k + 1), 5) for k in range(columns - 3)]])
    outputs = case / "outputs"
    env = {**os.environ, "REGRESSION_CASE_ROOT": str(case), "REGRESSION_OUTPUT_DIR": str(outputs)}
    full = run(legacy_script, env=env) if legacy_script else run(SCAN, "--full", env=env)
    old = [(outputs / name).read_bytes() for name in RELATIVE]
    # Ensure the compact path really creates both reports from scratch.
    outputs.rename(case / "baseline")
    receipt = run(SCAN, env=env)
    if not all((outputs / name).read_bytes() == content for name, content in zip(RELATIVE, old)):
        raise RuntimeError("Output byte mismatch")
    if json.loads(full) != json.loads(old[0]) or json.loads(receipt)["files"] != files:
        raise RuntimeError("Inconsistent scan receipt")
    return full, receipt


def compare_models(case, env):
    models = case / "model_results.csv"
    with models.open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["model_label", "ok", "nobs", "coef", "se", "pvalue"])
        for i in range(1000):
            out.writerow([f"model_{i}", 0 if i == 438 else 1, 1000 + i, 0.23, 0.08, 1.1 if i == 999 else 0.01])
    card = run(FLOW, case, "audit", "models", models.name, env=env, expected=1)
    check = json.loads(card)
    if check["rows"] != 1000 or check["first"] != [[439, ["execution"]], [1000, ["pvalue"]]]:
        raise RuntimeError("Missed a model failure")
    return models.read_text(encoding="utf-8"), card


def compare_ledger(case, env):
    ledger = case / "evidence.jsonl"
    with ledger.open("w", encoding="utf-8") as f:
        for i in range(1000):
            f.write(json.dumps({"citation_key": f"source_{i//10}", "page_span": str(i % 10 + 1),
                                "claim_summary": f"Sample window {1900 + i % 101}.",
                                "confidence": "high" if i != 971 else ""}) + "\n")
    card = run(FLOW, case, "audit", "evidence", ledger.name, env=env, expected=1)
    check = json.loads(card)
    if check["rows"] != 1000 or check["sources"] != 100 or check["first"] != [[972, ["missing_confidence"]]]:
        raise RuntimeError("Missed a ledger failure")
    return ledger.read_text(encoding="utf-8"), card


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-scan", type=Path, help="trusted baseline script with its original sibling modules")
    args = parser.parse_args()
    enc = tiktoken.get_encoding("o200k_base")

    def measure(name, pair, kind):
        old, new = [len(enc.encode(s, disallowed_special=())) for s in pair]
        print(json.dumps(dict(task=name, comparison=kind, old=old, new=new, ratio=round(old / new, 2))))

    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for files, cols in [(1, 5), (12, 40), (48, 80)]:
            values = compare_assets(root / f"n{files}", files, cols, args.legacy_scan)
            measure(f"scan_{files}x{cols}", values, "stdout; identical artifacts")
        measure("models", compare_models(root, os.environ), "whole file vs structural audit")
        measure("evidence", compare_ledger(root, os.environ), "whole file vs structural audit")


if __name__ == "__main__":
    main()

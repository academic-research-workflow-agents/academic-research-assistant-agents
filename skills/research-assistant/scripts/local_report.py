"""Render a complete, deterministic local Markdown report. No network, writes or model calls."""
from __future__ import annotations

import argparse
import csv
import sys

from flow import Problem, case_root, compact, inspect, local, require, sha
import verify_models
import verify_quotes


def cell(value):
    # Treat input as data, including Markdown delimiters and HTML.
    return (str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("|", "&#124;").replace("\n", " ").replace("\r", " ").replace(chr(96), "&#96;"))


def report(title, summary, findings, files):
    lines = [f"# {title}", "", f"共 {len(findings)} 项待核。范围限于下列文件和机械检查。", ""]
    for label, count in summary.items():
        if label != "faults":
            lines.append(f"- {label} {count}")
    for flag, count in sorted(summary.get("faults", {}).items()):
        lines.append(f"- {cell(flag)} {count}")
    if findings:
        lines.extend(["", "| 记录 | 位置 | 待核原因 | 依据 |", "|---|---:|---|---|"])
        for kind, n, flags, *extra in findings:
            note = compact(extra[0]) if extra else ""
            lines.append(f"| {kind} | {n} | {cell(', '.join(flags))} | {chr(96)}{cell(note)}{chr(96)} |")
    lines.extend(["", "## 文件校验", ""])
    lines += [f"- {cell(key)} SHA-256 {value}" for key, value in files.items()]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    commands = parser.add_subparsers(required=True, dest="mode")
    commands.add_parser("models")
    quotes = commands.add_parser("quotes")
    quotes.add_argument("--ledger", default="outputs/evidence/evidence_ledger.jsonl")
    table = commands.add_parser("table")
    table.add_argument("file")
    table.add_argument("--key", nargs="+", required=True)
    table.add_argument("--required", nargs="+")
    args = parser.parse_args()
    root = case_root(args.root)
    if args.mode == "models":
        title = "模型计划与结果核对"
        paths = ["outputs/specs/task_spec.json", "outputs/results/logs/model_results.csv",
                 "outputs/results/logs/quality_checks.csv"]
        note = ("plan 为计划模型序号。results 与 quality 为数据行序号，均从 1 开始。"
                "csv_line 为含表头的文件行号。特殊估计、追加项和诊断须对照执行日志复核。")
    elif args.mode == "quotes":
        title = "账本与原页短引文核对"
        paths = [args.ledger, "manifests/source_manifest.json", "manifests/source_manifest.private.json",
                 "outputs/runtime/fulltext_inventory.json"]
        note = "ledger 为非空记录序号。只核实登记、文件版本和引文定位，仍需复读原页判断语义与证据强度。"
    else:
        title = "数据键与必填项核对"
        paths = [args.file]
        note = "table 为数据记录序号。键按去除首尾空格后的原值比较。重复项从第二次出现开始标记。"
    files = [local(root, p) for p in paths]
    digests = [sha(p) for p in files]
    if args.mode == "models":
        data, flags = verify_models.verify(*files)
    elif args.mode == "quotes":
        data, issues = verify_quotes.check(root, files[0])
        flags = [["ledger", n, codes] for n, codes in issues]
    else:
        data, issues = inspect(files[0], "table", args.key, args.required or [], collect=True)
        data.pop("first", None)
        flags = [["table", n, codes] for n, codes in issues]
    require(digests == [sha(p) for p in files], "inputs changed during verification")
    if not flags and data["faults"]:
        flags.append(["input", "-", list(data["faults"])])
    print(report(title, data, flags, dict(zip(paths, digests))))
    print("\n" + note)
    return 1 if data["faults"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError, RuntimeError, csv.Error) as exc:
        print(compact({"error": str(exc) if isinstance(exc, Problem) else type(exc).__name__}), file=sys.stderr)
        sys.exit(2)

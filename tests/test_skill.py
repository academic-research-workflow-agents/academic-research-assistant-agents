"""Exercise observed CLI behavior with isolated synthetic cases."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT
SCRIPTS = FRAMEWORK / "skills/research-assistant/scripts"


def run(script, *args, expected=0, as_json=True, env=None):
    p = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / script), *map(str, args)],
                       capture_output=True, encoding="utf-8", timeout=60, env=env)
    assert p.returncode == expected, (p.stdout[:500], p.stderr[-500:])
    if expected == 2:
        return p.stderr
    return json.loads(p.stdout) if as_json else p.stdout


def flow(*args, **kwargs):
    return run("flow.py", *args, **kwargs)


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_pages_are_exact_bounded_and_stale_cursors_fail(tmp_path):
    source = tmp_path / "source.json"
    data = [{"page_index": i, "text": ('甲"\\\n🧾' * 80 if i % 5 == 3 else f"row {i}")} for i in range(1, 32)]
    save(source, {"pages": data, "page_count": len(data)})
    cmd = (tmp_path, "view", source.name, "--bytes", "512")
    pieces, fragment, first_cursor = [], "", None
    cursor = []
    for _ in range(120):
        output = flow(*cmd, *cursor, as_json=False)
        assert len(output.encode()) <= 512
        result = json.loads(output)
        assert result["matches"] == len(data)
        if "fragment" in result:
            fragment += result["fragment"]
            try:
                pieces.append(json.loads(fragment))
                fragment = ""
            except json.JSONDecodeError:
                pass
        pieces += result["items"]
        if "next" not in result:
            break
        first_cursor = first_cursor or result["next"]
        cursor = ["--cursor", result["next"]]
    assert pieces == [[i, row] for i, row in enumerate(data, 1)]
    assert not fragment
    assert "stale" in flow(*cmd, "--cursor", first_cursor, "--find", "xx", expected=2)
    save(source, {"pages": data[:-1]})
    assert "stale" in flow(*cmd, "--cursor", first_cursor, expected=2)


def test_all_faults_and_late_model_failures(tmp_path):
    src = tmp_path / "models.csv"
    src.write_text("model_label,ok,nobs,coef,se,pvalue\n" + "m,1,6,0.2,0.1,0.06\n" * 500
                   + "a,0,0,nan,0,1.1\nb,1,5,0.1,0.02,0.95\nz,1,3,inf,0.1,-0.1\n", encoding="utf-8-sig")
    report = flow(tmp_path, "audit", "models", src.name, expected=1)
    assert report["rows"] == 503 and report["flagged"] == 2
    assert report["faults"] == {"execution": 1, "coef": 2, "pvalue": 2, "nobs": 1, "se": 1}
    bad = flow(tmp_path, "audit", "models", src.name, "--bad", expected=1)
    assert [i for i, _ in bad["items"]] == [501, 503]
    assert flow(tmp_path, "view", src.name, "--where", "model_label=b", "--fields", "coef")["items"] == [
        [502, {"coef": "0.1"}]]


def test_selection_includes_conflicts_and_provenance(tmp_path):
    file = tmp_path / "e.jsonl"
    rows = [{"citation_key": k, "page_span": i, "claim_summary": c, "confidence": "high",
             "unused": "omit"} for i, (k, c) in enumerate([("X", "Positive"), ("Y", "Zero"), ("X", "Negative")], 2)]
    file.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    report = flow(tmp_path, "view", file.name, "--find", "positive", "--find", "NEGATIVE", "--where",
                  "citation_key=X", "--fields", "citation_key", "page_span", "claim_summary")
    assert report["matches"] == 2
    assert [r[1]["page_span"] for r in report["items"]] == [2, 4]
    assert "omit" not in json.dumps(report)
    assert flow(tmp_path, "audit", "evidence", file.name)["sources"] == 2


def test_batch_fails_closed_without_dropping_later_tasks(tmp_path):
    (tmp_path / "a.csv").write_text("id,t,x\n1,0,1\n1,0,2\n2,1,\n", encoding="utf-8")
    save(tmp_path / "issues.json", {"status": "warn", "issues": [{"severity": "warning"}]})
    save(tmp_path / "data.json", {"panel_count": 2, "success_count": 1,
                                 "panels": [{"panel_id": "a", "panel_path": "x", "status": "success",
                                             "exception_count": 0}]})
    save(tmp_path / "plan.json", [{"kind": "table", "file": "a.csv", "key": ["id", "t"], "required": ["x"]},
                                  {"kind": "table", "file": "../other.csv"},
                                  {"kind": "issues", "file": "issues.json"},
                                  {"kind": "panels", "file": "data.json"}])
    result = flow(tmp_path, "batch", "plan.json", expected=1)
    assert result["flagged_jobs"] == 4
    failures = [row["faults"] for _, row in result["items"]]
    assert failures == [{"duplicate_key": 1, "missing_x": 1}, {"unreadable_or_invalid": 1},
                        {"review_issue": 1, "report_not_pass": 1}, {"count_mismatch": 1}]


@pytest.mark.parametrize("name,value", [
    ("e.jsonl", '{"x": 1, "x": 2}'), ("e.json", '{"a":NaN}'), ("e.csv", "a,a\n1,2"),
    ("e.csv", "a,b\n0,0,0"), ("e.csv", 'a,b\n"unclosed,2')])
def test_malformed_never_succeeds(tmp_path, name, value):
    (tmp_path / name).write_text(value, encoding="utf-8")
    assert "error" in flow(tmp_path, "audit", "table", name, expected=2)


def test_check_unsafe_and_empty_paths(tmp_path):
    src = tmp_path / "secret.txt"
    src.write_text("do not print", encoding="utf-8")
    case = tmp_path / "case"
    case.mkdir()
    for filename in (str(src), "../secret.txt"):
        assert "do not print" not in flow(case, "view", filename, expected=2)
    (case / "empty.jsonl").touch()
    assert "no_records" in flow(case, "audit", "evidence", "empty.jsonl", expected=1)["faults"]
    assert list(case.iterdir()) == [case / "empty.jsonl"]


def test_handoff_checks_source_and_pin(tmp_path):
    src = tmp_path / "a.md"
    src.write_text("abc", encoding="utf-8")
    save_cmd = ["handoff.py", tmp_path, "save", "stage", "--scope", "range", "--next", "inspect",
                "--watch", "a.md", "--open", "issue"]
    receipt = run(*save_cmd)
    run(*save_cmd, expected=2)
    resume = ["handoff.py", tmp_path, "resume", "stage", "--pin", receipt["pin"]]
    assert run(*resume)["open"] == ["issue"]
    run(*resume[:-1], "bad", expected=2)
    src.write_text("abd", encoding="utf-8")
    result = run(*resume, expected=1)
    assert result["first_stale"] == [1] and "next" not in result
    src.unlink()
    assert run(*resume, expected=1)["stale"] == 1
    run("handoff.py", tmp_path, "resume", "../etc", expected=2)


def test_total_usage_and_independent_quality_gate(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    row = {"task": "data", "scope": "all", "model": "same", "input_tokens": 9500,
           "cached_input_tokens": 9400, "output_tokens": 500, "review": "pass"}
    save(a, row)
    short = dict(row, input_tokens=50, cached_input_tokens=0, output_tokens=50)
    save(b, short)
    result = run("meter.py", a, b)
    assert result["ratio"] == 100 and result["old"]["uncached_plus_output"] == 600
    save(b, dict(short, review="pending"))
    assert not run("meter.py", a, b, expected=1)["aggregate_100x_and_reviewed"]
    save(b, dict(short, output_tokens=51))
    assert run("meter.py", a, b, expected=1)["ratio"] < 100
    for invalid in [dict(short, scope="smaller"), dict(short, cached_input_tokens=500)]:
        save(b, invalid)
        run("meter.py", a, b, expected=2)
    b.write_text((json.dumps(short) + "\n") * 2, encoding="utf-8")
    run("meter.py", a, b, expected=2)


def test_ledger_with_real_extraction_and_replaced_pdf(tmp_path):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    scripts = FRAMEWORK / "Subagent_evidence/scripts"
    source = tmp_path / "item.pdf"
    def pdf(label):
        writer = PdfWriter()
        sheet = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        sheet[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        body = "BT /F1 10 Tf 40 740 Td 16 TL\n"
        body += f"({label} sample selection conditional on a known period.) Tj T*\n" * 12
        stream = DecodedStreamObject()
        stream.set_data((body + "ET").encode())
        sheet[NameObject("/Contents")] = stream
        writer.write(str(source))
    pdf("First")
    save(tmp_path / "manifests/source_manifest.json", {"sources": [{"citation_key": "S1"}]})
    save(tmp_path / "manifests/source_manifest.private.json", {"sources": [
        {"citation_key": "S1", "resolved_pdf_path": str(source)}]})
    extract = [scripts / "ensure_source_corpus.py", "--case-root", tmp_path]
    run(*extract, as_json=False)
    assert "existing: 1" in run(*extract, as_json=False)
    ledger = tmp_path / "items.jsonl"
    record = {"citation_key": "S1", "page_span": "1", "confidence": "high",
              "claim_summary": "conditional", "verbatim_excerpt": "First sample selection"}
    def check(expected=0):
        return run("verify_quotes.py", tmp_path, "--ledger", ledger.name, expected=expected)
    save(ledger, record)
    assert check()["flagged"] == 0
    assert "共 0 项" in run("local_report.py", tmp_path, "quotes", "--ledger", ledger.name, as_json=False)
    pdf("Second")
    assert check(1)["faults"] == {"stale_pdf": 1}
    run(*extract, as_json=False)
    assert check(1)["faults"] == {"quote_not_found": 1}
    data = [dict(record, citation_key="other"), dict(record, page_span="99"),
            dict(record, verbatim_excerpt=""), dict(record, page_span="iv")]
    ledger.write_text("\n".join(map(json.dumps, data)), encoding="utf-8")
    assert check(1)["faults"] == {"unregistered": 1, "page_range": 1,
                                  "manual_paraphrase": 1, "manual_page_label": 1}
    cache = tmp_path / "outputs/runtime/fulltext/S1.pages.json"
    artifact = json.loads(cache.read_text(encoding="utf-8"))
    artifact["pages"][0]["text"] = "corrupted"
    save(cache, artifact)
    save(ledger, record)
    assert check(1)["faults"] == {"stale_pages": 1}
    run(*extract, as_json=False)
    assert check(1)["faults"] == {"quote_not_found": 1}


def test_planned_terms_missing_duplicate_and_diagnostic(tmp_path):
    plan = tmp_path / "outputs/specs/task_spec.json"
    logs = tmp_path / "outputs/results/logs"
    logs.mkdir(parents=True)
    save(plan, {"analysis_plan": {"analysis_lines": [{"line_id": "line", "modules": [
        {"module_type": "baseline", "name": "main", "models": [
            {"label": "m", "estimator": "regress", "depvar": "y", "focus_terms": ["x", "z"]}]}]}]}})
    header = "analysis_line,module_type,module_name,model_label,estimator,depvar,focus_term,ok,nobs,coef,se,pvalue\n"
    line = "line,baseline,main,m,regress,y,{},1,200,1.2,0.1,0.005\n"
    results, quality = logs / "model_results.csv", logs / "quality_checks.csv"
    quality.write_text("check_name,message\n", encoding="utf-8")
    results.write_text(header + line.format("x") + line.format("z"), encoding="utf-8")
    assert run("verify_models.py", tmp_path)["faults"] == {}
    results.write_text(header + line.format("x") * 2 + line.format("other"), encoding="utf-8")
    quality.write_text("check_name,message\nfilter,inspect\n", encoding="utf-8")
    report = run("verify_models.py", tmp_path, expected=1)
    body = run("local_report.py", tmp_path, "models", expected=1, as_json=False)
    assert "共 4 项" in body and "missing_result" in body and "duplicate_result" in body
    assert report["items"][0][3]["csv_line"] == 3
    assert report["items"][2][3]["plan_neighbors_csv"] == [["m", 3]]
    assert report["faults"] == {"missing_result": 1, "duplicate_result": 1, "unmatched_result": 1,
                                "inspect_diagnostic": 1}


def test_overwritten_path_cannot_escape_case(tmp_path):
    root = tmp_path / "case"
    root.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    (other / "secret.txt").write_text("unsupported", encoding="utf-8")
    link = root / "redirect"
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(other), str(link))
    else:
        link.symlink_to(other, target_is_directory=True)
    assert "redirected path" in flow(root, "view", "redirect/secret.txt", expected=2)
    assert (other / "secret.txt").read_text(encoding="utf-8") == "unsupported"


def test_checkpoint_diff_and_pointer(tmp_path):
    (tmp_path / "v1.tex").write_text("a\nb\nc\n", encoding="utf-8")
    (tmp_path / "v2.tex").write_text("a\nB\nc\n", encoding="utf-8")
    delta = flow(tmp_path, "view", "v2.tex", "--before", "v1.tex")
    lines = [r[1]["line"] for r in delta["items"]]
    assert "-b\n" in lines and "+B\n" in lines
    save(tmp_path / "nested.json", {"a/b": [{"c": "value"}]})
    assert flow(tmp_path, "view", "nested.json", "--at", "/a~1b/0/c")["items"] == [[1, {"value": "value"}]]


def test_verified_layout_detects_source_and_output_drift(tmp_path):
    case = tmp_path / "sample" / "layout"
    src = case / "inputs/main.tex"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"Original text\r\n")
    save(case / "manifests/source_manifest.json", {"research_case": "sample", "case_id": "layout",
         "content_mode": "layout_only", "sources": [
            {"id": "s", "path": "inputs/main.tex", "target": "main.tex", "format": "latex"}]})
    converter = FRAMEWORK / "Subagent_format_latex/scripts/convert_sources_to_latex.py"
    run(converter, "--case-root", case, as_json=False)
    assert run("verify_layout.py", case)["flagged"] == 0
    out = case / "outputs/build/formatted/main.tex"
    out.write_bytes(b"modified")
    assert run("verify_layout.py", case, expected=1)["flagged"] == 1
    out.write_bytes(src.read_bytes())
    src.write_bytes(b"updated")
    assert run("verify_layout.py", case, expected=1)["flagged"] == 1
    src.write_bytes(b"")
    run(converter, "--case-root", case, expected=1, as_json=False)

def test_select_markdown_keeps_subsections_and_ignores_fenced_headings(tmp_path):
    guide = tmp_path / "guide.md"
    guide.write_text("# ABC\nFirst\n## Nested\n~~~\n# hidden\n~~~\nEnd\n# DEF\nNext\n", encoding="utf-8")
    result = flow(tmp_path, "view", guide.name, "--section", "abc")
    assert [i for i, _ in result["items"]] == list(range(1, 8))
    assert flow(tmp_path, "view", guide.name, "--section", "hidden")["items"] == []


def test_table_report_contains_every_flagged_row_without_returning_data(tmp_path):
    source = tmp_path / "rows.csv"
    source.write_text("id,key,sensitive\n" + "a,1,private-value\n" * 45, encoding="utf-8")
    body = run("local_report.py", tmp_path, "table", source.name, "--key", "id", "key",
               expected=1, as_json=False)
    assert "共 44 项" in body and "| table | 45 |" in body
    assert "private-value" not in body
    assert hashlib.sha256(source.read_bytes()).hexdigest() in body


def test_invalid_second_source_does_not_replace_first(tmp_path):
    case = tmp_path / "sample" / "layout"
    inputs = case / "inputs"
    inputs.mkdir(parents=True)
    (inputs / "a.tex").write_text("user content", encoding="utf-8")
    (inputs / "b.tex").write_text("   ", encoding="utf-8-sig")
    out = case / "outputs/build/formatted/main.tex"
    out.parent.mkdir(parents=True)
    out.write_text("earlier version", encoding="utf-8")
    save(case / "manifests/source_manifest.json", {"research_case": "sample", "case_id": "layout",
         "content_mode": "layout_only", "sources": [
            {"id": "a", "path": "inputs/a.tex", "target": "main.tex", "format": "latex"},
            {"id": "b", "path": "inputs/b.tex", "target": "second.tex", "format": "latex"}]})
    run(FRAMEWORK / "Subagent_format_latex/scripts/convert_sources_to_latex.py",
        "--case-root", case, expected=1, as_json=False)
    assert out.read_text(encoding="utf-8") == "earlier version"

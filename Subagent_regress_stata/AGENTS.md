# Regression Stata Subagent Guide

## Role
Run and document Stata-based empirical workflows inside case-local directories.

## Boundary
This layer consumes prepared analysis assets. It outputs code, model specifications, numeric results, tables, figures, diagnostics, and run metadata only. It does not create claims, interpretations, findings, or conclusions.

## Case Layout

```text
examples/<research_case>/<child_case>/
```

The shared copy includes only `examples/example_research/example_case/`.

## Privacy
Do not store generated logs, private datasets, archived runs, or local absolute paths in the shared framework package.

## Existing results
For a read-only model reconciliation, run the following from the framework directory with CASE set to the active child case. Keep the entire result and quality tables local.

    python skills/research-assistant/scripts/verify_models.py CASE

The plan index is one-based in model order. Results and diagnostics use one-based data rows, excluding the header. Inspect flagged rows and source logs before explaining any discrepancy. This check does not rerun Stata.

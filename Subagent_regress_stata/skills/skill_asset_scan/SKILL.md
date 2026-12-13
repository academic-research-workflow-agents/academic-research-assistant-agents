---
name: skill_asset_scan
description: Scan regression assets under the stable input root, read manifest entries, inspect direct files, and summarize variable candidates and recommended usage.
---

# skill_asset_scan

Use this skill to:
- scan `data/`
- read `data/data_sources.json`
- summarize direct files, folders, junctions, and manifest entries
- infer id, time, cluster, fixed-effect, and numeric candidates

This skill is reusable. It does not own the user-facing regression workflow.

Run scripts/scan_data_assets.py once with REGRESSION_CASE_ROOT set. The default receipt counts files, folders, manifest entries, empty tables and missing id/time candidates. Both complete local JSON reports are unchanged. Inspect direct_assets and manifest_assets in results/summaries/asset_scan_summary.json under the active output root with a field projection before recommending variables. Only use --full for clients requiring the legacy stdout contract.

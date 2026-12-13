---
name: stata
description: Write, run or diagnose Stata do-files, estimation, graphics and community packages in a regression case.
---

Apply the active case's specification. Inspect the matching section of [guide.md](guide.md) for command examples, batch execution or syntax. Use the Routing Table only to locate the relevant references/ or packages/ file. Read the full method-specific detail when design, assumptions or diagnostics require it.

Before code runs, check these silent failure points.

- Guard numeric comparisons against missing values. Distinguish assignment from equality, quote strings and macros, respect case and sort before by.
- Check key uniqueness and _merge outcomes. Preserve source data around collapse. Use generate for new variables and replace only on intended rows.
- Verify factor notation, weights, sample exclusions, panel identifiers and cluster level. Record the estimator and any failed specification.
- Capture return codes immediately. Save r(), e() or s() before other commands overwrite them. Review the execution log and reconcile requested terms, sample counts and results before reporting.

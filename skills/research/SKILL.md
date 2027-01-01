---
name: research
description: Router for quantitative-research discipline — experiment layout and records, believable backtest and forecast scores, the silent wrong-number traps. NOT for engineering or bot code (use software).
when_to_use: "backtest, build a forecast, new data source, known-at, random forest, walk-forward, holdout, out-of-sample, overfitting, t-stat, Sharpe, proper scoring rule, Brier, QLIKE, baseline, benchmark, HODL, ex-market, round-trip cost, slippage, edge in bp, null result, ablation, results log, run tag, experiment directory, report verdict, HTML report, report page, report project, report online, design system for reports, binned mean plot, quantile bins, bars in a table column, lookahead, unit bug, mark-to-market PnL, tune a parameter, parameter search, grid search, optimize a cutoff, Brent's method, coordinate descent, acceptance file, pre-registration, report root, spool, sign-off, publish a report, project branch, reproducible study, delete a spool tag, resulting model, chart axes, axis label, unit in brackets, periodic financial report, periodic PnL report, report index page, report history, index of dated reports, llms.txt, download the report data, data files for an LLM"
---

# Research — runbook router

Only this file preloads. ALWAYS read exactly ONE matched file below.
Paths are relative to this directory.

| If you need | Read |
|---|---|
| what a score must be reported against and when it may be believed: baselines on the same window, climatology as the floor, the scoring rule per target (Brier, QLIKE, RMSE), unforecastable targets, fit vs score target, holdout, overlap, beta, costs, controls, one knob, ablations, nulls, the scope of a number | `method.md` |
| building a forecast that beats a strong base: whether its target pays, information before tuning, outside data sources and when a row became public, the leak tests, the screen of a source against itself at the wrong time, rare events, random forests, boosted trees and blends, refits, drift, thin live inputs | `forecast.md` |
| tuning a knob: the rules every search method shares (bracket, hard limits, mean-gain steps, one final noise check, edge extension, the search plot) and the methods, one section each (coordinate Newton from a 3-point grid start) | `search.md` |
| how research is organised: strategy vs experiment naming, dated experiment directories on one project branch, what makes a study repeat, the resulting model or report component and its README, the model/strategy seam, the run record, the run log, the leaflet, registering a finding (report page, project branch, cross-check, an entry that stands alone), the plan section of `summary.yml` (no acceptance file), report root vs spool (results vs data, when a spool tag is safe to delete), rounds, the graveyard, the two simulators | `layout.md` |
| the HTML report page: section order, periodic financial report history, the report as its own project run with `uv run`, its per-key preprocessing pool and spool dir, how it gets online, the data files and `llms.txt` a reader hands to an LLM, chart axes and units, the direction of time in a chart, matplotlib, plotly or d3 figures, page colour tokens, figure palettes (Dark2, cividis, RdBu_r), the second cue beside colour, bars or tints in table columns, a binned mean plot | `report.md` |
| silent plausible wrong numbers: reader row-eating, bar labels, unit powers, aliased checks, cache keys and effective windows, degenerate models, selectors, code defaults, constant curves, benchmark code, rounded winners, marked PnL, generated text, replay fixtures, stale records | `traps.md` |
| the review lens for a research run record and report page, which `refine` step 4 reads — NEVER while running a study | `refine.md` |

NEVER duplicate these runbooks into project or language skills — link here instead.

# Reports

This folder holds research reports that inform design and build decisions. Each report is dated and starts with a short summary.

## What's in it

| File | What it is |
| --- | --- |
| [Clause Tracer pipeline architecture.md](Clause%20Tracer%20pipeline%20architecture.md) | The build design: a fixed pipeline of standalone modules that code polices. |
| [Clause Tracer pipeline seams.md](Clause%20Tracer%20pipeline%20seams.md) | The three hand-overs between steps where mistakes slip through, and how to close them. |
| [Clause Tracer v1 design decisions.md](Clause%20Tracer%20v1%20design%20decisions.md) | 11 Nov 2026. A recommendation, a runner-up and the evidence for each open decision: testing, architecture, privacy, the desktop shell, models, product wording and protection. It also corrects the architecture report. |
| [Clause splitting methods across languages.md](Clause%20splitting%20methods%20across%20languages.md) | 20 Nov 2026. Keeps the line-based numbering stack and NUPunkt for English, and says what Arabic and French would need. |
| [Privacy finder design choices.md](Privacy%20finder%20design%20choices.md) | 21 Nov 2026. A verdict, the evidence and the exact plan edit for each of the 17 open questions in the stage 4 plan, with the defects found in the plan text. |
| [Stage 5 reader design choices.md](Stage%205%20reader%20design%20choices.md) | 23 Nov 2026. A verdict, the evidence and the plan changes for questions 1 to 5 of the stage 5 plan: the child process, page rendering, hidden text in later modules, Word list numbers, and Word comments, notes and headers. |
| [Stage 5 reader checks and limits.md](Stage%205%20reader%20checks%20and%20limits.md) | 26 Nov 2026. A verdict, the evidence and the plan changes for questions 6 to 21 of the stage 5 plan: Unicode checks, CI and tools, hidden-text thresholds, hostile-file limits, PDF text layout, PDFium facts, and the Word reader. Builds on the report on questions 1 to 5. |
| [Stage 6 owner question answers.md](Stage%206%20owner%20question%20answers.md) | 3 Dec 2026. A recommendation, the evidence and the main alternative for each of the 28 owner questions of the stage 6 plan, with nine new findings, 22 new questions, the doc disagreements and the checks before starting. Recommendations only. |
| [LLM step client wiring.md](LLM%20step%20client%20wiring.md) | 8 Dec 2026. How DSPy, LangChain, Haystack and others pass the AI client to a step and what they do with no client. Behind the stage 8 wiring rule for AI steps. |
| [Contract panel draft examples.md](Contract%20panel%20draft%20examples.md) | 8 Dec 2026. Sources for the list of clause types, the sentences of a label's panel and the matching words of the stage 8 owner drafts. |
| [Contract message and Re-run wording.md](Contract%20message%20and%20Re-run%20wording.md) | 9 Dec 2026. Practice for the wording of the contract message and of the Re-run action, and what no source covers. |
| [Look alike letter checks.md](Look%20alike%20letter%20checks.md) | 10 Dec 2026. How other projects catch letters that look like Latin letters, set against the rule the app uses, and where that rule misses. |
| [Stage 9 adapter design choices.md](Stage%209%20adapter%20design%20choices.md) | 11 Dec 2026. Findings and a recommendation for each question of the stage 9 plan: prompt caching, failed calls, error replies, the spend cap, the privacy list commands and the owner questions. Recommendations only. |
| [Stage 10 paid test set research.md](Stage%2010%20paid%20test%20set%20research.md) | 13 Dec 2026. How to build and run the paid test set: a recommendation for each open question of the stage 10 planning, and what no source covers. Recommendations only. |
| [Stage 11 writing and report research.md](Stage%2011%20writing%20and%20report%20research.md) | 18 Dec 2026. How to mark AI text in a PDF's metadata, how to draw plain text with ReportLab, how to apply and check a clause rewrite, and a recommendation for each of 16 open questions of the stage 11 plan. Recommendations only. |
| [Stage 12a engine protocol research.md](Stage%2012a%20engine%20protocol%20research.md) | 19 Dec 2026. How other programs run a child engine over standard input and output, what no source covers, and a recommendation for each open question of the stage 12a plan. Recommendations only. |
| [Stage 12c packaging and release research.md](Stage%2012c%20packaging%20and%20release%20research.md) | 25 Dec 2026. What a trial build of the real app showed on Linux and Windows, how other projects package, sign and uninstall, and a recommendation for each of 20 open questions of the stage 12c plan. Recommendations only. |
| [Edits to source documents 2026-11-11.md](Edits%20to%20source%20documents%202026-11-11.md) | The record of every change made to the Constitution, the spec, the earlier reports and the doc guides on 11 Nov 2026, with the reason for each. |

## Rules

- Every new report gets a row in this table.
- When a report drives a decision, link it from the ADR or the spec that records that decision.
- Keep one report per topic.

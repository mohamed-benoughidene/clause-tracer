# Stage 11 writing and report research

18 Dec 2026. Research for the stage 11 plan (`writing` and the rest of `outputs`). It gives a recommended answer, the main alternative and the goal served for each open question. These are recommendations only. The owner decides the ones marked "owner".

Three helpers searched in general terms, with no detail of this project. Their notes are in `research_notes/Stage 11 planning/` (git-ignored). Library facts were also run locally on 18 Dec 2026 (pikepdf 10.18.3, reportlab 5.1.2). A source marked "read" was opened. A source marked "snippet" is a search summary only and is a lead, not a fact.

## Summary

- **The mark.** IPTC `DigitalSourceType` goes in the PDF's XMP as `Iptc4xmpExt:DigitalSourceType`. The namespace must be registered first or pikepdf raises `KeyError`. The IPTC terms were written for images. No source covers text, so the choice is a judgement.
- **A trap in the build order.** ReportLab writes DocInfo but no XMP. With pikepdf's default sync, the title, author and dates in DocInfo are dropped. Copy them into XMP first, or set both.
- **Plain text.** ReportLab `Paragraph` reads XML markup. Every contract string must be escaped. The Vera font that ships with ReportLab covers the letters tried (Ł, é, ø, €, §), and its licence allows bundling.
- **Rewrites.** Two mature tools use `{old, new}` edits that need exactly one exact match. The meaning checks (numbers, references, defined terms, placeholders) are the planner's design. No study measures drift in contract rewrites, and no source gives a retry rate.
- **What no source covers.** One-page contract-review report layouts, annotated full-contract PDFs, unencrypted-save notices, legal-tool accept-edit-discard layouts, and the text of the EU Code of Practice on marks. Layouts rest on the spec and the copy deck, which already fix the words.

## Evidence

| Point | Finding | Source and status |
| --- | --- | --- |
| IPTC terms | `trainedAlgorithmicMedia` (created using generative AI), `compositeWithTrainedAlgorithmicMedia` (edited using generative AI), `compositeSynthetic` (composite including generative AI elements). `humanEdits` and `algorithmicallyEnhanced` have no generative AI and do not fit | [cv.iptc.org digital source type](https://cv.iptc.org/newscodes/digitalsourcetype/), read |
| XMP property | `DigitalSourceType`, namespace `http://iptc.org/std/Iptc4xmpExt/2008-02-29/`, prefix `Iptc4xmpExt` | IPTC Extension schema, read; written and read back locally |
| Reader support | Whether any PDF reader or tool shows this field from a PDF is not verified (ExifTool not installed) | Unknown |
| C2PA | In a PDF the manifest is an embedded file stream, not XMP | C2PA 2.2 appendix A.4.1, read |
| EU Code of Practice | The Commission page was read. The Code's text on text marks was not readable. "Two layers" is from a law-firm summary only | Snippet |
| pikepdf | `open_metadata(set_pikepdf_as_editor=False)` commits XMP and DocInfo together. An unregistered prefix raises `KeyError`. The default sync dropped ReportLab's Title, Author and dates in a local test. `invariant=1` with `deterministic_id=True` gave identical bytes on two runs (one case) | [pikepdf docs](https://pikepdf.readthedocs.io/), Context7; tested |
| ReportLab | `Paragraph` takes XML entities, so `&` must be `&amp;`. TTF fonts register with Unicode. No tagged-PDF or PDF/UA support found in the guide | [ReportLab user guide](https://docs.reportlab.com/reportlab/userguide/), read |
| Fonts | Vera ships in the package, 2003 Bitstream licence: bundling is allowed, the font may not be sold alone, modified fonts may not use the names "Bitstream" or "Vera". DejaVu has the same terms. Noto uses the SIL Open Font Licence (not read in full) | Licence file read; summaries snippet |
| Colour | Colour must not carry meaning alone | [WCAG 1.4.1](https://www.w3.org/WAI/WCAG21/Understanding/use-of-color.html), read |
| Button words | Use verbs, avoid "OK" for a decision | [Apple HIG alerts](https://developer.apple.com/design/human-interface-guidelines/alerts), read |
| Edit format | `{old, new}`, exact match, exactly one match | [Anthropic text editor tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/text-editor-tool) and [Aider edit prompts](https://raw.githubusercontent.com/Aider-AI/aider/main/aider/coders/editblock_prompts.py), read |
| Injection | No tools, closed reply schema, scan the output, re-check before use | [Design patterns paper](https://arxiv.org/abs/2506.08837) and [Willison's summary](https://simonwillison.net/2025/Jun/13/prompt-injection-design-patterns/); no measure for rewrite-only tasks |
| Format failures | Aider's leaderboard: 96% to 100% correct edit format for older models. Another study: 48% of fenced JSON passed after the fence was removed | [Aider leaderboard](https://aider.chat/docs/leaderboards/edit.html), read; [arXiv 2610.33949](https://arxiv.org/abs/2610.33949), read. No retry rate found |
| Command line | clig.dev covers standard output, standard error and exit codes. It says nothing on overwrite rules | [clig.dev](https://clig.dev/), read |

## Answers to the open questions

Numbers match the open-question list in the notes file. "Owner" means the question touches a rule in the plans README, "Who answers a question".

| # | Question | Recommended answer | Main alternative | Goal served | Who |
| --- | --- | --- | --- | --- | --- |
| 1 | One report or two (Spec 4.7) | Build both formats from one `ReportInput`. The summary comes first; the full contract is the second milestone | Summary only in stage 11 | Spec 4.7 as written; stage 12 draws both screens | Owner (spec) |
| 2 | Which command writes the report, when `send` is closed | A new command `report REVIEW_ID --output PATH` for a review in Ready to check or Done, tested over the scripted AI fake. `review --output` is dropped from the docs | Keep the flag on `review` | Two docs disagree with the code: Q-D1 and 15.11 name `review --output`, but `review` stops at the Draft | Owner (two docs disagree) |
| 3 | "Include your notes" | A note already exists as `PositionCheck.note`. The report prints it only when the flag is on, off by default. Marked "written by the user" | Leave notes out | Spec 4.7; ADR 0016 | Owner (privacy) |
| 4 | "Add a clause from the Missing list" | Stage 12. It needs the screen, and the rewrite works without it | Build the writing call in stage 11 | Stage size; build order | Owner (scope) |
| 5 | New shapes and user-state records | `core` gets `Suggestion`, `MessageState` (ticks, tone, text) and `ReportInput`. Two store methods keep the suggestion and the message state, keyed by position id, like `PositionCheck`. Exact fields are written in the plan | One generic user-state blob | System design 3.4 and 5.1; Constitution D1 | Planner |
| 6 | The rewrite call | One call per clause. The reply is a list of `{old, new}` edits, closed schema, `TextSlot.REWRITE`, cap 2000 already in `core`. Code applies each edit when `old` occurs exactly once, else one retry with the reason, else the suggestion is unsure. The model is the default one | One call per affected position | Spec 6.1 step 12; ADR 0004 | Planner (the retry limit is measured later) |
| 7 | Cross-references after a rewrite | Compare the set of reference targets of the clause before and after. A target that is gone or new makes the suggestion unsure with a named reason. It is not refused | Refuse the rewrite | `links` known limit; Spec 5 ("when code can't be sure, unsure") | Owner (behaviour) |
| 8 | New personal data in a rewrite | The command line lists the new items, and the user confirms each one before the re-check. With no confirmation the rewrite is not saved | Save it unsure | Spec 4.6; privacy rule | Owner (privacy) |
| 9 | "Rewrite with AI" for the message | The AI gets the template message and returns one reply. Code checks quotes, numbers, names and the scans of Spec 6.2, then shows both versions. The AI line sits above the message, never inside the copied text | A diff view in the first build | ADR 0011; Spec 4.7 | Owner (words and flow) |
| 10 | PDF mark | Register `Iptc4xmpExt`, then set `DigitalSourceType`. A report that mixes code text and AI wording gets `compositeSynthetic`. A report with no AI text gets no mark. The mark and the visible line are two layers | `compositeWithTrainedAlgorithmicMedia` for every report with AI text | ADR 0016 measure 2. The IPTC terms fit images; the choice for text is a judgement | Owner (legal position, ADR 0016) |
| 11 | Report words | All report words come from the copy deck rows already approved (15 Nov 2026). New words, such as the AI line on page one, are an owner table (Constitution T11) | None | Spec 6.2 Display; T11 | Owner (words) |
| 12 | Paid runs in stage 11 | All tests use fakes. One paid run for rewrites and one for the message rewrite are owner gates, each with its own yes and the spend cap in place | No paid run in stage 11 | Budget $4.75; testing strategy 7.5 | Owner (money) |
| 13 | Wait for stage 10? | Plan now. Do not build the paid gates until stage 10 closes. The free parts do not depend on it | Wait | Owner memory: stage 10 problems come back after stages 11 and 12 | Owner |
| 14 | Re-run keeps suggestions | After a Re-run, each suggestion is re-checked against the new snapshot with the same call as a new rewrite. Its label is for information only | Drop old suggestions | Spec 6.3; stage 8 left this to stage 11 | Planner |
| 15 | Notice for an unencrypted PDF | The command prints the Spec 14 notice on standard error, refuses to overwrite a file unless `--force`, and writes to a temporary file and renames it. Contract text never goes to standard output | Overwrite silently | Spec 8.3; Q-D1; clig.dev (the overwrite rule is a recommendation, not a sourced rule) | Owner (words) |
| 16 | Font | Bundle the Vera files from ReportLab, with their licence file, and check each character of the text against the font. A character the font lacks is drawn as the replacement character and a warning is printed. DejaVu is the fallback if Vera misses real contract letters | Standard fonts with a Latin-1 limit | Spec 6.2 Display; ADR 0007 licence rule | Planner, with the licence page owned by the owner |

## Added by the research

These are new points for the plan, not new owner questions:

- **Metadata order.** A test must read the Title and Author back after the mark is added. The default pikepdf sync drops them.
- **Escaping.** A test passes `<b>`, `&` and `<a href>` through the report and checks they come out as plain characters.
- **Numbers in a rewrite.** The helper proposed rejecting any changed number. The testing strategy says a new number fails only when it is not in the preferred level. The plan follows the testing strategy.
- **Reproducible output.** `invariant=1` and `deterministic_id=True` gave identical bytes in one case. Use that for tests of the PDF bytes. Treat it as a lead until the test runs on both systems.
- **Tagged PDF.** ReportLab has no tagged-PDF support found. Do not promise PDF/UA in stage 11. Record it as a known limit.

## What no source covers

- Contract-review report layouts: a one-page summary and a full annotated contract. The layout rests on Spec 4.7 and ux-copy rows.
- An unencrypted-save notice in a public app, and an accept-edit-discard layout in a legal tool.
- Silent number or term drift in rewrites of contracts, and the miss rate of output scans.
- The retry success rate for edit replies. Measure it on the project's own clauses before setting the retry limit.
- The text of the EU Code of Practice on marks. ADR 0016 keeps its working position. The reply of the AI Act Service Desk is still open.
- Whether any reader shows `DigitalSourceType` from PDF XMP. Run ExifTool on a sample file when it is installed.
- Real users' reading of an AI suggestion as advice.

## Not to use

A blog figure of 22% silent change in rewrites has no named source. It is not used here.

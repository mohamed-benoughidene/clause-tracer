# ADR-0007: Read PDFs with pypdfium2 alone and Word files with one hardened parser

**Status:** Accepted (12 Nov 2026)
**Date:** 2026-11-11
**Deciders:** Project owner

## Context
[Spec 6.1](../spec.md) step 1 reads PDF, Word, text and Markdown, and finds hidden text, comments and tracked changes. Step 2 splits clauses and step 14 builds the report PDF. Spec 8.4 says Word files are read with external links off. [ADR 0001](0001-show-contracts-as-original-pdf-pages.md) shows PDFs as their original pages, so every character needs a page box.

The [pipeline architecture report](../../reports/Clause%20Tracer%20pipeline%20architecture.md) paired pdfplumber for geometry with pypdfium2 for page images. It called pypdfium2-alone "unverified". [The v1 design decisions report](../../reports/Clause%20Tracer%20v1%20design%20decisions.md) checked the PDFium headers on 11 Nov 2026 and found the fields are there. It also found two pdfplumber bugs still open. Runtime dependencies must be MIT, BSD or Apache, and MPL-2.0 needs an explicit decision. Contracts are untrusted input (Spec 8.4).

## Decision
The project owner accepted the following on 12 Nov 2026.

- **PDF.** pypdfium2 as the single engine, through its raw API, for page images, per-character geometry and hidden-text fields.
- **Cross-check.** pdfplumber only in tests, never at runtime.
- **Hidden layers.** pikepdf (MPL-2.0). The owner allowed it on 12 Nov 2026 as a named exception to the MIT, BSD and Apache rule. As a working rule, not legal advice: use pikepdf unmodified as a dependency, and never copy its source files into this repo, because MPL-2.0 puts conditions on changed copies of its own files. Have a lawyer confirm this before a release that ships it.
- **Word.** Read the zip directly and parse every part with one explicit, hardened lxml parser. Reject any DOCTYPE. Cap sizes before reading.
- **Sentences.** NUPunkt, which returns character spans. Quote checks tolerate a missed split.
- **Report PDF.** ReportLab (BSD, pure Python, about 2 MB).
- **Hostile files.** Set limits before parsing, and parse in a resource-limited child process.

## Options Considered

### Option A: pypdfium2 alone, hardened lxml, NUPunkt, ReportLab (chosen)
| Dimension | Assessment |
|-----------|------------|
| Complexity | Med: the raw PDFium API is low-level |
| Cost | pypdfium2 wheels are 3.6 to 4.5 MB on PyPI |
| Scalability | Single user, not a scale question |
| Team familiarity | Med: raw C-style calls wrapped in Python |

**Pros:** one coordinate system, so no join between two libraries. PDFium exposes per-character box, font size, fill colour with alpha, render mode (through the text object), and generated, hyphen and Unicode-error flags ([fpdf_text.h](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_text.h), [fpdf_edit.h](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_edit.h)).
**Cons:** the raw API is harder to read than pdfplumber's. Reading order on two-column contracts is not benchmarked.

### Option B: pdfplumber plus pypdfium2 at runtime
| Dimension | Assessment |
|-----------|------------|
| Complexity | Med to High: one pure coordinate function joins two libraries |
| Cost | Two PDF packages in the bundle |
| Scalability | pdfplumber is slow (about 1.6 s for 15 pages in the earlier report) |
| Team familiarity | High: pdfplumber's API is friendly |

**Pros:** pdfplumber's colour and font fields are well known.
**Cons:** `dedupe_chars` is still quadratic ([issue #1419](https://github.com/jsvine/pdfplumber/issues/1419) is open, and 0.11.10 of 15 Jun 2026 predates it). Characters can vanish through a pdfminer.six bug ([issue #1415](https://github.com/jsvine/pdfplumber/issues/1415)). The earlier report wrongly said #1419 was fixed.

### Option C: python-docx or docx2python for Word
| Dimension | Assessment |
|-----------|------------|
| Complexity | Low to start |
| Cost | One package |
| Scalability | Single user, not a scale question |
| Team familiarity | High |

**Pros:** quick to start.
**Cons:** python-docx is for creating and editing. It has no list-number rendering, an issue open since 2018 ([python-docx #590](https://github.com/python-openxml/python-docx/issues/590)), and no tracked-change handling. docx2python returns nested string lists.

### Option D: Typst through typst-py for the report
| Dimension | Assessment |
|-----------|------------|
| Complexity | Low: a restylable template |
| Cost | 30 to 37 MB |
| Scalability | Single user, not a scale question |
| Team familiarity | Med |

**Pros:** tagged, accessible PDFs. It wins if accessibility becomes a requirement.
**Cons:** much larger than ReportLab. The Typst compiler licence was not checked.

pySBD (last release 2021), syntok (2022) and spaCy's sentence splitter (ids tied to a model version) lost to NUPunkt. PyMuPDF is AGPL and fails the licence rule.

## Trade-off Analysis
The PDFium field list is verified against the headers. The single-engine choice is judgement. NUPunkt's current README gives 0.90 to 0.902 precision and 0.782 F1 on legal data ([nupunkt](https://github.com/alea-institute/nupunkt)). Recall is the weaker side, so about one boundary in five may be missed or wrong on hard text. That replaces the earlier report's "91.1%". Sentence ids must therefore tolerate a missed split. The earlier report's "8.8 MB" for pypdfium2 may be an installed size; that is unverified.

Hostile-file limits are judgement on verified library facts. Python's `zipfile` does not enforce member count, size or ratio limits ([zipfile docs](https://docs.python.org/3/library/zipfile.html)). Declared sizes are attacker-controlled, so the real read is capped too. The lxml parser uses `resolve_entities=False`, `no_network=True`, `load_dtd=False` and `huge_tree` off. The report judges `defusedxml` too stale (last release 2021). Its claim that the lxml wrapper is deprecated is from memory.

Gaps carried over: not verified that the bundled PDFium build includes every function; whether PDFium exposes optional-content visibility is unchecked; docx2python numbering and tracked-change support are unverified; ReportLab PDF/UA support is unchecked; no independent contract benchmark for NUPunkt exists.

## Consequences
- Easier: one coordinate system removes the most common source of highlight bugs.
- Easier: the child-process parse is also the production design, so hostile-file tests exercise real code.
- Harder: the Word reader rebuilds list numbers and resolves hidden runs itself.
- Revisit if the golden set shows poor reading order on two-column PDFs, or if accessibility becomes a requirement (then Typst).

## Action Items
1. [ ] Check that the pypdfium2 build pinned in `uv.lock` exposes every needed PDFium function, including optional-content visibility.
2. [x] Decide on pikepdf (MPL-2.0) or pypdf for hidden layers: pikepdf allowed, 12 Nov 2026. Add it to the licence check's allow-list by name, not MPL in general.
3. [ ] Set the limits (member count, expanded size, ratio, page count, time, memory) and test each one. Values are `[Assumption]` until measured.
4. [ ] Add the pdfplumber cross-check as a test-only dependency.
5. [x] Add the hidden-layer licence decision to Spec 13 (done 12 Nov 2026).
6. [x] Update `src/clause_tracer/ingest/README.md` when `ingest` is built: done for text, Markdown and pasted text in stage 2 (20 Nov 2026). Word and PDF add to it in stage 5.

## Amendment (12 Nov 2026): PDFium checked, and what bundling pikepdf needs

- **The bundled PDFium has every needed function.** On 12 Nov 2026 a test on Debian 13 built a PDF with normal, white, 1-point and invisible text, and read each character back through `pypdfium2` 5.15.2 (PDFium 159.0.8149). Fill colour, font size, render mode (3 for invisible text), character boxes and the generated, hyphen and Unicode-error flags all returned the right values. This closes action item 1 for Linux. Windows must be confirmed in CI.
- **What MPL-2.0 asks for an unmodified pikepdf.** From the licence text and Mozilla's FAQ, not legal advice: ship pikepdf unchanged with its own licence files; include the MPL-2.0 text; say where the source of that exact version can be found; and keep the notices of the libraries its wheels bundle (qpdf, libjpeg-turbo, and OpenSSL and zlib on Windows). Section 3.3 of the licence allows a larger work "under terms of Your choice". So the app needs a third-party licences page, and the installer needs a licences folder. One question stays for a lawyer: whether the project's own licence could be read as limiting anyone's rights in the MPL files.
- **NUPunkt misses sentence breaks.** Its own benchmark gives precision 0.90 but recall 0.69 on legal text. The design already tolerates this: a quote is checked inside the sentences the AI cites, and a missed break only makes a sentence longer.

## Amendment (13 Nov 2026): the PDFium functions are present on Windows

The check from 12 Nov was run on GitHub's Windows Server 2025 and 2022 runners with `pypdfium2` 5.15.2 (PDFium 159.0.8149.0). All nine functions the hidden-text checks need are present, and a test PDF gave the same readings as on Linux: white text, 1-point text and invisible-render-mode text were each told apart from normal text. This closes the last open check on the bundled PDFium build.

## Amendment (13 Nov 2026): the licence working position is accepted

[ADR 0016](0016-legal-positions-without-a-lawyer.md) was accepted on 13 Nov 2026. It sets the working position on the MPL-2.0 question above: ship `pikepdf` and PyGObject unchanged, a build test checks this, and the third-party licences page carries each one's version, licence text and a source link (Spec 8.4).

## Amendment (14 Nov 2026): Remix Icon, a licence outside the rule

The owner asked for icons from [Remix Icon](https://remixicon.com) on 14 Nov 2026. The owner accepted the licence exception below on 15 Nov 2026. The prototype's sprite, `prototype/icons.js`, now holds 45 Remix Icon 4.9.1 line icons (three more, `home`, `sidebar-fold` and `sidebar-unfold`, were added on 15 Nov 2026 for the window tabs and the folding sidebar). The app will bundle the same files. Four more icons (`approx`, `ring-dashed`, `thread` and `help`) are hand-drawn and belong to this project ([design-system section 4](../design-system.md#4-icons)).

- **The rule does not cover it.** The Remix Icon License v1.0 (January 2026) is not MIT, BSD or Apache. So the icon files would be a third named exception to the licence rule, after `pikepdf` and PyGObject. The owner has not yet confirmed it. They are image assets, not a runtime dependency, so the licence check on the dependency group does not see them.
- **A plain reading of the text, not legal advice** ([the licence](../../prototype/LICENSE-remixicon.txt)). It allows the icons in personal, commercial and client projects, and inside a software product, when they are functional or decorative parts and not the product's main value (sections 2.1 and 2.3). It allows changing them (2.2). It asks for no attribution (2.4). It forbids selling or sharing them as a stand-alone product or icon pack (3.1), using them to make a competing icon library (3.2), and using any icon, changed or not, as a logo or brand mark (3.3). Section 9 allows them inside a project under a permissive licence, with the icons still under their own licence.
- **What follows.** Keep the licence file beside the icons. Never offer the sprite as a download or a pack. Never use one as the logo or the app icon: the butterfly is the mark ([ADR 0003](0003-walk-away-takes-the-brand-red.md)). List the icons on the third-party licences page ([ux-copy 4.18](../ux-copy.md#418-third-party-licences-licenceshtml-not-built-yet)). If a Remix path is changed, the changed file stays under the Remix licence.
- **Still a reading, not a settled answer.** Like the `pikepdf` position, it should be confirmed by a lawyer before a release that ships the icons.

## Amendment (26 Nov 2026): hostile-file limits and fixture tools

The owner accepted these answers on 26 Nov 2026 (stage 5 plan, questions 7, 9 and 11; evidence in [the stage 5 reader checks and limits report](../../reports/Stage%205%20reader%20checks%20and%20limits.md)). Action item 3 is still open until the limits are measured.

- **The compression ratio is not a check.** A legitimate Word file with an image gave 208 to 1, and a repetitive table gave 157 to 1, so a 100 to 1 rule rejects real files. The checks before parsing are the member count (counted from the end record), the declared and real expanded size, the size of each XML part, and the page count. System design 8.4 says the same.
- **Time follows characters, not pages.** The reader stops at 50,000 words. A soft per-page budget in the child works inside the 60-second kill, which stays as the backstop. A page cap does not protect the time limit.
- **Fixture tools.** ReportLab (with `invariant=1`) and `pikepdf` are dev dependencies that write test PDFs, and Pillow is a direct dev dependency for the saved pictures. The licence rule covers the runtime group only, so these do not need a named exception. `pikepdf` stays an unchanged runtime dependency as above.
- **Measured on Linux only.** Nothing was run on Windows or Python 3.12, and no real contract was measured. The stage 5 plan repeats the timing before the limits are fixed.

## Amendment (26 Nov 2026): two more named licence exceptions

The owner accepted these on 26 Nov 2026 (stage 5 plan, proposal P7). Two permissive libraries that the runtime group already installs do not match the words "MIT, BSD and Apache", so the licence check names them.

- **`pillow` (MIT-CMU)**, installed by `pikepdf`. **`typing-extensions` (PSF-2.0)**, installed by `pydantic`, and shipped today.
- **A plain reading of the text, not legal advice.** Both licences allow commercial use and ask only that the copyright notice and licence text travel with copies. The third-party licences page lists them with the others.
- **What follows.** `scripts/check_licences.py` allows each name only while its licence text stays the one named here. A changed licence fails the check.
- **Still a reading, not a settled answer.** Like the `pikepdf` position, a lawyer should confirm it before a release.

## Amendment (26 Nov 2026): how the licence check reads a compound licence

The owner accepted this on 26 Nov 2026, after the review of stage 5 milestone 1. The first check passed a text when any one piece was allowed, so `MIT AND GPL-3.0-only` passed.

- **The reading.** For `OR`, one allowed choice is enough. For `AND`, commas and semicolons, every piece must be allowed. A text with brackets is refused.
- **`pypdfium2` is a named exception.** Its licence text is `BSD-3-Clause, Apache-2.0, dependency licenses`. The check allows it only while the text stays exactly that.
- **What the check cannot see.** "dependency licenses" stands for the third-party code inside the PDFium binary. The check does not read those licences. Their notices still have to be on the third-party licences page.

## Amendment (27 Nov 2026): a DOCTYPE is refused before lxml reads the part

The owner accepted this on 27 Nov 2026, while stage 5 milestone 2 was built. It adds to the parser settings named in the trade-off analysis.

- **The settings are not enough.** With `resolve_entities=False`, `no_network=True`, `load_dtd=False` and `huge_tree` off, `lxml` 6.1.3 (libxml2 2.14.6) on Linux still opened a local file that a DOCTYPE named, as a parameter entity or as the external subset. A refusal after the parse comes too late.
- **The check.** Before `lxml` gets a part, the standard library's `expat` reads it up to the first element. A DOCTYPE is refused there. An encoding label other than UTF-8 or UTF-16 is refused as unreadable: the Word package standard allows only those two (ECMA-376 Part 2, XML usage). The refusal after the parse stays as a second guard. This adds no dependency.
- **Not tested.** Windows, where a file path can name another computer, and tricks beyond the hostile parts that were tried.

## Amendment (28 Nov 2026): the code checks the depth and size limits of an XML part

The owner accepted this on 28 Nov 2026, while stage 5 milestone 2 was built. It changes one point of the 27 Nov amendment: the `expat` check now reads the whole part, not only up to the first element.

- **The cause.** `lxml` 6.1.3 uses libxml2 2.14.6 in its Linux wheel and 2.11.9 in its Windows wheel. In the Windows job, a part with 257 nested elements and a part with an 11 MiB text node both parsed. Linux refuses both.
- **The check.** The `expat` check refuses a part as unreadable when elements nest deeper than 256, or when more than 9,000,000 UTF-8 bytes are in one run of text, one comment, one processing instruction, or the attributes of one tag. This adds no dependency.
- **Why 9,000,000.** On Linux, `lxml` refuses a CDATA section over 9,999,986 bytes, an attribute value over 9,999,991 and a processing instruction over 9,999,993, while it takes 10,000,000 bytes of plain text. A limit well below these means that the product's check decides first.
- **Cost.** On a 31 MiB part on Linux, the check took about 3 seconds for ordinary paragraphs and about 6 seconds for the heaviest case tried.
- **Still decided by lxml.** The length of a name, a start tag whose markup takes it over lxml's limit while its attributes stay under ours, and any other libxml2 limit. These may differ between systems, and no test of the Windows job covers them.
- **Not proven yet.** On Linux, lxml's limits were switched off (`huge_tree`) to stand in for the Windows library, and the new check refused the test parts. Only the Windows job proves it on Windows. The check was compared with `lxml` alone only on the parts of the repo's test builders, not on files saved by Word or LibreOffice.

## Amendment (28 Nov 2026): only stored and deflated members, and a second member count

The owner accepted this on 28 Nov 2026. It adds to the zip checks and comes from a review of stage 5 milestone 2.

- **Compression.** A package with a member that is neither stored nor deflated is refused. These are the two methods that Word writes. For bzip2, one read step of Python is not bounded by the declared size: a file of 591 bytes, whose part declared 100 bytes, took about 800 MiB of memory before it was refused (measured on Linux, Python 3.13).
- **Member count.** The count in the end record is written by the file's author and can be false: a package with 20,002 members whose record said 3 passed. The members are now counted again after the open. The early check of the record stays.

## Amendment (1 Dec 2026): the action items at the end of stage 5

The owner accepted this on 1 Dec 2026. It records what stage 5 did. The owner ticks the boxes above.

- **Item 1, the PDFium functions.** The checks of 12 and 13 Nov are now also a lasting test, `ingest/tests/test_pdfium_functions.py` (26 Nov 2026), which runs on Linux and Windows.
- **Item 2, the licence check.** `scripts/check_licences.py` allows `pikepdf` by name (26 Nov 2026).
- **Item 3, the limits.** The limits are set and tested: with the child process (stage 5 milestone 2, 28 Nov 2026), then 400,000 characters for a PDF (28 Nov 2026) and 50,000 hidden items for any file (29 Nov 2026). The compression ratio is not a check (26 Nov amendment). The values are still `[Assumption]`. They were measured on Linux with invented files, apart from the reads of public real contracts that the stage 5 plan records. On Windows, no test shows that a file ends with the reason `memory`.
- **Item 4, the cross-check.** `pdfplumber` is a test-only dependency, used by `ingest/tests/test_pdf_crosscheck.py` (28 Nov 2026).
- **Item 6, the `ingest` README.** It now covers Word and PDF.

## Amendment (18 Dec 2026): ReportLab becomes a runtime package

Decided in the [stage 11 plan](../plans/stage-11-writing-and-report.md) (open question 8), under the owner's rule of 18 Dec 2026. The report is built at run time, so ReportLab moves from the dev group to the runtime dependencies. Its licence is BSD, but the package states it in free text, so `scripts/check_licences.py` names it as an exception. The report uses DejaVu Sans, vendored in `outputs/fonts/` with its licence text and a checksum list; the font licence (Bitstream Vera) ships in `outputs/fonts/LICENSE.txt`, and the third-party licences page of stage 12 lists it. ReportLab's open-source version writes no tagged PDF, so the report makes no PDF/UA promise.

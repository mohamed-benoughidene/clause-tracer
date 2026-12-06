# Stage 7 answers keep Presidio, change five rules

The plan's recommendations mostly stand. Of the 14 open questions, 8 stay as written (1, 2, 4, 6, 8, 9, 13, 14), 5 stay in structure but need new wording or settings (3, 5, 7, 11, 12), and one (10) stays with no outside check. Five design changes need the owner's approval. First, make every ORG setting explicit, because Presidio's own YAML file ignores ORG and its Python default does not. Second, treat seed 7 as development data, because the plan already ran it against the finders. Third, change the window break rule and fix the memory figure. Fourth, load the model with NER only, which is a speed gain with real limits. Fifth, state the planted-set claim as "no miss seen, with a bound", not "every". The notes hold no outside evidence for questions 1, 2, 8, 9, 10 and 14, so those answers rest on the plan's own reasoning. Everything marked "measured" below was run on the owner's PC on 6 Dec 2026 or read from a named source. Everything marked "inferred" is reasoning, not a result.

How to read the tags. **Measured** means a run I can name. **Stated** means a source says it. **Vendor** means a firm that sells a rival product says it. **Self-reported** means the model's authors say it. **Inferred** means reasoning from the above.

## Summary of answers

| Q | Verdict | Owner must approve | Where the wording goes |
| --- | --- | --- | --- |
| 1 | Keep | Yes (the port is an accepted shape) | System design 3.4, `core/README.md` |
| 2 | Keep | Yes (licence list) | Testing strategy section 8 |
| 3 | Keep the mapping, change the settings | Yes | Spec 4.2, S7-M2-T3, S7-M3-T1 |
| 4 | Keep, add the build order | Low risk | S7-M3-T1 |
| 5 | Keep size and overlap, change break rule and memory text | Yes | S7-M2-T4 |
| 6 | Keep, fix the numbers, add one test | No | S7-M3-T2 |
| 7 | Change | Yes | S7-M5-T2, T3, ADR 0008 item 2 |
| 8 | Keep (no outside research) | No | `cli/README.md`, plan section 9 |
| 9 | Keep (no outside research) | No | `cli/README.md` |
| 10 | Keep (no outside research) | Owner may reword | `ux-copy.md` 4.19 |
| 11 | Keep, add wording | Yes (it ticks a Spec 13 item) | S7-M5-T7, Spec 13 |
| 12 | Keep structure, change the claim | Yes | Spec 11, system design 15.7, S7-M5-T4 to T6 |
| 13 | Keep | Owner's legal view | Stage 12 licences page |
| 14 | Keep (no outside research) | Yes (the owner owns the list) | `test_written_by.py` |

## Design changes the owner must approve

### Change A: set every ORG and place label by name (question 3)

**Owner approval needed.** The plan keeps `PERSON` to person and `ORG` to company. That stays. The change is in how the engine is built. Presidio has two different defaults. The Python class `NerModelConfiguration` ignores no label and maps 19 names. The shipped `conf/spacy.yaml` file ignores `ORG`, `ORGANIZATION` and eleven other labels, and adds `FAC` to the mapping ([Presidio spacy.yaml, read on main](https://raw.githubusercontent.com/microsoft/presidio/main/presidio-analyzer/presidio_analyzer/conf/spacy.yaml); [ner_model_configuration.py, read on main](https://raw.githubusercontent.com/microsoft/presidio/main/presidio-analyzer/presidio_analyzer/nlp_engine/ner_model_configuration.py)). A maintainer said ORG is ignored by default because of "the high number of false positives" with the default model ([Presidio issue 1463](https://github.com/microsoft/presidio/issues/1463)). So the plan goes against Presidio's own advice, and the plan must say so.

The plan's `build_analyzer` (S7-M3-T1) sets `labels_to_ignore=[]` and maps only two labels. In the engine, an unmapped label is kept and a warning is logged, and `SpacyRecognizer` then drops it because it is not in `supported_entities` (stated, read on main). That works, but it relies on one layer and logs a warning for every place name. The change gives three layers: list the other labels in `labels_to_ignore`, keep `supported_entities`, and pass `entities=["PERSON", "ORGANIZATION"]` to `analyze`. The test `test_the_ner_ignores_nothing_it_maps` must then assert the full ignore list. Its name and its expected value change, so the owner approves the new expected value (Constitution T11).

Do not add an ORG filter in stage 7. The first reason is that stage 4 already protects defined terms: a defined term stays readable unless it is a party name, and an NER match does not remove a defined term from the allow-list (`privacy` README, "The allow-list and question 11"). So "the Supplier", when the contract defines it, is safe. The second reason is that the detector returns spans only and cannot import `links`. The third reason is that a filter which un-hides text works against fail closed (Spec 5: never guess). The cost that remains is real but unmeasured: undefined role words, court names, regulators and statute titles may be hidden. No source tested `en_core_web_md` on "England and Wales", "High Court" or "Companies Act". So measure first. Add a small control set to the planted set (question 7) and report the share that is masked. The owner decides on a filter after the number is in.

### Change B: load the model with NER only, if speed on weak laptops matters (question 5 and S7-M3-T1)

**Owner approval needed. This is the lowest-value change, and declining it costs little.** Measured on the owner's PC (4 cores, spaCy 3.8.7, Python 3.13, one repeated 270-character paragraph, one run each, other apps open): the full pipeline ran at about 6,000 to 6,600 words per second and NER-only (`enable=["tok2vec","ner"]`) at 10,000 to 11,700. That is 1.6 to 1.9 times faster. 100,000 characters took 3.2 s full and 1.6 s NER-only. Both found the same number of entities on that text. Memory did not fall: NER-only saved about 1 percent (note file `windowing_memory_speed.md`, sections 1 and 3). So the gain is seconds, not memory.

The limits are these. The text was synthetic and repeated. The spaCy version was 3.8.7, not the pinned 3.8.18. Presidio was not installed, so nobody tested whether an empty `lemma_` breaks anything inside Presidio. Presidio's `SpacyNlpEngine` calls `spacy.load(model_name)` with no `disable` option and takes a model name, not a loaded model (stated, read on main), so the change needs a small subclass or a change after `load()`. That couples the adapter to a Presidio internal. If the owner approves, three things follow: a test that NER-only spans equal full-pipeline spans on the Spec 14.5 sample, a test that no error comes from the empty `lemma_`, and a move of `IDENTITY` from `config 1` to `config 2` (inferred: the engine setup changed). My position: approve it only if the CI speed test misses its ceiling. At 60,000 characters the full pipeline needs about 2 s on the owner's PC (derived from the figures above). The simpler pinned engine has value too.

### Change C: the break rule, the merge rule and the memory sentence (question 5)

**Owner approval needed.** The size and overlap stay: 20,000 and 1,000. The plan's text for the memory figure is wrong in two ways, and both need a fix. "The spaCy documentation says about 1 GB" is not in the documentation. The words come from spaCy's error E088 ([spaCy errors.py](https://raw.githubusercontent.com/explosion/spaCy/v3.8.x/spacy/errors.py)), and a spaCy maintainer called it a rough rule "for spacy v2" ([spaCy discussion 6497](https://github.com/explosion/spaCy/discussions/6497)). Measured on spaCy 3.8.7 `md`: about 65 MB extra at 20,000 characters, 365 MB at 100,000 and 1.37 GB at 400,000, on a base of about 349 MB. That is about 0.35 GB per 100,000 characters, a third of the old figure. The plan's 200 MB per window stays valid as a safe upper bound. A 400,000-character text in one call needs about 1.4 GB more than the model, so windows are still right.

The protection against a split name does not come from where the window breaks. It comes from the overlap and the merge. The planner makes the next window start at least 1,000 characters before the previous end (S7-M2-T4, `plan_windows`). So any name shorter than 1,000 characters lies whole inside at least one window (inferred, by arithmetic on that rule). A break after any white space can leave a fragment in the earlier window, such as "Alder" from "Alder Holdings Limited", but the next window holds the whole name and the merge joins overlapping spans of one entity. Keep the merge as the plan writes it, a union of same-entity spans that share a character. This is safer for hiding than the "keep the longest" rule the notes suggest, and `privacy` already decides between spans of different entities.

The small change is the break order. `PiiDetector.find` takes only a text string (`core/ports.py`), so the planner cannot use the clause ids from `ingest`. It can use characters only. Propose this order, all within the last 1,000 characters of a window: a blank line, then a line break, then a sentence end, then white space, then a hard cut. PDF text breaks company names across lines, so a blank line is a safer cut than any space (inferred). No source measured the accuracy cost of cuts at window edges. The tests `test_breaks_at_white_space` and `test_windows_cover_and_overlap` in S7-M2-T4 hold expected values that change, so the owner approves the rule before the planner rewrites them.

### Change D: seed 7 becomes development data (questions 7 and 12)

**Owner approval needed.** S7-M5-T3 says that the finders were run on seed 7 with Faker 40.69.0 on 6 Dec 2026: all 200 cued cases hidden, and 98 of 100 uncued cases left a word readable. A set that was run against an engine and then used to adjust it counts as development data. That is the rule in a 2026 single-author benchmark, which also notes the author had a commercial interest ([Besk Tech preprint, arXiv 2610.34012, section 3.4](https://www.alphaxiv.org/abs/2610.34012)). The preprint is not a standard. It is a working model.

So a green cued test on seed 7 is a regression check. It does not carry the promise. The pass that carries the promise needs a set made after the finders are frozen. Two ways: a fresh seed on the same templates, or new templates written after the freeze. The first is cheap but weak, because the author of the cue list also wrote the templates, and a new seed tests Faker's values, not the cues. The second is stronger and costs a few templates. My position: do both, and say plainly in the plan that seed 7 is the regression set. Record the finders' commit hash and the set's hash before the real-model run.

### Change E: state the claim with its bound (question 12)

**Owner approval needed.** "Catch every planted name, company and address" in Spec 11 and system design 15.7 reads as a promise. Zero misses in 200 cued cases gives a 95 percent Wilson lower bound on the hit rate of 98.1 percent, and a one-sided upper bound on the miss rate of 1.49 percent (computed by the note's author; standard formulas). With 300 cued cases the figures are 98.7 and 0.99 percent. Per kind the bound is weaker: 50 cued person cases give a miss bound of 5.8 percent. The wording to record is in question 12.

### Smaller approvals

**Thresholds are expected answers (Constitution T11).** The notes propose 15 s for 60,000 characters, 60 s for 400,000, and 1 GB peak memory for the 400,000-character run. Measured on the owner's PC, 60,000 characters take about 1 s with NER only, so 15 s is a loose ceiling. These are proposals. The owner sets them.

**A paired switch rule for ADR 0008 (proposal, not a stage 7 task).** ADR 0008 says to switch model only if the gain's confidence interval excludes zero. With about 100 uncued cases that is weak. A paired exact sign test on cases where the two models differ is far more sensitive. Computed: 5 wins and 0 losses give one-sided p = 0.031; 10 wins and 2 losses give 0.019. The plan says this stage does not compare models, so record the proposal in ADR 0008 only.

## The model and the recognisers (questions 3, 4 and 13 in context)

### What the model can and cannot do

`en_core_web_md` 3.8.0 has no address label. Its labels include `PERSON`, `ORG`, `GPE`, `LOC` and `FAC`. Measured by its makers on OntoNotes 5 (news, web and blogs, not contracts): PERSON recall 0.919 and ORG recall 0.832. FAC recall is 0.323 ([md metadata](https://raw.githubusercontent.com/explosion/spacy-models/master/meta/en_core_web_md-3.8.0.json)). Contract ORG recall is likely lower, because the model never saw contract drafting (inferred). The model is 31.9 MB and MIT-licensed.

The one benchmark that measured both rules and models on addresses is a vendor benchmark (code "on request", synthetic text, ten locales). It shows address recall of 97.65 percent for rules and 80.63 percent for a GLiNER model ([getshadow.dev/benchmarks](https://getshadow.dev/benchmarks/)). That supports the design: code finds addresses, the model is a net. The same page gives 9.59 percent address recall and 23.26 percent ORG recall for a Presidio setup whose configuration it does not state. Do not read that as the ceiling of `md`. The Text Anonymization Benchmark (court judgments, not contracts) shows the same trade for Presidio 2.2.23: turning ORG on raised token recall from 0.707 to 0.782 and cut precision from 0.761 to 0.542 ([TAB paper](https://arxiv.org/abs/2202.00443)). That is the cost the owner accepts with Change A.

### The registry order and the network guard

An empty registry is a trap. If the registry passed to `AnalyzerEngine` has no recogniser, the engine loads every predefined one ([analyzer_engine.py, read on main](https://raw.githubusercontent.com/microsoft/presidio/main/presidio-analyzer/presidio_analyzer/analyzer_engine.py)). The email recogniser imports `tldextract`, and `tldextract` fetches a suffix list on its first `extract` call, not at import ([tldextract source, master](https://raw.githubusercontent.com/john-kurkowski/tldextract/master/tldextract/tldextract.py)). So the order matters: build the registry, add `SpacyRecognizer`, then build `AnalyzerEngine`. The plan's `build_analyzer` already does this. The notes could not settle which environment variable the pinned `tldextract` reads, because the README and the source disagree ([README](https://raw.githubusercontent.com/john-kurkowski/tldextract/master/README.md)). So the plan must not name one now.

All Presidio and `tldextract` code above was read on the `main` branch, not at tag 2.2.366. S7-M3-T1 must confirm each point against the pinned wheel.

## Planted set: what 300 cases can and cannot show

A set of 100 examples from 10 templates is normal in published stress tests ([arXiv 2609.03464](https://www.alphaxiv.org/abs/2609.03464)), so 300 cases from 12 templates is in line with practice. No source states a rule for template counts. Such a set shows large gaps. It cannot prove 100 percent. Faker's invented place names were "almost never detected" by spaCy and Presidio, and Faker place names built from person-like tokens were often tagged as people (same paper, sections 4.4 and 4.7). So Faker is hard on places and probably easy on common personal names. The size of Faker's en_GB lists was not checked (inferred only).

On scoring, keep the plan's rule as the main number: a case fails if any token of three or more characters survives. That matches TAB's entity-level rule, where a name masked three times in four still discloses the name ([TAB paper, section 6.2](https://arxiv.org/abs/2202.00443)), and the Besk Tech preprint's stricter "any part visible" count. Add two numbers next to it. One is "whole value visible" (looser, comparable with that preprint). The other is the detector's own span recall, as a diagnostic. Report partly hidden values as their own bucket. Add honorifics (Mr, Mrs, Ms, Dr), "Director" and short initials to the words that do not count, as the plan already does for Ltd and Limited.

Real contracts have more layout than 12 one-sentence templates. The notes list the missing contexts: a party block with "(the Supplier)", a signature block, a notices clause with a multi-line address, a table row, ALL-CAPS party names, possessives, initials, the same entity three to five times in different forms, and names split by a line break. The notes' source for this list is contract-drafting practice and the papers' failure examples, not measured frequencies. A group of 20 to 40 short documents of 2,000 to 5,000 characters, scored per entity across all mentions, is the way to cover them. The Besk Tech preprint reports that "the leak rate grows with length even at fixed recall" ([section 3.5](https://www.alphaxiv.org/abs/2610.34012)). This group is optional for stage 7. The owner decides.

Public contract text can help locally. ContractNLI is CC BY 4.0 and TAB is MIT-licensed (both confirmed on their sites). The CUAD licence was not confirmed from a primary source. Keep downloads in the git-ignored `research_notes/datasets/`, quote no passage in any committed file, and use them to find missing contexts and for a detector-only look, never as a pass gate. No set has gold labels for people, companies and addresses on English commercial contracts.

## The fourteen questions

### Question 1: the named `DetectorError`

**Answer: keep.** No outside research. The notes hold nothing on this question, so this answer rests on the plan. Plan row 1 says failing closed is already decided (stage 4, questions 7 and 8), and that an unnamed detector error would end as `internal` with exit 1. The plan's tests already require that no contract text appears in the error context.

**Wording to record.** "`core` has a named `DetectorError` with code `detector_failed`, the reasons `model_missing`, `model_wrong`, `engine_failed`, `not_covered` and `bad_result`, and exit code 5. The `PiiDetector.find` docstring names it. The error context holds a reason and an error class name, never contract text." Home: system design 3.4 and `core/README.md`.

### Question 2: the licence texts

**Answer: keep.** No outside research. The plan's own check (6 Dec 2026, from PyPI metadata) lists the texts the check refuses today: `certifi` (MPL-2.0), `tqdm` (MPL-2.0 AND MIT), `numpy` (several permissive terms), `regex` (Apache-2.0 AND CNRI-Python), `shellingham` (ISC), `blis` (BSD) and `requests-file` (Apache 2.0). The plan itself says installed metadata can differ from PyPI. That is why S7-M2-T2 runs the real check and stops at any name the list lacks. I added no licence fact from outside.

**Wording to record.** "The runtime licence check also allows the texts `BSD`, `Apache 2.0`, `ISC`, `ISC License`, `0BSD`, `Zlib`, `CC0-1.0` and `CNRI-Python`, and allows `certifi` and `tqdm` (MPL-2.0) by name, as it allows `pikepdf`. Any new name the real check finds stops the build until the owner decides." Home: testing strategy section 8.

### Question 3: which labels become which kind

**Answer: keep the mapping, change the settings (Change A).**

**Evidence.** Stated: Presidio's YAML default ignores ORG; its Python default does not (links in Change A). Stated: all spaCy hits get one flat score of 0.85, so `score_threshold` cannot separate good ORG hits from bad ones ([spacy_nlp_engine.py, read on main](https://raw.githubusercontent.com/microsoft/presidio/main/presidio-analyzer/presidio_analyzer/nlp_engine/spacy_nlp_engine.py)). Stated: the Presidio maintainers pointed to NER models trained on addresses and offer no address recogniser ([discussion 767](https://github.com/microsoft/presidio/discussions/767)). Stated: `libpostal` parses a given address and lists finding addresses in free text as a non-goal; it is about 1.8 GB ([libpostal](https://github.com/openvenues/libpostal)). Stated: `usaddress` is US-only and takes a string ([usaddress](https://github.com/datamade/usaddress)). Inferred: mapping `GPE`, `LOC` and `FAC` to address would hide "England and Wales" and every country and city, so the AI could not read where data is kept. Inferred: the cost of ORG is of the same kind, so measure it with a control set and decide later. Stated by studies of legal text: general NER over-redacts and is weak on legal drafting ([arXiv 2406.06809](https://arxiv.org/pdf/2406.06809); [RAT-Bench, arXiv 2602.12806](https://arxiv.org/pdf/2602.12806)). No source tested `md` on contract role words.

**Wording to record.** Plan row 3: "`PERSON` maps to person and `ORG` maps to company. Nothing else maps. The adapter sets the whole `NerModelConfiguration` by name: the mapping of two labels, a `labels_to_ignore` list with every other label the model emits (`GPE`, `LOC`, `FAC`, `NORP`, `DATE`, `TIME`, `LAW`, `EVENT`, `PRODUCT`, `WORK_OF_ART`, `LANGUAGE`, `MONEY`, `QUANTITY`, `PERCENT`, `CARDINAL`, `ORDINAL`), `supported_entities` on `SpacyRecognizer`, and `entities` on `analyze`. Presidio's own file ignores ORG because of false positives, so this stage turns it on on purpose. Stage 4 keeps a defined term readable even when the detector flags it. Role words that the contract does not define, courts, regulators and statute titles may be hidden. S7-M5 measures that share on a control set. No filter is built until the owner reads the number." Spec 4.2: "Code finds addresses. Presidio finds the names of people and companies. Countries, cities and buildings named by the model are not hidden." Home also: S7-M2-T3 and S7-M3-T1.

### Question 4: which recognisers load

**Answer: keep, and add the build order.**

**Evidence.** Stated, read on main: an empty registry makes `AnalyzerEngine` load all predefined recognisers; `EmailRecognizer` calls `tldextract.extract`; `tldextract` fetches its suffix list lazily on first use, and falls back to a bundled snapshot ([analyzer_engine.py](https://raw.githubusercontent.com/microsoft/presidio/main/presidio-analyzer/presidio_analyzer/analyzer_engine.py); [tldextract](https://raw.githubusercontent.com/john-kurkowski/tldextract/master/tldextract/tldextract.py)). Inferred, not run: `import presidio_analyzer` loads `tldextract` but makes no call. The plan's `test_no_network_use` with sockets blocked covers this.

**Wording to record.** "Only `SpacyRecognizer` loads. The adapter adds it to the registry before it builds `AnalyzerEngine`; an empty registry would load every predefined recogniser, including the email one, which uses `tldextract`. The loaded-engine test asserts that the registry holds exactly one recogniser, named `SpacyRecognizer`. S7-M3-T1 checks against the pinned wheel which environment variable the pinned `tldextract` reads, and sets it before the first import if one exists."

### Question 5: window size, overlap and break rule

**Answer: keep 20,000 and 1,000. Change the break order and the memory text (Change C).**

**Evidence.** Measured, owner PC, 6 Dec 2026 (`windowing_memory_speed.md`): extra memory about 65 MB at 20,000 characters, 365 MB at 100,000, 1.37 GB at 400,000; a 400,000-character text took 11.5 s full and 7.5 s NER-only; one run each. Stated: E088 says "roughly 1GB" per 100,000 characters; a maintainer called it a v2 rule of thumb. Stated: Presidio does no chunking and passes the whole string to spaCy. Stated: a maintainer advised splitting long documents because NER uses local features ([discussion 6497](https://github.com/explosion/spaCy/discussions/6497)). Inferred: 10,000 characters would halve window memory to about 35 MB, a fair choice if the weak laptop has 4 GB or less. Not found anywhere: a study of NER accuracy against window size or at window edges.

**Wording to record.** "Windows are 20,000 characters with an overlap of at least 1,000. Every window except the last ends at the last of these places inside its final 1,000 characters: just after a blank line, just after a line break, just after a sentence end, just after white space; if none exists, it ends at 20,000. The next window starts at a word start at or before 1,000 characters before the end. A name shorter than 1,000 characters lies whole inside at least one window. Overlapping hits of one entity merge into their union. spaCy's error E088 gives about 1 GB per 100,000 characters, a figure from spaCy 2. Measured with spaCy 3.8.7, the figure is about 0.35 GB per 100,000 characters, or about 65 MB for one window; 200 MB stays as a safe upper bound."

### Question 6: main process or child process

**Answer: keep the main process.**

**Evidence.** Measured: the model costs about 349 MB resident after load; one window adds about 65 MB. Stated: Presidio defaults to `n_process=1` and `batch_size=1`; spaCy says the default spawn start on Windows and macOS "can be slow for larger models" ([spaCy processing pipelines](https://spacy.io/usage/processing-pipelines)). Inferred: a child process would load the 350 MB model a second time, and would exist to guard against unbounded text, but ingest limits text to 400,000 characters. The one real risk is a single call over a very long text, so add a unit test: a fake `nlp` that records `len(text)` shows the adapter never passes more than one window.

**Wording to record.** "The detector runs in the main process with `n_process=1`. Windows bound the memory. A test asserts that no call to the engine receives more than 20,000 characters. A later stage may move the detector to a child process."

### Question 7: how the planted set is made

**Answer: change (Changes D and E).**

**Evidence.** Stated: Faker seeds hold only "with the same version of faker" and results "are not guaranteed to be consistent across patch versions"; `seed_instance()` seeds one generator on its own ([Faker README](https://github.com/joke2k/faker/blob/master/README.rst)). Stated: `presidio-research` splits data so that "each template only exists in one set" ([presidio-research](https://github.com/data-privacy-stack/presidio-research)). Stated: its fake-name data carry a CC BY-SA 3.0 notice, so avoid them. Stated: the plan's own run on 6 Dec 2026 used seed 7 (S7-M5-T3). Computed: bounds in Change E. Inferred: ADR 0008 item 2 says "Faker with real dictionaries"; nothing in the notes needs real dictionaries, and AGENTS.md forbids real data.

**Wording to record.** "The planted set uses Faker (`en_GB`) only, with its own lists, no real dictionary and no real person's name. Faker is pinned to its exact patch version in `uv.lock`. The generated cases are committed as JSON with a manifest (seed, Faker version, template ids, SHA-256 of the cases), and a test checks that regeneration matches while the pin holds. Seed 7 is the regression set: the finders were run against it on 6 Dec 2026. The pass that carries the promise runs once, on a set made after the finders are frozen (a new seed and new templates), with the finders' commit and the set's hash recorded. The set holds 100 cued cases of each kind (or 200 in total, with the 1.5 percent bound stated). Names with an apostrophe, a hyphen or a letter outside Latin-1 stay in a separate 'known limits' group that is reported, not removed. A small control set (role words, 'England and Wales', statute and court names, month names that are also first names) reports the share that is masked. ADR 0008 item 2 now reads 'Faker with its own lists'."

### Question 8: a Draft made before stage 7

**Answer: keep.** No outside research. The plan's choice is to build nothing, because only the developer has such Drafts and no release exists. The confirmed list is a separate raw record, and `anonymise` reads only that list, so what is sent does not change (plan row 8).

**Wording to record.** "A Draft made before stage 7 has a version 1 `find` record made with no detector. The `find` step is now version 2 and runs again with Presidio. The user does not see the new findings for that Draft. What is sent does not change. This is a known limit." Home: `cli` README, plan section 9.

### Question 9: reuse of the detector's findings

**Answer: keep.** No outside research. Reuse by the SHA-256 of the text is the privacy promise: a resume never asks a newer model, so the confirmed list cannot drift (plan row 9, and Constitution D1, raw data kept unchanged). The record holds the hash, the detector's name and spans, no text. Tests S7-M4-T7 (`test_swapped_detector_changes_nothing_after_confirm` with a positive control) already cover the promise.

**Wording to record.** "The detector's findings for one text in one review are stored once, keyed by the SHA-256 of the text, and reused on every repeat and every resume. The record holds spans, the hash and the detector's name, never text."

### Question 10: the words of `detector_failed`

**Answer: keep.** No outside research. The four texts in S7-M4-T4 say that nothing was sent anywhere and what to do next. I did not re-read them for this report. They need the two-minute check in ux-copy 1.1 and `scripts/copy_lint.py`. The owner may reword them.

**Wording to record.** "The rows for `detector_failed` (general, `model_missing`, `model_wrong`, `engine_failed`) are in `ux-copy.md` section 4.19. Each says that nothing was sent and gives one next step."

### Question 11: speed on "an ordinary laptop"

**Answer: keep, with more detail in the wording.**

**Evidence.** Stated: GitHub-hosted `ubuntu-latest` and `windows-latest` runners have 4 vCPU and 16 GB in public repositories, and 2 vCPU and 8 GB in private ones ([GitHub runner reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). Measured today with `gh repo view`: this repository's visibility is PUBLIC. So the larger runner applies, until the repository goes private. Measured on the owner's PC (a real, weak computer): 60,000 characters in about 1 s NER-only and about 2 s full, without Presidio on top. Stated: spaCy's tokenising and NER run on one core, so vCPU count matters little (inferred); clock speed and noisy neighbours matter more. Inferred only: a weak laptop may be 1.5 to 3 times slower than one runner core; no benchmark was found for that.

**Wording to record.** "Speed is measured on the CI runner `ubuntu-latest` (name, vCPU and RAM as shown in the log; repository public), one process, on the Spec 14.5 sample repeated to 60,000 characters. It is not measured on a laptop and not on a real contract. The owner's own computer gave about 1 s for 60,000 characters with the engine alone on a similar repeated text. The first number from a user's laptop replaces this line." The Windows job already runs the `real_model` tests, so the planner may also record its time at no extra cost. Home: S7-M5-T7 and Spec 13.

### Question 12: what "catch every planted entity" means

**Answer: keep the two groups and the stop rule. Change the claim (Change E) and the run order (Change D).**

**Evidence.** Stated: the Besk Tech preprint fixed its thresholds before any run, used one rule for every tool, and listed each later rule change with its effect on the numbers (table 8), changes going both up and down ([arXiv 2610.34012, sections 3.1, 6 and 7](https://www.alphaxiv.org/abs/2610.34012)). Stated: when no failure is seen, the interval collapses, so it reports the count and an exact one-sided bound. Computed: the bounds in Change E. Stated: "never worse" than the finders alone is expected but not guaranteed, because the stage 4 cut rules mean an extra NER span can change what is replaced (the planted-set note, citing the 22 Nov 2026 amendment to ADR 0008); the plan's test checks it. Computed for the paired test: 5 wins and 0 losses give one-sided p = 0.031.

**Wording to record.** Spec 11 and system design 15.7: "On the planted set (invented data, N cued cases), Presidio plus the code finders left no token of any cued entity readable: 0 misses in N, with a one-sided 95 percent upper bound on the miss rate of X percent. Uncued cases are measured, not passed: the share with a surviving token, by kind, with 95 percent Wilson intervals, and the count of cases that Presidio fixed and any that it made worse. This does not show that real contracts are protected." Plan row 12 adds: "The test fails on the first cued miss and prints the case id and kind. The owner decides. No template, cue list, token rule or finder changes in the same change that turns the test green. Any later rule change goes in a dated table in section 9, with its effect on the numbers. After a failure and a fix, the old set stays as development data and a new unseen set carries the pass."

### Question 13: a notice for `en_core_web_md`

**Answer: keep.**

**Evidence.** Stated on the model's release page: licence MIT; training sources OntoNotes 5 (LDC2013T19), ClearNLP conversion, WordNet 3.0 and Explosion vectors from OSCAR 2109, Wikipedia, OpenSubtitles and WMT News Crawl ([release page](https://github.com/explosion/spacy-models/releases/tag/en_core_web_md-3.8.0)). The plan's phrase "commercial, licensed by Explosion" for OntoNotes was not verified by the notes. **Second check, 6 Dec 2026.** The model's metadata file confirms the four sources and the phrase "commercial (licensed by Explosion)" for OntoNotes ([meta file](https://raw.githubusercontent.com/explosion/spacy-models/master/meta/en_core_web_md-3.8.0.json)). The LDC non-member agreement was read: it limits the data's receiver to non-commercial use and bans redistributing the data; it says nothing about people who use a trained model ([LDC agreement](https://catalog.ldc.upenn.edu/license/ldc-non-members-agreement.pdf)). A spaCy maintainer said in 2019 that Explosion is a commercial LDC member and that LDC told them redistributing the trained model fell within expected usage ([issue 3632](https://github.com/explosion/spaCy/issues/3632)). That is a public statement, not a licence to the app. The WordNet licence was read and needs its notice on all copies. MIT needs its notice in copies of the model. The app's release copy will carry the model (the accepted `model_missing` text says so), so the notice duty most likely comes from MIT and WordNet, not from LDC. Not read: the LDC for-profit membership agreement. Whether any of this is enough is a legal question, and ADR 0016 makes it the owner's. Notes: `research_notes/Stage 7 Presidio open questions/ontonotes_licence.md`.

**Wording to record.** "Stage 12, the third-party licences page, lists the MIT notice for `en_core_web_md`, the training sources exactly as the model's page prints them, and WordNet's attribution text. Whether LDC or WordNet terms need more is the owner's legal position (ADR 0016)." The phrase "commercial, licensed by Explosion" is confirmed by the model's metadata file (second check), so it stays.

**Alternatives searched (6 Dec 2026, owner request).** No newer spaCy English model exists, and all four (sm, md, lg, trf) list OntoNotes 5. The options with other weight licences are Knowledgator GLiNER PII (Apache-2.0, training data not named, scores self-reported on synthetic data, needs onnxruntime), `dslim/bert-base-NER` (MIT, trained on CoNLL-2003, four labels only, data terms not checked) and NVIDIA gliner-PII (NVIDIA Open Model License, PyTorch, 3.57 GB). None has a public benchmark on English contracts. Their training-data position is less known than OntoNotes, so a switch moves the licence question and does not remove it. A switch would also change accepted ADR 0008 and needs its switch rule and a head-to-head run on CI, which is not done.

### Question 14: the written-by allow-list

**Answer: keep.** No outside research. `DetectorFindings.text_sha256` holds a hash and `DetectorFindings.detector_name` holds the detector's name. Neither is wording. The owner owns the allow-list, so the owner approves the two additions in S7-M1-T3.

**Wording to record.** "The group 'Ids, codes, hashes and names of steps, prompts and schemas' in `PLAIN_TEXT_FIELDS` also holds `DetectorFindings.text_sha256` and `DetectorFindings.detector_name`."

## Checked on the pinned wheel (6 Dec 2026)

After the report was written, the main Presidio claims were checked in the unpacked `presidio_analyzer-2.2.366` wheel (downloaded with `--no-deps`, nothing installed). All five hold at the pinned version:

- `conf/spacy.yaml` lists `ORG` and `ORGANIZATION` in `labels_to_ignore`, with the comment "has many false positives".
- `AnalyzerEngine` calls `registry.load_predefined_recognizers` when the registry holds no recogniser.
- `SpacyNlpEngine.load` calls `spacy.cli.download` when the model is missing, so the adapter must check first.
- `tldextract` is imported only in `email_recogniser.py`, and `extract` is called there only.
- Spans from the NER get one flat score, the configured `default_score`.

The `tldextract` question is settled for the version in range of Presidio's pin (`tldextract>=5.3.1,<6`; 5.4.0 was unpacked and read):

- Its constructor reads the newline-separated environment variable `TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS` when a new instance is built, and an explicit `suffix_list_urls=()` argument takes precedence. An empty value means no fetch, and the bundled snapshot is the fallback.
- `TLDEXTRACT_CACHE` is also read, in `cache.py`. It sets the cache folder, not the fetch.
- So the second guard for question 4 is: set `TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS` to an empty value before the first import of `presidio_analyzer`. The plan's socket-blocked `test_no_network_use` stays the real proof, because the registry rule already keeps the email recogniser out.
- S7-M3-T1 must still confirm the name against the exact `tldextract` that `uv.lock` pins.

## A small test on contract wording (6 Dec 2026)

This is a spot check, not a benchmark. It ran seven invented sentences through `en_core_web_md` 3.8.0 on spaCy 3.8.7, one run, with no Presidio. It shows what the plan's mapping would do:

| Wording | What the model labelled | Effect under "PERSON and ORG only" |
| --- | --- | --- |
| "Alder Holdings Limited", "Brook Foods PLC" | ORG | Hidden, as wanted |
| "Tobias Wren" (after "Mr") | PERSON | Hidden, as wanted |
| "England", "Wales", "Ireland", "London", "UK" | GPE | Readable, as wanted |
| "the Companies Act 2006" | LAW | Readable |
| "the Data Protection Act 2018" | ORG | Hidden by mistake |
| "the High Court of Justice" | ORG | Hidden by mistake |
| "Company" (a role word, in "Notices to the Company") | ORG | Hidden by mistake, unless stage 4 keeps it as a defined term |
| "Supplier" and "Customer" in the party block | Not ORG ("Customer" was WORK_OF_ART) | Readable |
| "Norwich NR1 3AB" | FAC | Readable, so the code finders must find the address |

So the over-hiding cost of ORG in Change A is real, and it fell on a statute title, a court and a role word in seven sentences. The sample is far too small to give a rate. The control set in Change A must measure it. The case for an ORG filter stays open, and the owner decides after the number. The `LAW` label caught one statute and the `ORG` label missed another, so a deny list would be partial too.

## WordNet licence text (read 6 Dec 2026)

Princeton's page says WordNet "is unencumbered, and may be used in commercial applications" ([WordNet licence](https://wordnet.princeton.edu/license-and-commercial-use)). The licence grants use, copying, modification and distribution for any purpose without fee. It requires that its copyright notice and disclaimer "appear on ALL copies of the software, database and documentation". The model lists WordNet 3.0 as a training source, so the stage 12 licences page should carry that notice text. This supports the wording for question 13. Whether WordNet data really sits inside the model files is not known; carrying the notice is the safe choice. The OntoNotes (LDC) terms were read in the second check (question 13).

## A run on 510 real contracts (6 Dec 2026, GitHub runner)

This run used CUAD v1, 510 real commercial contracts from public filings (26.8 million characters, 1,659 windows of the plan's size), licence CC BY 4.0 (The Atticus Project, from its Hugging Face page; the file's SHA-256 matched the local copy). It ran as a throwaway job on a GitHub `ubuntu-latest` runner (4 vCPU, 16 GB, AMD EPYC 7763), with spaCy 3.8.7 and `en_core_web_md` 3.8.0, using the plan's window planner and merge. No Presidio was used. The job printed counts only. The branch was deleted after the result was read. Nothing from the contracts is stored in the repo.

| Measured | Result |
| --- | --- |
| Entities found (PERSON and ORG only) | 19,319 PERSON, 173,209 ORG |
| ORG hits that are a bare role word ("Company", "Supplier", "Licensee" and the like) | 20,216 (11.7 percent of ORG hits) |
| ORG hits with a law-like word (Act, Code, Court, Commission, Department, Agency and the like) | 3,645 (2.1 percent) |
| CUAD "Parties" answers with a company ending ("Inc", "Corp", "LLC", "Ltd" and the like) that the model overlapped | 972 of 1,126 (86.3 percent) |
| "Parties" answers that are a bare role word, overlapped | 17 of 235 (7.2 percent) |
| Other "Parties" answers (names without an ending, short forms), overlapped | 690 of 1,193 (57.8 percent) |
| Speed, full pipeline | about 31,900 characters a second (60,000 characters in about 1.9 s; 400,000 in about 12.5 s) |
| Speed, NER-only | about 48,400 characters a second (1.5 times faster) |
| Peak memory of the whole script (two models loaded at once) | 940 MB |

What this shows:

- **The model is a net, not the promise.** Almost 14 percent of party names with a company ending are not touched by the model at all, and 42 percent of the other party names are not either. So the code finders (typed parties, company endings, postcodes) must carry the promise, as the plan already says. Measured, on real contracts.
- **Mapping ORG to company will over-hide.** Role words are 11.7 percent of all ORG hits, and law-like names 2.1 percent. The role words are partly protected by stage 4, which keeps a defined term readable (the control set measures how far). This is the size of the cost of Change A. It is a count of hits, not a count of mistakes, because the run had no ground truth for every ORG hit.
- **Change B is not free.** The NER-only load gave different spans from the full pipeline in 239 of 510 contracts (47 percent). Of 192,402 spans, 401 appear only in the full pipeline and 527 only in NER-only. Most are shifted edges. But 12 full-pipeline spans have no overlapping NER-only span at all, and 153 NER-only spans have no overlapping full-pipeline span. The tests on the 6-line sample would not show this. The gain is 1.5 times faster, which is under a second for 60,000 characters. **Declined on 6 Dec 2026, on the owner's yes to this recommendation.** Two points of correction: the lost spans are not a worse-hiding result, because NER-only also added 153 spans and gave about the same total; the real reasons to drop B are that it saves under a second, overrides a Presidio loader, leaves the empty-lemma path untested, and differs from the pipeline Presidio itself runs. **Recommendation was: decline Change B.** Keep the full pipeline and `config 1`. The speed is already about 2 s for 60,000 characters, and this stage promises that no name is missed, not that it is quick.
- **Speed.** About 32,000 characters a second on one CI core with the full pipeline, before Presidio's own overhead. That gives about 1.9 s for 60,000 characters and about 12.5 s for the 400,000-character limit. A weak laptop may be a few times slower (inferred). The first runner of the first attempt was a different CPU (Intel Xeon 8573C), so runner speed varies.

Limits: the run has no ground truth for people. "Parties" is the only label in CUAD that names a person or company. Overlap by any character counts as a hit. The count of role words is by pattern, so it is a lower bound.

## What the evidence does not show

The run on 510 CUAD contracts above is the only contract-scale check; it has no ground truth for people and none for most ORG hits. All per-label scores are on OntoNotes news and web text. No source tested the model on role words, courts, regulators or statute titles. Nobody found a study of NER accuracy at window edges. The Presidio code points were later confirmed on the 2.2.366 wheel (see the section above); the `tldextract` code was read at 5.4.0, not at the version `uv.lock` will pin. The local timings used spaCy 3.8.7 and Python 3.13 on one Linux PC, on repeated synthetic text, one run each; Windows was not measured, and Presidio's own overhead was not measured. The Shadow figures are vendor numbers and not reproduced. The Knowledgator and NVIDIA scores are self-reported on the authors' own sets. The Besk Tech preprint is single-author and run by the engine's author. One 2026 preprint (arXiv 2604.05793) reports 0.76 precision and 0.59 recall for a "Presidio-class" fallback on a TAB slice; it is not peer reviewed and not a true Presidio run, so this report does not rely on it. The licences of LEDGAR, MAUD, EDGAR, OntoNotes were not verified (CUAD's CC BY 4.0 is on its Hugging Face page, and WordNet's licence was read).

## Conclusion

The stage 7 plan is sound in its structure. Its weak points are in what it assumes, not in what it builds. It assumes that Presidio's defaults behave as the plan's code implies, but the YAML and Python defaults differ, so the adapter must name every setting. It assumes that a seed that already passed can later prove a promise, but it cannot. It assumes that the spaCy documentation gave the memory figure, but the figure is a v2-era error message and the real number is about a third of it. Each fix is small, and none needs a new dependency.

The deeper point is that stage 4 already carries more of the privacy promise than the model does. Defined terms stay readable, and code finders own addresses, company endings and typed parties, so the model is a net behind them. That is why the right stage 7 stance is to switch ORG on explicitly, measure its over-masking on a control set, and refuse to add an un-hiding filter before the number exists. The owner then decides with data, and the claim in Spec 11 shrinks from "every" to "no miss seen, with a bound".

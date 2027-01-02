# Clause Tracer — UX copy

Nov 7, 2026 · from `docs/spec.md` and the HTML prototype in `prototype/`

This is the copy deck for version 1: every word the app shows, screen by screen, and the rules behind it. When the spec, the prototype and this file disagree, fix all three. Section 6 records the disagreements found and how each was settled.

Contract text, sample names and amounts are prototype data (Spec 14.5), not copy, so they're left out. Words in `[brackets]` are filled in by the app. Rows marked **(new)** cover a spec state the prototype has no words for yet; they're proposals.

## 1. Voice

Clause Tracer talks like a careful friend who has read the contract and points at the words. It never sounds like a lawyer, and it never sounds sure when it isn't.

| Rule | Do | Don't |
| --- | --- | --- |
| The app never says "I" | "This one is a walk-away." | "I'd walk away from this one." |
| "I" and "my" only in the user's own words | Position names ("Days until I'm paid"), "why this matters" notes, the message the user sends | App text, headings, buttons (see 6.2 for controls) |
| Name the playbook as the source | "Walk-away by your playbook: payment is 60 days, your limit is 30." | "This payment term is unfair." |
| Never state what the law allows | "Ask which one applies before you sign." | "This clause is unenforceable." |
| Say why when unsure | "“Reasonable” has no number, so it can't be checked against your limit." | "Unclear." |
| Point to the words | "Read 5.4 on the page. Is this right?" | "Please verify." |
| Plain, everyday words | "Ending this agreement", "who owns the work" | "Termination", "IP assignment" (except in Help's plain-English list) |
| Never "client" | "customer", "the other side", "your party" | "client" |
| Click, not tap or press | "Click a row to tick or untick it." | "Press Replace" |

**Tone by moment**

| Moment | Tone | Example |
| --- | --- | --- |
| Success | Quiet. A fact, no cheering. | "Saved", "Your review is ready" |
| Warning | Clear. Names the risk and the next step. | "This link comes from the contract, so it may not be safe." |
| Error | Calm. Says nothing is lost, then gives the fix. | "Your OpenRouter credit ran out at step 3. Add credit, then resume. Nothing done so far is lost." |
| Delete | Exact. Names the thing and says it can't be undone. | "Delete “Atlas Media retainer”?" |
| Legal | Modest. The tool compares, it doesn't advise. | "Not legal advice. Check every result yourself." |

### 1.1 Signs of machine-made text

These signs are checked on every new string, by the lint where a machine can, and by the checklist below where it cannot.

`scripts/copy_lint.py` reads section 4 of this deck, the prototype pages and their CSS. It fails on: “client”, “open source”, “new tab”, an exclamation mark, a banned word, a term from the Not column of section 2, first person, “tap” or “press” before a control, US spelling, a toast over 5 words, an emoji, red outside walk-away, a gradient, blur or animation, and a corner radius outside the design system. It warns on soft words, a sentence over 25 words, a number repeated 3 times, a straight quote, and a prototype string with no matching deck string (or the reverse). Its allow-list is `scripts/copy_lint_allow.txt`; every line needs a reason.

**Fixed copy**

| Sign | Bad | Fixed |
| --- | --- | --- |
| A claim with no checkable fact | “The smallest change that meets your position.” | Delete it. |
| Says what the screen already shows | A heading “Something in the app broke” and a log line “Something in the app broke while loading it.” | Keep one of them. |
| The same fact more than once in one view | The same two numbers (cost and credit) in the notice, the footer and the button | Say them once, plus the quote. |
| A courtesy or softener: please, just, simply, sorry | “Please look over the marked words.” “You just can't re-run them.” | “Look over the marked words.” “You can't re-run them.” |
| Cheer, an exclamation mark or praise | “Great, all done!” | “Done.” |
| A template used where it is untrue | “Unsure by your playbook: the cap depends on a document that isn't loaded.” | “Unsure: the cap depends on a document that isn't loaded.” |
| An error with no next step, or a generic subject | “Something went wrong.” | What happened, what is kept and the fix: “Your OpenRouter credit ran out at step 3. Add credit, then resume. Nothing done so far is lost.” |

**Text the AI writes**

| Sign | Bad | Fixed |
| --- | --- | --- |
| Adds a point, a number or a motive that is not in the input | “That would help me plan the work.” | Removed. |
| Evaluates instead of pointing | “This is a concerning clause.” | “5.4 says 60 days.” |
| An opener or a closer | “Certainly! Here's…” and “I hope this helps” | Start with the fact. |
| Stacked hedges | “may potentially perhaps” | One “may”, with the reason. |
| A reason without the contract's words or a clause number | “The wording is vague.” | ““Reasonable” has no number.” |
| “I”, “we” or “as an AI” in app text | “I'd flag this.” | “This one is unsure.” |

**Two-minute check**

Answer yes or no for each new or changed string. Any answer that is not the one shown fails the string.

1. Does each sentence hold a fact from this contract, this playbook or this action?
2. Is every fact on screen once only?
3. Could a sentence be deleted and nothing lost? If yes, fail.
4. Does it name the source (a clause number or “by your playbook”), and is that source true here?
5. Is the next step one clear action?
6. Is there no praise, apology, “please” or exclamation mark?
7. Would the string fit any other app unchanged? If yes, fail.
8. Does every visual element carry meaning that survives in greyscale?
9. Is red only on walk-away, and dashed only on pencilled?
10. Do the deck, the prototype and the spec show the same words?

A machine cannot catch a fluent sentence that is wrong, or a tone that is slightly off. The owner reads AI text on the paid test set for those.

**Keep.** These strings are models of the voice. Don't sand them down:

- “This one is a walk-away. You'd wait 60 days to be paid; your limit is 30.”
- ““Reasonable” has no number, so it can't be checked against your limit.”
- “A late payer loses nothing by waiting.”
- “A search can miss a clause. This doesn't prove the contract has no non-compete.”
- “One label in it is wrong on purpose.”
- “The check can miss things.”
- “It doesn't mean it's safe to sign.”

## 2. Word list

Use the left column everywhere: screens, buttons, toasts, Help and the spec. Terms come from the glossary (Spec 2).

| Use | Not | Notes |
| --- | --- | --- |
| review | analysis, scan, job | One contract checked against one playbook. |
| playbook | rule set, template | |
| position | rule, criterion | "Rule" stays only in the First launch heading, "your own rules". |
| label | result, rating, score | Preferred, Acceptable, Walk-away, Unsure. |
| Walk-away | deal-breaker, red flag | |
| Unsure | unknown, needs review, low confidence | Never a confidence number. |
| not covered | grey parts, uncovered parts, parts no rule checked | See 6.1. |
| Missing | absent, not found | The list of positions with no text in the contract. |
| your party / the other side | client, counterparty, you / them | |
| customer | client | For lawyers' customers only. |
| suggestion | edit, redline, change | Never changes the original file. |
| privacy check | redaction, anonymisation | |
| replace (personal details) | hide, redact, mask | Details are swapped for placeholders like “Person 1”. "Hidden" means only hidden text. |
| private mode | zero data retention, ZDR | Explain once: "Only providers that don't keep your contract." |
| OpenRouter key | API key, AI key, token | See 6.1. |
| isn't loaded | the app hasn't seen, missing document | For documents the contract refers to. |
| pencilled in | AI-generated, sparkle | An AI judgment label: the stamp drawn in pencil, followed by the words “AI judgment”. |
| notification | message | "Message" means only the message to the other side. See 6.1. |

**Spelling:** British English: colour, recognise, summarise, labelled, licence (noun). One exception: the **Functional Source License** is a proper name and keeps its own spelling. Say "source available", never "open source". Spec 14.4 notes that the app's copy is British.

**Hyphens:** "not covered" as a phrase ("37 parts not covered"), "not-covered" before a noun ("the not-covered parts").

**Quotation marks:** double curly quotes for quoted words and names: “Master Agreement”, “reasonable”. Use an apostrophe only for contractions.

**Capitals:** sentence case for headings and buttons. Capitalise a label when it's named as a label: on stamps, in the group headings of the Labels list, and in "should be Walk-away, not Preferred". Use lower case when it describes something: "This one is a walk-away."

**Numbers:** digits always ("3 days", "2 rounds"). Clauses are "§ 5.4" in lists and panels, and "5.4" in sentences.

## 3. Patterns

| Pattern | Shape | Example |
| --- | --- | --- |
| Primary button | Verb + object, says what happens | "Send for review", "Save key", "Delete review" |
| Confirmation title | The action as a question, with the thing named | "Delete “Design retainer”?", "Turn private mode off for this review?" |
| Confirmation body | What happens, what stays, "This can't be undone." last | "Those reviews keep their own copy and won't change. You can't re-run them. This can't be undone." |
| Confirmation buttons | Cancel, then the action's own words | "Cancel" / "Delete playbook"; "Keep running" / "Cancel review" |
| Error | What happened + what to do. Mention what's kept. Every error has a fix. | "This PDF is pictures of pages, so its text can't be read. Upload a Word version, or paste the text." |
| Banner (top) | What's true + why it matters + one action. Only two banners remain: the practice review and the changed playbook. Never more than one at a time. The other warnings are Read first rows (4.7). | "Your playbook changed after this review ran. The labels use the old limits. [Re-run]" |
| Small line | One fact, one sentence, as a quiet line (the law line in the review) | "This contract follows England and Wales law." |
| Empty state | What's missing + what it does + how to start. Don't repeat the button. | "No reviews yet. Check a contract against your playbook. It takes about 3 minutes." |
| Toast | Past tense or a fact, 1 to 5 words. Longer news goes in a notice. | "Saved", "Copied", "Review deleted", "Key works. Saved." |
| Panel lead | The label in one sentence, then the plain why. Name the level, never "good" or "bad". | "This one is a walk-away. You'd wait 60 days to be paid; your limit is 30." |
| Source line | `[Label] by your playbook: [fact], your limit is [value].` Code writes it, and it sits inside “More” in the detail | "Acceptable by your playbook: the deposit is 25%, a level you accept." |
| What to check | A yes/no question about the quote | "What to check: Does the quote give a number of revision rounds?" |
| Question to ask | A polite question the user can send | "Can we agree consent won't be refused without a good reason?" |
| Link out | "(opens in your browser)" for screen readers on every link that leaves the app. It's a desktop app, so there are no tabs. | "Add credit (opens in your browser)" |

## 4. Screen by screen

### 4.1 First launch (`index.html`)

The card shows one view at a time: Welcome, then Key. “Check your own contract” opens Key, and “Back” returns. `?state=key` opens Key, and so do the checking, key-ok and key-error states.

| Element | Copy |
| --- | --- |
| Running head (both views) | Clause Tracer · Runs on this computer (shown in capitals) |
| Heading (Welcome) | Check a contract against your own rules. |
| Line under it | Every label shows the exact words it rests on, so you can check it yourself. (“the exact words” is underlined) |
| Primary button (Welcome) | Open the free sample contract |
| Secondary button (Welcome) | Check your own contract |
| Back (Key) | Back |
| Heading (Key) | Add your OpenRouter key |
| Intro (Key) | It runs on your computer with your own OpenRouter key, the account that pays for the AI. |
| Key field | OpenRouter key · placeholder `sk-or-…` · Show (a button that reveals the key; its label changes while the key is shown) |
| Spaces trimmed | Spaces removed. (said when a pasted key had spaces or line breaks around it) |
| Empty key | Paste your key first. It starts with sk-or-. |
| Buttons (Key) | Save key (the primary button of this view) · Skip for now |
| Checking state (new) | Checking key… |
| Key works | Key works. Opening your reviews… |
| Key error | OpenRouter didn't accept this key. Check you copied all of it, starting with sk-or-. |
| Key guide summary | No key yet? Get one in 4 steps |
| Step 1 | Create an OpenRouter account · openrouter.ai · free to sign up · [Open site (opens in your browser)] |
| Step 2 | Add credit |
| Step 3 | Turn off Safety Retention · In OpenRouter: Settings › Privacy. Then providers don't keep your contract, except for legally required safety screening. · [Open privacy settings (opens in your browser)] to `https://openrouter.ai/settings/privacy` |
| Maintainer note (not on screen) | The privacy settings address is an assumption. Check it against OpenRouter before release (Spec 13). |
| Step 4 | Create a key and paste it above · It starts with sk-or-. |
| Legal line (both views) | Not legal advice. Check every result yourself. |
| Hero alt text | A page of black-and-white etched butterflies on aged paper. In the middle, one butterfly is red, with four eyespots: three black and one red. |
| Logo alt text | Clause Tracer |

### 4.2 Home: Reviews (`home.html`)

| Element | Copy |
| --- | --- |
| Heading | Reviews |
| Storage note | Saved on this computer, encrypted. Each one deletes itself after 30 days without changes. |
| Search | Search reviews |
| Columns | Name · Date · Status · Next step · Auto-delete · Actions |
| Date cells | Edited 2 min ago · Edited just now · Edited 1 hour ago · Yesterday, 16:20 · 3 Nov 2026 |
| Next steps | Check 9 → (Ready to check: the unchecked count) · Step 2 of 4 · about 40 s (Running) · Continue (Draft) · Resume (Interrupted) · Retry (Failed) · Open message (Done) |
| Row reasons | Stopped at: matching clauses · Couldn't read Schedule 2 |
| Offline | Needs internet (in the Next step cell) · You're offline. Saved reviews still open, and you can prepare drafts. Running a review needs the internet. |
| Count | 6 reviews |
| Auto-delete cell | In 30 days · Deletes in 2 days, with [Keep it] [Delete now] |
| Keep it toast | Kept for another 30 days |
| Row menu | More for [review name] (icon label) · Open · Rename · Delete… |
| Auto-delete notice (new) | 2 reviews were deleted because they hadn't changed in 30 days. · [Change in Settings] · Dismiss (icon label) · One review: 1 review was deleted. (as in 4.14) · Also shown on an empty list |
| Empty state | No reviews yet · Check a contract against your playbook. It takes about 3 minutes. · [Start your first review] [Try a sample contract] |
| Rename dialog | Rename review · Name · Cancel / Save · toast: Saved |
| Delete dialog | Delete “[name]”? · This removes the review, its labels and your notes from this computer. This can't be undone. · Running: This review is running. It will be stopped first. · Cancel / Delete review · toast: Review deleted |

### 4.3 New review (`new-review.html`)

| Element | Copy |
| --- | --- |
| Heading | New review |
| Steps | Contract · Contract check · Privacy check · Review (names only, over a line with a dot for each; no numbers). A finished step's name carries “, done” in hidden text. The same row is on Contract check, Privacy check and Running. |
| No key | Add your OpenRouter key to run a review. What you've done here is kept. [Add key] |
| Offline | You're offline. You can prepare this draft, but sending it for review needs the internet. |
| Section 1 | Load the contract · [Load file] [Paste text] |
| Load file dialog | Load the contract · Drop the contract here · [Choose a file] · PDF, Word, text or Markdown · up to 20 MB · read on this computer · Reading page 3 of 5 · [Cancel] · Contract loaded · 5 pages · 65 clauses found · [Replace] · First page · is this the right contract? · [Done] · [Close] (icon label). A file that can't be read shows its own message (Empty, Not text, Too large, Scanned and Old Word below) inside the dialog. |
| No file loaded (`?state=no-file`) | Drop the contract here · [Choose a file] · PDF, Word, text or Markdown · up to 20 MB · read on this computer. Continue is off. |
| File card | [file name] · PDF · 5 pages · 929 words · real text · [Replace] |
| Preview | First page · is this the right contract? |
| Preview hint | Wrong file? Click Replace, or drop another file on this card. |
| File card, other states | Mixed: PDF · 9 pages · 929 words · pages 7 and 8 scanned · Scanned: PDF · 5 pages · scanned images, no text · Too large: PDF · 48 MB · Too many words: PDF · 31 pages · 63,200 words · Empty: PDF · 0 pages · no text · Binary: TXT · 12 KB · can't be read · Not English: PDF · 5 pages · not English · Old Word: Word · can't be read · Locked: PDF · locked · No copying: PDF · 9 pages · copying turned off |
| Buttons on a blocking or warning notice | Paste text · Replace file · Paste their text · Choose another file |
| Paste field | Contract text · Keep the clause numbers and headings. Paste only the pages you want reviewed. |
| Review name | Review name · Pick a name you'll recognise later. |
| Scanned (blocks) | This PDF is pictures of pages, so its text can't be read. Load a Word version, or paste the text. |
| Mixed (warns, owner 15 Nov 2026) | Pages 7 and 8 are pictures, not text. They're skipped unless you paste their text. |
| Too large (blocks) | This file is 48 MB. The limit is 20 MB. Paste only the pages you want reviewed. |
| Too many words (blocks, owner 20 Nov 2026) | This file has 63,200 words. The limit is 50,000 words. Paste only the pages you want reviewed. |
| Empty (blocks) | This file has no text. Choose another file, or paste the text. |
| Not text (blocks, owner 19 Nov 2026) | This file doesn't look like text. Choose another file, or paste the text. |
| Old Word, or a Word file with a password (blocks, owner 26 Nov 2026) | This Word file can't be read. It is an old Word file (.doc), or it is protected by a password. Open it in Word, remove any password, save it as .docx, then load that. Or paste the text. · [Paste text] [Choose another file] |
| Locked PDF (blocks, owner 26 Nov 2026) | This PDF is locked, so its text can't be read. Open it with its password, then paste the text. Or load a copy that has no password. · [Paste text] [Choose another file] |
| PDF asks for no copying (small line, owner 26 Nov 2026) | This PDF asks for its text not to be copied. Clause Tracer reads it to check it. |
| Word file with imported content (blocks, owner 19 Dec 2026) | This Word file pulls in content from another file, so it can't be read safely. Open it in Word, copy all the text into a new document, save it as .docx, then load that. Or paste the text. · [Paste text] [Choose another file] |
| Pasted text over the word limit (blocks, owner 19 Dec 2026) | This text has 63,200 words. The limit is 50,000 words. Paste only the pages you want reviewed. |
| Pasted text too long to send (blocks, owner 19 Dec 2026) | This text is too long to paste in one go. Paste only the pages you want reviewed. |
| PDF over 400,000 characters (blocks, owner 19 Dec 2026) | This PDF has 520,000 characters of text. The limit is 400,000. Paste only the pages you want reviewed. |
| Over 50,000 hidden items (blocks, owner 19 Dec 2026) | This file has 62,000 hidden items, such as hidden words and the places they are shown. The limit is 50,000. Choose another file, or paste the text. |
| PDF with form fields (small line, owner 19 Dec 2026) | Page 3 has filled form fields. Text typed into them isn't read, so check those fields yourself. |
| PDF with comments or additions (small line, owner 19 Dec 2026) | Page 3 has comments or other additions, such as text boxes or stamps. Their words aren't read, so check them yourself. |
| Tracked changes (warns) | This Word file has 14 tracked changes. The next step lists every change. |
| Not English (warns) | This contract doesn't look like it's in English. Clause Tracer is built and tested for English contracts only, so: · fewer names and addresses are found for you. Check the privacy step carefully. · more labels may be wrong or unsure. · [Choose another file] |
| Section 2 | Pick a playbook · Playbook · [Copy a starter] |
| Playbook line | Side: service provider · 11 positions · edited 2 Nov |
| Unedited starter | Copied from the starter · side: service provider · 11 example positions. You haven't changed them yet. [Make the limits yours] |
| First review (`?state=first-run`) | The user has no playbook yet, so the picker holds one copy of the starter, already picked, with the line above: “Copied from the starter · …” and [Make the limits yours]. [Copy a starter] stays, so the user can copy or pick another. No other words are new. |
| Playbook deleted | The playbook this draft used is gone. Pick another one. |
| Section 3 | Which party in this contract is the [side]? · One card, one block for each party: a radio, the party as the contract names it, a tag, Name, Address · [Add a missing party] |
| Party details | Filled in from the contract's opening lines. Every copy of them is replaced before anything is sent. |
| Party fields | Tag: Your party · Other side · fields: Name · Address (each block has both) |
| When the party words show (owner, 27 Dec 2026) | No party is picked at the start, the tags wait for the pick, and Continue is off until the user picks one. The first sentence of Party details shows only when the app filled in every name on the page; the second always shows. A block with a name from the contract shows the name and the role, such as Karim Benali (“the Developer”); otherwise it shows Your name, Their name or Party 3 |
| Add party dialog | Add a party · Use the name exactly as the contract writes it. · Party name · Address · Cancel / Add party · toast: Party added |
| Footer | Saved as a draft · [Continue] |

### 4.4 Contract check (`contract-check.html`)

| Element | Copy |
| --- | --- |
| Heading | Contract check |
| Side card | Check the split |
| Guidance | Each box should hold one section. Merge or split if a sentence is cut or two sections share a box. |
| Drag hint | Drag [drag handle icon] onto the next box to join them, or click inside a box to split it. · Dismiss (icon label) |
| Facts | Clauses: 65, split by section numbers · Schedules: Schedule 1 · 1 table kept · Pages: 5, all with real text |
| Paragraph split note (new) | This contract has no section numbers, so it was split by paragraph. |
| Hidden text | Found 1 piece of hidden text in 2.2: white text a reader can't see. It's kept and marked so you can see it. Any label that rests on it becomes unsure. [Show me] |
| Unreadable text (warns) | Parts of pages 3 and 4 couldn't be read as text. The letters are stored in a way the app can't decode, so it can't check them. · Any result that rests on those parts will be marked unsure. Read pages 3 and 4 yourself before you rely on the review. |
| Tracked changes | Tracked changes · [n] · This Word file has tracked changes. The review reads it as if every change were accepted. Here is what changed, so you can see the earlier wording. · columns: Clause · Who · Change · rows: Changed “30 days” to “60 days” · Added “…” · Removed “…” · [n] more changes · Removed words aren't part of the contract and are never sent to the AI. |
| Cut box | One box looks cut · 12.1 ends mid-sentence and 12.2 starts with its end. “notice.” probably belongs at the end of 12.1. · [Fix it] [Show me] · after Fix it: Fixed. 12.1 and 12.2 each hold one whole sentence now. · [Undo] · toast: Fixed 12.1 and 12.2 |
| Box controls | Split box [n] · Merge box [n] with the box below · toasts: Split at the cursor · Merged with the box below · Merged 12.1 and 12.2 |
| Undo a change | [Undo], under the cards, takes back the last change. When the place of a split moves, the word after it is read aloud in quotation marks. |
| Keys hint | M merge with next · S split |
| Footer | Looks right, continue |

### 4.5 Privacy check (`privacy-check.html`)

| Element | Copy |
| --- | --- |
| Heading | Privacy check |
| Steps | The stepper of 4.3. Hidden text on finished steps: Contract, done · Contract check, done |
| Find to replace | Type words to find and replace · What is it? (first choice of the list; name read aloud: What the words are) · Person · Company · Address · Email · Phone · ID · Bank · [Replace this] · toast: Replaced. Check the marked words. |
| Legend | Will be replaced |
| Select hint | Drag across any words on the pages to replace them, like selecting text anywhere else. Details like “the only bakery in town” can identify someone too. |
| View switch | Pages show: Real text · What the AI sees |
| List heading | What gets replaced · 7 items |
| List note | Shown on this screen only. Ticked rows are marked on the pages. Click a row to tick or untick it. |
| Row | Person 1 · Karim Benali · 2 places |
| Name variant | “Ms Jones” in 14.5 looks like Sarah Jones (Person 2). · [Same person] [Different person] · toasts: Both are Person 2 · “Ms Jones” is Person 3 |
| Kept note | Kept: amounts, dates, durations, roles like “the Developer”, and England and Wales in the governing-law clause. |
| Private mode | The switch, labelled Private mode for this review · Only providers that don't keep your contract. · the knob shows a bar when on and a ring when off · toasts: Private mode on · Private mode off |
| Private off warning | Private mode is off. The contract goes to AI models that may keep it. Names and addresses are still replaced. Turn it back on unless you're sure. |
| Summary | 929 words go to [service], with 7 details replaced: 2 people, 1 company, 2 addresses, 1 email and 1 ID number. |
| Caution | The check can miss things. Look over the marked words. |
| Time | About 3 minutes |
| Offline (new) | Sending for review needs the internet. Your draft is saved. |
| Footer | [Back to party details] [Send for review] |
| Refusals (owner, 19 Dec 2026) | `keep_party`: Item [row] comes from the party details, so it's always replaced. · `bad_row`: There is no item [row] in the list. · `same_kind`: Items [first] and [second] are different kinds, so they can't be joined. Join two items of the same kind. · `same_row`: Both are the same item. Pick two different items. · `split_one`: Item [row] has only one name, so it can't be split. Pick an item with two names or more. · `bad_variant`: Item [row] has no such name. · `add_empty`: No words were typed, so nothing changed. Type the words to replace. · `add_not_found`: Those words aren't in the contract, so nothing changed. Type them as the contract writes them. · `add_already`: Those words are already replaced, so nothing changed. · `bad_kept_row`: The list changed while you were looking at it. Check it again. · `confirm_stale`: The list changed while you were looking at it. Check it again, then start the review. · `party_needs_name`: Each party needs a name. Add the name the contract uses. |

### 4.6 Review running (`running.html`)

| Element | Copy |
| --- | --- |
| Stages | 1 Reading the pages · 2 Matching clauses · 3 Judging the labels · 4 Writing the notes. A status pie beside the title fills as the review runs. Under the title, the small step that is running: Reading the pages: Linking references and defined terms · Matching clauses: Matching clauses to positions, Pulling out the quotes and values · Judging the labels: Judging the wording · Writing the notes: Writing the explanations, Sorting the not-covered parts. (The stepper in the bar shows Contract, Contract check and Privacy check done, and Review current.) |
| Steps to stages (owner, 19 Dec 2026) | The page maps each engine step to one stage: `read`, `split`, `links`, `find`, `group`, `anonymise` and `sent_text` to Reading the pages (`links` shows Linking references and defined terms) · `match` to Matching clauses (small line: Matching clauses to positions) · `extract` to Matching clauses (small line: Pulling out the quotes and values) · `judge` to Judging the labels (small line: Judging the wording) · `text` and `types` to Writing the notes. |
| Failure codes to states (owner, 19 Dec 2026) | `invalid_api_key` to Wrong key · `no_credit` to No credit · `network_unavailable` to No internet · `service_failed` to Service failed (owner, 27 Dec 2026) · `no_private_model` to No private model · `rate_limited` to Rate limit, no wait time (the event does not carry the wait; the wait-time words wait for a later stage) · `review_cancelled` goes to Home · any other code opens the error page with that code. |
| Progress | Step 1 of 4 · Reading the pages · About 4 min left |
| Progress, later steps | Step [n] of 4 · [stage] · About [n] min left · last minute: Under a minute left. The prototype plays one review through the four steps and then shows Done; `?state=step-1` holds it still. |
| Log lines | Read 5 pages. · Found 65 clauses. · Matched all 65 clauses to 11 positions. · Judged the labels for 11 positions. · Wrote the explanations and sorted the not-covered parts. · Finished. |
| Private mode (footer) | There is no switch on this screen (owner, 15 Nov 2026). Footer, on: Private mode is on. Providers don't keep your contract if you've turned off Safety Retention in OpenRouter, except for legally required safety screening. Footer, off: Private mode is off. The contract goes to AI models that may keep it. · [Turn private mode off…] in the No private model state · Change models in Settings |
| Reading log | Reading log · Hide finished lines · Show finished lines · other stop lines: Matched 12 of 65 clauses to positions. · Judged 6 of 11 positions. · Stopped at step 3. Credit ran out. · Stopped at step 3. No private-mode model was available. |
| Leave note | You can leave this screen. Closing the app pauses the review, and Resume picks up from the first unfinished step. There is no “Run in background” button: Home and the window tabs already leave the screen. |
| Wrong key | Interrupted at step 2 of 4 · Matching clauses · [service] turned down your key. Check it in Settings, then resume. · [Open key settings] [Resume] · log: Stopped at step 2. OpenRouter turned down the key. |
| Interrupted progress | Interrupted at step [n] of 4 · [stage] · Paused · footer: Paused |
| No internet | The internet dropped at step 2. Resume picks up from the first unfinished step. · log: Stopped at step 2. The internet dropped. |
| Service failed (owner, 27 Dec 2026) | The AI service has a problem at step [n]. Nothing done so far is lost. Try again in a few minutes. Resume picks up from the first unfinished step. · [Resume] · log: Stopped at step [n]. The AI service has a problem. |
| No credit | Your [service] credit ran out at step 3. Add credit, then resume. Nothing done so far is lost. · [Add credit (opens in your browser)] |
| Rate limit, with a wait time | Interrupted at step 2 of 4 · Matching clauses · The AI service is busy, or your key's limit is reached. It asked for a wait of 30 seconds. Resume picks up from the first unfinished step, and finished steps aren't paid for again. · [Resume] · log: Stopped at step 2. The AI service asked for a wait of 30 seconds. |
| Rate limit, no wait time | The AI service is busy, or your key's limit is reached. It gave no wait time, so try again in a minute. Resume picks up from the first unfinished step, and finished steps aren't paid for again. · [Resume] · log: Stopped at step 2. The AI service is busy. |
| No private model | No private-mode model is available for step 3 right now. Wait and resume, or turn private mode off for this review. · [Turn private mode off…] · [Resume] · after Turn off: the button is hidden and the footer reads Private mode is off. The contract goes to AI models that may keep it. Resume stays. |
| Done | Your review is ready · Took 4 min · [Open the review] |
| Cancel dialog | Cancel this review? · Finished steps are kept, so you won't pay for them again. · Keep running / Cancel review |
| Private off dialog | Turn private mode off for this review? · The contract goes to AI models that may keep it. Names and addresses are still replaced. · Cancel / Turn off. Turning private mode on again is one click and asks nothing. One toast follows the switch: Private mode on · Private mode off. The dialog is on the Privacy check, and on the running screen after “Turn private mode off…”. |

### 4.7 Review (`review.html`)

**Top bar and banners**

| Element | Copy |
| --- | --- |
| Title | [review name] · [playbook] · playbook as of 5 Nov, 10:31 |
| Actions | Back to reviews (icon label) · More actions (icon label), a menu: Search commands · Ctrl+K · Suggestions · Models · Re-run… · Start over…. Output is a button beside the menu, not in it. Rewrite is in the detail, as “Rewrite this clause”. The bar has no status text: “Ready to check” and “Done” belong to Home (4.2). |
| Practice banner | Practice review · One label here is wrong on purpose. Find it, open it and fix it. Real reviews work the same way. [Start a real review] |
| Mixed private mode (banner, stage 12d) | Two forms. (a) When every stage is all on or all off: Mixed: [on] ran in private mode, [off] didn't. [on] and [off] are “step 2” or “steps 1, 3 and 4”, the stage numbers of 4.6. (b) When one stage has steps in both modes: Private mode: On for some steps, off for others. No banner when every step ran in one mode. |
| Playbook changed | Your playbook changed after this review ran. The labels use the old limits. [Re-run] · The review shows at most one of this banner and the practice banner. The Mixed private mode banner can stand beside either of them. |
| Read first: unedited starter | Row: Example playbook, unedited. It opens in the column: Example playbook, unedited · This review uses the example playbook, unedited. Its limits are examples, not yours. · [Make the limits yours] [Got it] · [All labels] |
| Read first: hidden text | Row: 1 piece of hidden text (more than one: [n] pieces of hidden text). It opens in the column: 1 piece of hidden text · This contract contains hidden text (outlined in the contract). It may be trying to fool this review. · [Show me] · [All labels]. When no piece has a mark on the page, such as a Word comment or a hidden page header: This contract contains hidden text. It may be trying to fool this review. · [Got it] · [All labels] (S12D-M4-T10) |
| Read first: unloaded document | Row: Master Agreement not loaded. A click opens the dialog “Master Agreement” isn't loaded (see Dialogs), and its “Got it” counts as read. |
| Read first (replaces the chips) | Heading: Read first. One row for each of the three warnings that can change every result: hidden text, an unloaded document, an unedited starter playbook. A row has an icon, the short name, a tick slot and a chevron. After its action (“Show me”, “Got it”) the row turns faint and gets a tick, and it still opens. “Make the limits yours” leaves the screen, so it doesn't count as a read. “Re-run” is not a read action. |
| Law line, one | This contract follows England and Wales law. If there's a dispute, England and Wales law settles it. (A small faint line at the end of the Labels list.) |
| Law line, two | This contract names two places' law: England and Wales in clause 14.6, and Algeria in clause 2.1. Ask which one applies before you sign. |
| Law line, none | This contract doesn't say which place's law applies. If there's a dispute, the two sides could argue over it. Ask for a governing-law clause. |
| Law line, three or more places | This contract names several places' law: England and Wales in clause 14.6, Algeria in clause 2.1, and France in clause 18.2. Ask which one applies before you sign. (Every place that is named, with the first clause of each. The same place in two clauses counts once.) |
| Law line, one clause not confirmed | Clause 14.6 appears to say which place's law applies, but the app couldn't confirm the place. Read that clause before you sign. (This replaces the "none" line when a clause is found but its place is not confirmed.) |
| Law line, several clauses not confirmed | Clause 14.6 and clause 18.2 appear to say which place's law applies, but the app couldn't confirm the place. Read each of those clauses before you sign. |
| Law line, one confirmed, one not | Clause 14.6 names England and Wales law. Clause 18.2 also appears to say which place's law applies, but the app couldn't confirm the place. Read both clauses before you sign. (With more clauses: "Read each of those clauses before you sign." A clause with no number is "a clause with no number".) |
| Private mode | The review has no switch (owner, 15 Nov 2026); the switch is only on the privacy check (see 4.6 for the dialog and toasts). When steps ran with different settings (`?state=mixed`), a banner says: Mixed: steps 1 and 2 ran in private mode, steps 3 and 4 didn't. |

**Labels list and checking card**

| Element | Copy |
| --- | --- |
| Group headings (count positions) | Walk-away [n] · Unsure [n] · [n] pencilled in (next to Unsure) · Acceptable [n] · [n] in Missing (next to Acceptable) · Preferred [n]. Each heading is the stamp, the count (faint) and a `?` that shows on hover and focus. “· 1 pencilled in” is hidden text for screen readers. A row is a pin, the position's title and “§ 5.4” at the right, with no stamp, no line between rows and no tick. A row's accessible name starts with the position: “Position 5 · Revision rounds”. The Missing tab has one heading (Acceptable · 3), not a stamp on every row. The count of parts not covered is in the Not covered tab. |
| Label definitions (?) | Preferred: The clause gives you at least what your playbook says you want. · Acceptable: Not as good as preferred, but inside the limit you set in your playbook. · Walk-away: Past the limit you set in your playbook. Ask for a change before you sign. · Unsure: The wording is too unclear to label, or the quote couldn't be confirmed. The app always says why. You decide. · Help uses the same four definitions. |
| Counter | A small pie, then: 2 of 11 positions checked. The same pie, larger, is before the review's title in the bar, and a small one is in the review's window tab. The pie has no words; the counter text is read out. |
| Positions done | Every position is checked (the pie is a full disc with a check) · To finish, read the not-covered parts, then tick the box in Not covered. · toast, when the last detail is decided: Every position is checked. `?state=all-checked` shows this. |
| Done | Done. Every position is checked and you've read the rest. (counter) · You can write the message now. (note under it) |
| Next | Next unchecked · J (in the counter line, and in the head of each detail) |
| Unsure-heavy | More than half of these labels are unsure. That usually means the wording is vague, or your playbook suits a different kind of contract. Read the unsure ones first: each says what it couldn't decide. |
| Tabs | Labels [n] · Not covered [n] · Missing [n] |
| Not-covered tick | I've read the 37 not-covered parts |
| Not-covered row | § 2.2 · **Start, length and renewal** · “This Agreement renews automatically for further 12-month periods…” (the clause type in bold, then the clause's own first line in quotes; no AI-written sentence) |
| Not-covered clause types | Parties · Start, length and renewal · Scope of work · Deadlines and delays · Approval of work · How the work is done · Changes to the deal · Fees and price terms · Expenses and tax · What the other side provides · Ownership, credit and publicity · Existing tools and materials · Confidentiality · Hiring staff and working for others · Quality and promises · Liability and indemnity · Insurance · Ending and handing things back · Data protection · Transferring the contract · Notices · Disputes and governing law · Which document wins if they clash · Other standard terms · Something else. The closed list of 25 is `cli/starters/clause_types.toml` (ADR 0011); only the owner edits it. |
| Searched, nothing found (Missing tab) | Searched, nothing found · [n] · Your playbook is happy when these aren't in the contract, so they need no action. Open one to check the search. |
| Pin names | Read aloud as “Label 4: Walk-away, not checked” and, once decided, “Label 4: Walk-away, checked”. The list row says “, not checked” or “, checked” in hidden text. The pin on the page and the pin in the list fill in once the label is decided. |
| Pages | Pages (the button at the left of the viewer bar, which shows or hides the thumbnails; also the label of the list of thumbnails) |
| Find | Find · Ctrl+F (the box at the right of the viewer bar) · Enter goes to the next clause with the words, and starts again after the last · No match in this contract (toast, nothing moves) |

**Detail** (one per position, shown in the right column in place of the list; the sample's wording shown)

*Who writes the words.* For number and yes/no labels, code builds every sentence from templates and checked numbers. For words labels, which the AI judged and which are pencilled, the AI writes the reason, the two readings and the question to ask. That text passes the scans and carries the AI wording line. An AI sentence may not name a label other than the one code names in its heading, and may not state an acceptable limit. “Written by” is one of code, AI or user (ADR 0011, ADR 0016). The code sentences live in `checking/templates/panel.toml`, and they equal the sentences of the Detail table below.

*Order.* The head comes first: “All labels”, “Next unchecked” with J, and the title. Then the quote, the stamp and the lead sentence, which sit together in one card. After the card come the other-level and question blocks, “What to check”, and the decision. The source line, the level matched and the evidence trail sit inside “More”.

| Element | Copy | Written by |
| --- | --- | --- |
| Head | All labels (Escape does the same) · Next unchecked · J · the title below | code |
| Title | Position [n] · [position name] | code |
| Quote | § 5.4 · Charges and payment, then the clause's words with the exact words marked | code (the contract's own words) |
| Lead, walk-away | This one is a walk-away. You'd wait 60 days to be paid; your limit is 30. | code |
| Lead, acceptable | This one is acceptable by your playbook. You get a quarter of the fee when you sign. It isn't what you'd prefer, but it's inside your limit. | code |
| Lead, preferred | This one meets your preferred level. Extra work has to be agreed first, and you're paid by the hour for it. | code |
| Lead, unsure | This one is unsure. “Reasonable” has no number, so it can't be checked against your limit. | code |
| Lead, missing | The contract doesn't mention this. Nothing charges the Agency for paying late, and your playbook says that's acceptable. A late payer loses nothing by waiting. | code |
| Lead, conditional yes | Yes, but only with a condition. You can show the work, but only if the Agency agrees in writing first. They could say no. | code |
| Lead, conditional yes, acceptable | Yes, but only with a condition. Your playbook accepts a no here, so this one is acceptable. | code |
| Lead, conditional yes, preferred | Yes, with a condition. Check that the condition fits how you work. | code |
| Lead, missing, a clause comes near | The contract doesn't seem to cover this. Clause 6 comes near it, but doesn't answer the point. | code |
| Note, clear number, unloaded document | A document this contract refers to isn't loaded. It could change this number. | code |
| Note, found clauses that don't set a words label | Clauses 9.3 and 12.3 also matched, but didn't set this label. Read them: an exception can change the result. · Clause 9.3 also matched, but didn't set this label. Read it: an exception can change the result. | code |
| Note, an exception inside the clause that set a words label | Clause 9.1 also has an exception. Read it: an exception can change the result. | code |
| Pencilled in | Pencilled in: judged from the wording, not a number. | code (fixed line) |
| Reason, words position | The cap is the fees paid. But “except as set out in the Master Agreement” can change it, and that document isn't loaded. · Shown in the block that ends with the AI wording line. | AI |
| Source line (inside More) | Walk-away by your playbook: payment is 60 days, your limit is 30. · An unsure label has no “by your playbook”, because the playbook's limit didn't produce it: “Unsure: the cap depends on a document that isn't loaded.” | code |
| Starter source line (new, inside More) | Walk-away by the example playbook: payment is 60 days, the example limit is 30. | code |
| Other level | Why it could be walk-away (heading, code) · If the Agency decides what's reasonable, the rounds have no limit, and unlimited is the worst value. | heading code; sentence code on a number or yes/no position, AI on a words position |
| Other level, words position | Why it could be preferred (heading, code) · If the Master Agreement doesn't change the cap, the fees-paid cap in 11.1 stands. (The level is named only by the heading.) | heading code; sentence AI |
| Readings | Reading 1: a small number of rounds, decided together. · Reading 2: as many rounds as the Agency asks for. · Ends with the AI wording line. | AI |
| Question | Question to ask: “Can we agree that 2 rounds of revisions are included, and extra rounds are paid at the hourly rate?” · On a words position: “Can you send the Master Agreement, and confirm it doesn't raise the Developer's liability above the fees paid?” · Conditional yes: “Can we agree consent won't be refused without a good reason?” | AI, except a conditional yes (code) |
| Conflict | These clauses disagree. Ask which applies. | code |
| Range | 14.3 gives a range. The worse end was used. · On an unsure value: 14.3 gives a range. | code |
| Quote failed | This one is unsure. The quote found doesn't match the contract word for word, so it isn't used. · Couldn't confirm the wording. Check 12.2 yourself. · Unsure: asked twice, and both times the AI's quote wasn't in the contract. | code |
| Searches disagreed | This one is unsure. One search found wording about this in 9.2, and a second check didn't agree. · The searches disagreed about 9.2. Read it yourself. · Unsure: a clause may cover this position, but it couldn't be confirmed. · What to check: Read 9.2. Does it limit who you can work for? | code |
| Unsure, both answers no | Unsure: asked twice, with different wording, and both times the answer was no. | code |
| Quote not marked on the page | These words are in the contract, but they couldn't be marked on the page. Find them in 5.4. · (the label is kept) · trail: Clause · not marked on the page | code |
| Unreadable text | Unsure: this wording sits in text the app couldn't read. Check [clause] yourself. | code |
| Look-alike letters | This one is unsure. A word here has a letter from another alphabet that looks like an English one, so the quote may not say what it seems to. Check it yourself. · Unsure: this wording has a letter from another alphabet that looks like an English one. | code |
| Searched, nothing found | The contract doesn't mention this, and your playbook prefers it that way. No wording about it was found. · Where it was searched · Every clause was read for this position, twice: once position by position, and once clause by clause. · Words looked for: compete, competing, restrictive covenant, solicit, exclusivity. · A search can miss a clause. This doesn't prove the contract has no non-compete. · Preferred by your playbook: nothing was found, and you set missing to preferred. · Nothing found. Is it really not there? · [Looks right] [Change it] | code |
| Searched, nothing found, no word list | No word list was used for this position. Every clause was read for it, twice: once position by position, and once clause by clause. | code |
| AI wording line | Every quote and number was checked against the contract; the wording was written by AI. · Shown under every block of text the AI wrote: the reason, the other-level sentence, the readings and the question on a words position, an AI rewrite of a clause, an AI rewrite of the message. Text the app built itself carries no line, so it is on no number or yes/no panel. The short tag “Written with AI” stays on suggestions. | code (fixed line) |
| Unloaded doc | Document · Not loaded · Refers to a document that isn't loaded: Master Agreement | code |
| Trail heading (inside More) | Evidence trail | code |
| What to check | What to check: Does the quote say you're paid within 60 days of the invoice date? | code |
| What to check, pencilled | One question, then the line from Spec 4.4: What to check: Does the quote cap your liability at the fees, with nothing that overrides it? · If you're not sure, choose Change it, then Unsure. | code |
| Decision (walk-away) | Read 5.4 on the page. Is this right? · 1 Yes, it's a walk-away · Kept. Goes into the message. · 2 No, change the label… · Opens Change it. · 3 Doesn't matter for this deal · Kept. Left out of the message. · Keys 1, 2 and 3 act on the open detail only. Deciding ticks the row and opens the next unchecked label. | code |
| Decision (unsure) | Read 3.2 on the page. What do you want to do? · 1 Ask about it · Kept. Goes into the message. · 2 Change the label… · Opens Change it. · 3 Doesn't matter for this deal · Kept. Left out of the message. (The answers are actions, not yes or no, because the question isn't yes or no.) | code |
| Decision (others) | [Looks right] [Change it] · toast: Checked | code |
| Detail links | Show on the page: scrolls the contract to the clause, and the column stays as it is · Rewrite this clause · Add this clause (Missing items) | code |
| Note | Add a note (a link that reveals the field) · Note (field label) · Add a note (optional) (placeholder) | user |
| More | More: the source line, the level matched, the longer explanation, then the evidence trail | code |

**Dialogs**

| Dialog | Copy | Written by |
| --- | --- | --- |
| Change it | Change label · § [n] · [position] · Tool label · Your label · New label · Note · History: Tool label Walk-away · your label Unsure · Cancel / Save · toasts: Saved. Your label: Unsure · Back to tool label, unchecked | code; the note: user |
| Rewrite | Rewrite § [n] · [Write it yourself] [Ask AI] · The AI aims for the preferred level of every position this clause affects: [positions]. · Instruction (optional) · Before / After · Removed words are struck through. Added words are highlighted. · [the AI wording line] under the After text · Information only. Doesn't change the counter or the review status. · On the After card: [Edit] [Copy] · In the footer: [Regenerate] [Cancel] [Use as suggestion] · toasts: Copied · Regenerated · Saved as a suggestion · (There is no “Add to message”: a suggestion goes into the message from Suggestions.) | code; the After text: AI (or user, after Write it yourself or Edit) |
| Rewrite, new details | Before the re-check, known names and addresses are swapped for placeholders. No new personal details found. · With one or more (both rewrite dialogs): New personal details: [items]. If you confirm, the AI gets a placeholder for each one, never the words themselves. · [Confirm] | code |
| Rewrite, wording lost | This new wording was lost. Rewrite the clause again. | code |
| Rewrite failed | The new wording didn't pass the quote check, so it can't be labelled. You can still save it, as unsure. · [Save as unsure] · toast: Saved as an unsure suggestion | code |
| Rewrite, clause gone | This clause isn't in the contract any more. Open the review again. | code |
| Rewrite, hidden text | This clause has hidden text, so the rewrite can't be checked. Read it yourself. | code |
| Rewrite, no position | No position in your playbook covers this clause, so there is nothing to aim the rewrite at. | code |
| Rewrite, reply unreadable (stage 12d, S12D-M3-T5) | The AI service sent a reply that the app couldn't read. Try again. · shown in the dialog, after two unreadable replies | code |
| Add this clause (Missing item, stage 12d, S12D-M3-T5) | Missing tab: [Add this clause] beside each point whose missing level is not preferred. Nothing shows on a point whose missing level is preferred. · Dialog title: Add a clause: [topic] · Under the title: The contract doesn't mention this. The AI aims for the preferred level of your playbook. · No “Before” side. The same buttons as a rewrite: [Write it yourself] [Ask AI] [Rewrite] [Cancel] [Use as suggestion] [Save as unsure] · Refused: The contract mentions this, so there is nothing to add. Rewrite the clause instead. · Saved clause, under its point: its text, its level (Position [n]: [level]), Written with AI or Written by you · label is information only, then Unsure or Not re-checked when that applies, [Edit] [Remove] · Unsure, when the contract mentions the point now: The contract mentions this now, so the clause may not be needed. · [Remove] opens Remove this suggestion? (the same dialog) · A saved clause whose point is no longer missing stays under the list, with its topic (when it has one), and has no [Edit]. · A new clause reuses the words of a suggestion for its buttons, toasts and dialogs: Rewrite, Use as suggestion, Save as unsure, Saved as a suggestion, Suggestion removed, Remove this suggestion? | code; the text: AI or user |
| Rewrite, sample After wording (draft for the owner, 15 Nov 2026) | Each After is one sentence, written by the AI in the product and checked by code. Samples for the prototype, with the starter playbook's preferred limits only: 3.2 “The Developer will make up to 2 rounds of revisions to the Deliverables at the Agency's request.” · 5.2 “The Agency will pay 50% of the total Charges on signing this Agreement.” · 4.1 “Work outside Schedule 1 must be agreed in writing first and will be paid extra at the hourly rate of £45.” · 7.1 “All work created under this Agreement is a work made for hire and belongs to the Agency once it has paid for the work in full.” · 9.1 “After this Agreement ends, the Developer may provide similar services to any customer of the Agency.” · 11.1 “The Developer's total liability is capped at the fees paid under this Agreement.” · 12.2 “If the Agency ends this Agreement, it will pay for the work done so far.” · New clause, position 7b: “If the Agency does not pay in full, the Developer may reuse and resell the work.” · New clause, position 8: “The Developer may show the Deliverables in a portfolio.” | AI |
| Suggestions | Suggestions · [n] · One per clause. The original file is never changed. Suggestions go in the message you send. · Written with AI · label is information only · Written by you · label is information only · then Unsure when the re-check was unsure, or Not re-checked when none has run · [Edit] [Remove] | code; each suggestion: AI or user, as its line says |
| Remove suggestion | Remove this suggestion? · It won't go in the message. The clause in the contract is unchanged. · Cancel / Remove · toast: Suggestion removed | code |
| Link warning | Open a link from the contract? · This link comes from the contract, so it may not be safe. It opens in your browser, outside Clause Tracer. · [address] · Cancel / Open link · toast: Opened in your browser | code |
| Re-run | Re-run this review? · Uses your playbook as it is now, asks again which party is yours, and keeps your privacy check. Labels and notes stay for positions whose levels didn't change. · Cancel / Re-run · Until the window asks which party is yours: Uses your playbook as it is now and keeps your privacy check. Labels and notes stay for positions whose levels didn't change. (S12D-M4-T10) | code |
| Start over | Start over with this contract? · Makes a new review from the same file. This review stays in your list, so nothing is lost. · Cancel / Start over | code |
| Unloaded document | “Master Agreement” isn't loaded · This contract refers to it, and it can change any result here, such as the liability cap. Ask the other side for it and read it before you sign. · Got it | code |
| Models | Models · Step / Model · Match · Extract · Judge words positions · Explain (the same step names as Settings) · [Change in Settings] · Close | code |
| Practice answer | Practice review · Position 10 · My liability is capped · You found it. This label was wrong: § 11.1 says your liability is unlimited, so it should be Walk-away, not Preferred. With no cap you could owe far more than the whole fee. · Real reviews can be wrong too, so always read the clause. · Your position: your liability is capped at the fees paid · Tool label / It should be · [Change it to Walk-away] [Back to the practice review] · toast: Changed to Walk-away. (“You found it.” is a fact, so it stays; the toast has no praise.) | code |

### 4.8 Output (`output.html`)

| Element | Copy | Written by |
| --- | --- | --- |
| Title | Output · [review name] | code |
| Type | Message · Report · Both | code |
| Unchecked warning | Notice: 9 positions aren't checked yet. · [What this means] [Go back and check] · Dialog: 9 positions aren't checked yet · Unchecked items are marked in the report and the checklist, never in the message. · [Go back and check] [Continue anyway] · toast: Continuing with unchecked positions | code |
| Legal line | Not legal advice. Check every result yourself. | code |
| Message fields | To · From · Tone: Friendly · Formal | code; the To, From and tone values: user (prefilled from the contract). To: “Sarah Jones, Brightline Studio Ltd”, from a line such as “Signed for and on behalf of [company] by [name], [title]” · From: “Karim Benali” · Empty when the app is not sure |
| Ask for | Ask for · One line for each issue. Tick a line to send it, untick it to leave it out. · unticked suffix: Left out | code |
| Ask-for line | Code builds each line from fixed wording that fits the kind of line and the position type, with the user's own playbook words (the topic, and the preferred limit, answer or wording). A number: “[topic] ([clause]): could this be [preferred limit] or less?” (“or more” where higher is better; no “or less” when the limit is 0) · A yes/no, asking for the answer that has the better level: “[topic] ([clause]): could the answer be [yes or no]?” · A words position: “[topic] ([clause]): could this be changed to ‘[preferred wording]’?” · Unsure: “[topic] ([clause]): could you confirm how this applies?” · Nothing found: “[topic]: the contract doesn't say. Could this be [preferred]?” (yes/no: “Could the answer be [yes or no]?”) · A document not loaded: “[topic] ([clause]): could you send the [document], which this refers to?” · With no clause number, the “([clause])” is left out. Examples: Days until I'm paid, from invoice date (clause 5.4): could this be 15 days or less? · Paid for work done if the other side cancels (clause 12.2): could the answer be yes? · Upfront deposit (clause 5.2): could this be 50 percent or more? · Revision rounds included (clause 3.2): could you confirm how this applies? · My liability is capped (clause 11.1): could you send the Master Agreement, which this refers to? · Late payment fee exists: the contract doesn't say. Could the answer be yes? | code (templates and the user's playbook words, ADR 0011) |
| Suggestion line | Code builds the line from fixed wording and the new wording of a clause that the user asked the AI to rewrite. The new wording stands between ‘ and ’. The “Rewrite with AI” check keeps it exactly as it is. “[topic] ([clause]): could we use this wording instead? ‘[new wording]’” · With no clause number, the “([clause])” is left out. Example: Days until I'm paid, from invoice date (clause 5.4): could we use this wording instead? ‘Invoices are paid within 15 days of the invoice date.’ | code (templates, with the checked new wording) |
| Greeting and sign-off (owner, 15 Nov 2026) | Friendly: “Hi [first name],” and “Thanks,” · Formal: “Dear [full name],” and “Kind regards,” · With ticked lines, the line after the greeting is “Thanks for sending the [contract name]. Before I sign, could we look at a few points?” With no ticked lines: only the greeting, “Thanks for sending the [contract name].” and the sign-off. With no contract name: “Thanks for sending the contract.” | code |
| Nothing to ask | Nothing to ask for from your playbook. This only means the contract matches your playbook. It doesn't mean it's safe to sign. | code |
| Message | Message · Contains your wording only, no placeholders. · Saved with the review. · [Rewrite with AI] [Regenerate] [Copy message] · toasts: Message regenerated · Copied | code, from the ticked lines; the user’s own edits: user. “Contains your wording only, no placeholders.” shows only when the text has no placeholder left |
| Rewrite with AI | Rewrite with AI · The message was built from your ticked lines. The AI can reword it. The points, quotes and numbers stay the same. · Before / After · Removed words are struck through. Added words are highlighted. · [the AI wording line] · Only the message text is sent, with names swapped for placeholders. Your acceptable limits are never sent. · [Keep the current message] [Use the rewrite] · toast: Message rewritten | AI (the rewritten text); code (the rest) |
| Rewrite with AI, sample | Before: “Thanks for sending the development agreement. Before I sign, could we look at a few points?” · After: “Thanks for sending the agreement. Before I sign, could we look at a few points?” · A sample rewrite changes tone only. It adds no point, motive or number. | AI |
| Labels changed | Labels changed since this message · Regenerate to use the new labels. This replaces your current text. · [Keep this message] [Regenerate] · toasts: Message kept · Message regenerated | code |
| Message rewrite failed | The rewrite didn't pass the check. The message stays as it is. | code |
| Message, new personal details | [n] new personal details. Check them on the Review screen first. | code |
| Report options | Summary · Full contract · Include your notes | code |
| Report preview | Review report · Asked for · Not checked yet: 9. | code; notes the user wrote: user |
| Report summary (Spec 4.7, owner 15 Nov 2026) | Review report · [review name] · Playbook “[name]”, as of [date, time] · Private mode: [On, Off, or “On for some steps, off for others” when the steps ran in both modes, as the review ran] · Counts line: Walk-away 3 · Unsure 3 · Acceptable 4 · Preferred 1 · Each label: [position] · § [clause] · [label word] · “[quote]” · [the why, word for word as on the Review screen] · Missing · [n]: [position] · [what is missing and why it matters, as on the Review screen] · Not covered · [n] parts, one line per clause type | code |
| Report footer (owner, 15 Nov 2026) | On the report and on the Both tab, under the page: Private mode: On (or Off, as the review ran, or “On for some steps, off for others” when the steps ran in both modes) · Not legal advice. Check every result yourself. | code |
| Report items (owner, 18 Dec 2026) | Not checked yet: [n]. · Each item: [position] · § [clause] · [label word] ([pencilled] when the AI judged it) · Not checked (when it has no decision) · “[quote]” · [the why] · then one line for the decision: You checked this label and kept it. · You checked this label: ask about it. · You checked this label: it doesn't matter for this deal. · You changed this to [label]. · Your note: [text] (only when notes are included). Missing and Not covered headings: Missing · [n] · Not covered · [n]. The words work for a count of 1. | code; notes: user |
| Report AI line (owner, 18 Dec 2026) | Parts of this report were written by AI. Every quote and number from the contract was checked. · Shown once under the title and on every page above the footer. It shows only when the report holds a pencilled label, an AI-written reason or an AI-written suggestion. The report also carries the written-by mark in its file data (ADR 0016) | code (fixed line) |
| Report suggestions (owner, 18 Dec 2026) | Suggestions · § [clause]: [new wording] (without the clause number: [new wording]) · then Unsure when the re-check was unsure, or Not re-checked when none has run | code; new wording: AI or user |
| Report full contract (owner, 18 Dec 2026) | Full contract · each line of the contract, with the quotes the labels rest on highlighted, and [n] after each quote · Labels · [n] [position] · [label word] (pencilled when the AI judged it) · not marked in the text (when no quote of that label is marked) | code |
| Both tab | Edit the text on the Message tab. · Summary of the six points asked for, with the review labels. Includes your notes only when you turn that on. · [Open the report] | code |
| Save PDF | Save report as PDF · notice: This PDF isn't encrypted, and auto-delete won't remove it. It has your contract text and real names. · Cancel / Save PDF · footer: Saved with the review. · toast: Saved | code |

### 4.9 Playbooks (`playbooks.html`)

| Element | Copy |
| --- | --- |
| Heading | Playbooks |
| Intro | The positions you want in a contract. Each review keeps its own copy, so editing a playbook never changes past reviews. |
| Actions | Create blank · Copy a starter · Import · Search positions |
| Filter | All customers · None · [customer] · toasts: Showing playbooks for every customer · Showing playbooks with no customer · Showing playbooks for [customer] |
| Card | Side · Customer · Positions · Used by 4 reviews · Used by 1 review · edited 2 Nov · Not used by any review |
| No match (owner 15 Nov 2026) | No playbooks match “[search text]”. |
| Card actions | Edit · Duplicate · Export · Delete · toasts: Copy made · Exported as [file].ctplaybook |
| Starter card | Want a place to start? The freelancer starter has 11 example positions. Copy it, then make the limits yours. · Starter · Freelancer receiving a service agreement · read-only · [Preview starter] |
| Import failed | That file isn't a Clause Tracer playbook, so it can't be imported. Playbook files end in .ctplaybook. · [Choose another file] |
| Delete, used | Delete “[name]”? · 4 reviews use this playbook. Those reviews keep their own copy and won't change. You can't re-run them. This can't be undone. · Cancel / Delete playbook · toast: Playbook deleted |
| Delete, used by 1 review | Delete “[name]”? · 1 review uses this playbook. That review keeps its own copy and won't change. You can't re-run it. This can't be undone. · Cancel / Delete playbook · toast: Playbook deleted |
| Delete, unused | Delete “[name]”? · No reviews use this playbook. This can't be undone. |

### 4.10 Starter preview (`starter-preview.html`)

| Element | Copy |
| --- | --- |
| Heading | Freelancer receiving a service agreement |
| Line | Starter · side: service provider · example positions, edit them for your situation. |
| Read-only note | These are examples, so you can't change them here. Copy them, then make the limits yours. |
| Wording note | Reviews that use an unedited copy say “by the example playbook”. |
| Columns | # · Position · Type · Preferred · Acceptable · Walk-away · Missing |
| Notes prefix | Why this matters: |
| Button | Copy to your playbooks |

The eleven starter positions and their "why this matters" notes are in Spec 7; they're in the user's voice on purpose.

### 4.11 Import preview (`import-preview.html`)

| Element | Copy |
| --- | --- |
| Heading | Import “[file name]”? |
| Line | [playbook] · side: [side] · [n] positions |
| Warning | This file came from someone else. Read every position before you import it. |
| Duplicate | You already have “[name]”, so this one is saved as “[name] (imported)”. |
| Buttons | Cancel / Import · toast: Imported |

### 4.12 Playbook editor (`playbook-editor.html`)

| Element | Copy |
| --- | --- |
| Header | [playbook name] · Unsaved changes · [Save] · toast: Saved |
| Details | Name · Side · Customer (None) |
| List | Positions · [n] · [Add] · Drag position [n] to reorder · Delete position [n] |
| Starter copy note | Copied to your playbooks. These are example positions, so make the limits yours. Until you do, reviews say “by the example playbook”. |
| Position form | Position [n] · Topic · Type: Number · Yes/no · Words |
| Number | Unit (days, %, months, rounds) · Direction: Lower is better · Higher is better · At or under · [unit], 0 or more (percentages 0 to 100) · Everything beyond Acceptable · Filled in from Acceptable |
| Missing level | If the contract says nothing · The level used when no clause matches |
| Yes/no | If the answer is yes · Must be better than the no level · If no, unclear or missing · Missing always counts as no, so there is no separate missing level · Reads as: Yes counts as Preferred · No, unclear or missing counts as Acceptable |
| Words | Preferred reads as · Acceptable reads as · Walk-away reads as · placeholder: Describe this level in a sentence |
| Why this matters | Why this matters to me (optional) · Never exported. Only sent to the AI if you turn that on in Settings. |
| Validation (new) | Acceptable has to be [more than / less than] [value], the preferred limit. (“more than” when lower is better, “less than” when higher is better. [value] is the Preferred number.) · Enter a number of 0 or more. (percentages: Enter a number from 0 to 100.) · Give the position a topic. · Describe this level in a sentence. · The yes level must be better than the no level. · Each line starts with its position: Position [n]: [text] · For the playbook itself: Enter a name. · Enter a side. · Add a position. |
| Blank playbook (new) | New playbook · Not saved yet · Name placeholder: For example, Design retainer · Side placeholder: For example, service provider · Topic placeholder: For example, Days until I'm paid, from invoice date · Untitled position · Note placeholder: Optional. A line to remind you why you set this limit. · Leave dialog text: If you leave now, you'll lose this new playbook. · After a starter copy: Saved · not changed yet |
| Leave dialog | Leave without saving? · If you leave now, you'll lose your changes to “[name]”. · Stay / Leave without saving |
| Delete position | Delete “[position]”? · It's removed from this playbook when you save. Once you save, it can't be undone. The other positions stay. · Cancel / Delete position · toast: Position deleted |
| Export (owner 20 Dec 2026) | Export · [file] already exists. Choose another name, or add `--force` to replace it. |

### 4.13 Customers (`customers.html`)

| Element | Copy |
| --- | --- |
| Heading | Customers |
| Intro | Link a playbook to a customer to keep their positions apart. |
| Columns | Customer · Playbooks · Actions · 1 playbook / [n] playbooks |
| Footnote | Deleting a customer unlinks its playbooks and keeps them. |
| Empty (owner, 15 Nov 2026) | No customers yet. Add one, then link a playbook to it. · [Add customer] |
| Add | Add customer · Customer name · e.g. Atlas Media · Cancel / Add customer · toast: Saved |
| Rename | Rename “[name]” · Name · Cancel / Rename · toast: Saved |
| Delete | Delete “[name]”? · Its 1 playbook stays / Its [n] playbooks stay, unlinked from this customer. This can't be undone. · No playbooks use this customer. This can't be undone. · Cancel / Delete customer · toast: Customer deleted |
| Deleted notice (owner 20 Dec 2026) | 1 playbook stays, unlinked from this customer. · [n] playbooks stay, unlinked from this customer. |
| Name empty (owner 20 Dec 2026) | Enter a name. |
| Name unreadable (owner 20 Dec 2026) | The name holds characters Clause Tracer can't read. |
| Name too long (owner 20 Dec 2026) | Enter a name of 100 characters or fewer. |

### 4.14 Settings (`settings.html`)

| Element | Copy |
| --- | --- |
| Groups (owner, 15 Nov 2026) | A list on the left opens one group at a time, so the page never shows every setting at once: General (Colours, Text size, Notify when a review finishes) · AI and key (OpenRouter key, Model choice) · Privacy · Storage and data (auto-delete, where files are kept, Delete) · About. Each group opens with one line: General “How the app looks and when it speaks up.” · AI and key “The OpenRouter key, and which model does each step.” · Privacy “What may leave this computer.” · Storage and data “12 reviews on this computer. Nothing is removed without asking first.” · About “Clause Tracer 1.0.0 · Functional Source License · Not legal advice.” Storage rows: Delete reviews after no changes for · Where files are kept · ~/.local/share/clause-tracer; then “Delete”: All reviews (Playbooks, customers and the key stay.) and Everything. Each setting is a row: its name and one line on the left, its control on the right. Old links such as `#ai-key`, `#advanced` and `#storage` open the group that holds them. |
| Key | [service] key · sk-or-v1-8f2c…a91e · saved in your password store · [Change] [Remove] [Open the key guide] |
| Change key | Change the [service] key · New key · It's checked with [service], then replaces the old one in your password store. · Cancel / Check and save · toast: Key works. Saved. |
| Remove key | Remove the [service] key? · This removes the key from your password store. Reviews won't run until you paste a key again. · Cancel / Remove key · toast: Key removed |
| No key | In the key row and at the foot of the sidebar: No key saved. Remove is hidden |
| Privacy | Private mode for new reviews · Only providers that don't keep your contract. Reviews you've already started keep their own setting. |
| Notes toggle | Send “why this matters” notes to the AI · Gives better explanations. Known names are replaced. A note with another name or address in it isn't sent, but the check can miss things. · [What gets sent] |
| Notifications | Notify when a review finishes · Shows a notification when a review is done, even if you're in another window. |
| Appearance | Colours: Match system · Light · Dark · Follows your computer's setting. · Text size: 100% · 125% · 150% · 200% |
| Storage | Delete reviews after no changes for: 7 days · 30 days · 90 days · 12 reviews on this computer · [Delete all reviews] · path line: ~/.local/share/clause-tracer (where files are kept) |
| Restart note (owner 20 Dec 2026) | This applies after a restart: [setting name]. |
| Save refused | The control goes back to the saved value. For a model: This model can't do this step. Pick another model. For any other setting: the `config` line of 4.20. |
| Deleted notice (singular, owner 20 Dec 2026) | 1 review was deleted. · [n] reviews were deleted. |
| Lower auto-delete, one review (singular, owner 20 Dec 2026) | 1 review hasn't changed in [days] days. It'll be deleted, unless you change it first. |
| Lower auto-delete, several (owner 20 Dec 2026) | [n] reviews haven't changed in [days] days. They'll be deleted, unless you change them first. |
| Delete reviews | Delete all 12 reviews? · This removes every review on this computer, with its labels and notes. Your playbooks, customers and key stay. This can't be undone. · Cancel / Delete all reviews · toast: Reviews deleted |
| Lower auto-delete | Lower auto-delete to 7 days? · 4 reviews haven't changed in 7 days. They'll be deleted on 8 Nov, in 3 days, unless you change them first. · Cancel / Lower to 7 days |
| Data | Nothing is removed without asking first. · Everything · Reviews, playbooks, customers, settings and the key, all from this computer. · [Delete everything] |
| Delete everything | Delete everything? · Reviews, playbooks, customers, settings and the key are all removed from this computer. This can't be undone. · Cancel / Delete everything |
| Everything deleted (stays until the window closes; the app has ended) | Everything deleted · Your reviews, playbooks, customers, settings and key are no longer on this computer. You can close this window. The next time you open Clause Tracer, it starts like the first time. |
| Delete everything can't start | The words of `secret_store_unavailable` and `engine_busy` in 4.20, inside the dialog. Nothing is deleted then. |
| Delete everything stopped, files left | Not everything was deleted · Some files are still on this computer, because another program uses them. Close this window, open Clause Tracer and delete everything again. |
| Delete everything stopped, key left | Not everything was deleted · Your reviews are deleted, but the password store still holds a key. Close this window, open Clause Tracer and delete everything again. |
| Advanced: models | Model choice · Which AI model does each step. The recommended one is already picked. · One for every step · One per step · Model: Claude Sonnet 5.5 (recommended) · Steps: Match · Extract · Judge words positions · Explain · Sort not-covered parts · Rewrite · Rewrite message · Jev is only offered for match and judge. In private mode, only models that don't keep your contract are offered. |
| Model can't do step (new) | This model can't do this step. Pick another model. |
| Untested model (new) | This model isn't tested with Clause Tracer yet. Results may be less reliable. |
| About | Clause Tracer 1.0.0 · Functional Source License · Not legal advice. · [Check for updates (opens the release page in your browser)] |

### 4.15 Help (`help.html`)

| Element | Copy |
| --- | --- |
| How a review works | Load a contract and pick a playbook. · Check the split and the private details. · The app labels each position and shows its evidence. · You check every label: confirm it or change it. · Write a message to the other side, or save a report. · [Start a review] [Try a sample contract] |
| Words used in this app | There are four labels, plus grey for parts no position covers. Each is shown as a stamp. · Preferred, Acceptable, Walk-away, Unsure: the same definitions as the review's “?” ·  Not covered: No position covers this part. |
| Legal terms in plain English | Indemnity, Limitation of liability, Governing law, Termination, Confidential information, Intellectual property (IP), Work made for hire, Non-compete, Warranty, Force majeure (definitions as in the prototype) |
| Key guide | Get an OpenRouter key · Create an account, add credit, turn off Safety Retention, create a key. · [Open the key guide] [Key settings] |
| What gets sent | Only your positions and the contract go to [service], with names swapped for placeholders like “Person 1”. That includes a name typed into a position or a rewrite instruction. Never playbook names, customers, your notes, or To and From names. No telemetry. · [Change what gets sent in Settings] |
| What's protected | Your reviews, playbooks and key are encrypted on this computer. That protects them from other people who use the computer, and from someone who takes the disk. · It doesn't protect them from harmful software running in your own account. Keep your system up to date, and keep its disk encryption on. · Deleting a review destroys its key, so it can't be read again. A backup of this computer made earlier may still hold it. · On Linux, removing the app keeps your reviews, playbooks and key on this computer. To delete them too, first choose “Delete everything” in Settings. On Windows, the uninstaller asks. · [Open Settings] |
| Shortcuts | Ctrl+K Commands · J Next unchecked · ] / [ Next / previous label · 1 / 2 / 3 Decide on a walk-away or unsure label · Ctrl+F Find in contract · [See all shortcuts] · Ctrl+/ opens the full list. The card shows the five above. The full list opens in a “Keyboard shortcuts” dialog with a Close button and holds every shortcut: those five, then M Merge a box with the next one (Contract check) · S Split a box (Contract check) · Esc Close a dialog or menu · Ctrl+/ Open this list. |
| Legal | Not legal advice · Clause Tracer isn't a lawyer, and this isn't legal advice. · Free to use, including for paid work. Source available under the Functional Source License, with no warranty. Each version becomes Apache 2.0 two years after its release. Sample contract: Dominic Fallows, CC BY-SA 4.0. · [Read the licence (opens in your browser)] |
| EU AI Act (owner 20 Dec 2026) | The EU AI Act's Article 50 sets transparency duties for AI systems. Clause Tracer's working position is that it is a provider, so Article 50 applies to it from the first release. Labels that the AI judged are marked as AI judgment. |

### 4.16 Error (`error.html`)

| Element | Copy |
| --- | --- |
| Heading | The review couldn't be opened |
| Log | Tried to open your review. |
| Reassurance | Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues. (Plain text: the app opens nothing itself, Spec 14.1.) |
| Details | Details · ERR-STEP6B-412 · The details hold only the app version, the step and this code. No contract text. · [Copy the details] · toast: Copied |
| Way out | [Try again] · Back to reviews |
| Line for each code (owner, 19 Dec 2026) | Under the heading, one line by code. `engine_gone`: The part of Clause Tracer that reads contracts stopped. Close the app and open it again. Your reviews are saved. · `timeout`: This took longer than expected. Nothing was lost. Click Try again. · `bad_url`: This link can't be opened from here. Only links that start with https or http open. · `unknown_method`: The window asked for something the app doesn't do. This is a fault in the app, not in your contract. · `bad_params`: The window sent a request in the wrong shape. This is a fault in the app, not in your contract. · `request_too_large`: That request was too large to send. Nothing was lost. · `paste_too_large`: This text is too long to paste in one go. Paste only the pages you want reviewed. · `review_running`: This review is running now. Wait for it to finish, or cancel it first. · `bad_fix`: That change doesn't fit this contract's text. Open the contract check again. · `not_ready_to_check`: This review isn't ready for that yet. Open it from Reviews. · `response_too_large`: The answer was too large to show. Nothing was lost. Click Try again. · any other code: no extra line. |

### 4.17 Everywhere

| Element | Copy |
| --- | --- |
| Command palette | Search commands · Ctrl+K |
| Sidebar | New review · Reviews · Playbooks · Customers · Settings · Help · [service] key saved · Private mode: On · Collapse menu (Expand menu when folded; Ctrl+B does the same). Folded, each item shows its words as a tooltip, and the logo is the symbol alone, “Clause Tracer”. |
| Window tabs | Home (icon label) · the review's name on its tab · Close tab, [review name] (icon label) · New review (icon label, the “+”) · the strip is labelled Open reviews |
| Toasts | Saved · Copied · Private mode on · Private mode off |
| Close buttons | Close (icon label) |
| Back | Back to reviews |
| Legal line on every message and report page | Not legal advice. Check every result yourself. |

### 4.18 Third-party licences (`licences.html`)

It is reached from Help, and Spec 14.1 row 21 says what it holds. The prototype shows two entries; the build of the app makes the full list.

| Element | Copy |
| --- | --- |
| Heading | Third-party licences |
| Intro | Clause Tracer is built on other people's libraries. Each one is listed here with its version and licence. |
| Fixed sentence (ADR 0016) | Clause Tracer's licence does not limit your rights to pikepdf's source code under the MPL-2.0. · [Source for this exact version (opens in your browser)] |
| Icons (added 14 Nov 2026) | Remix Icon 4.9.1 · This app uses icons from Remix Icon (https://remixicon.com), licensed under the Remix Icon License v1.0. · The full licence text, from `prototype/LICENSE-remixicon.txt`. The licence asks for no notice when icons sit inside an app. The line and the text are given anyway, as the other entries do. |
| Each entry | [name] · [version] · [licence]. Open it to read the full text |
| Source of an MPL or LGPL library | Source for this exact version (opens in your browser) |
| Source of any other entry | Where it comes from (opens in your browser) |
| Note, sample contract | By Dominic Fallows. The sample and the practice review use changed copies of it, under the same licence. |
| Run from the source code | The list is made when the app is built, from the files in it. This copy runs from the source code, so it has none. |
| Way in, from Help | Third-party licences |
| Way out | Back to Help |

### 4.19 Command line (`clause-tracer`, build stage 6)

The command line prints one line per error or warning: these words, then the code. Square brackets are filled in by code. Commands in backticks are printed without the backticks. argparse's own usage text (exit 2) is not app copy and stays as argparse writes it. The model-service words (exit 4) come in build stage 9, from section 4.6. Output lines and prompts carry no code; the When cell says "no code".

| Key | When | Copy |
| --- | --- | --- |
| `internal` | Exit 1, a fault in the app; also `duplicate_record` and `starter_playbook`; also, for now, any code that has no words yet | Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. Report the code below on GitHub. Code: [code] |
| `config` | Exit 5, one setting is wrong | A setting in [file] isn’t usable: [setting]. Fix it, then run the command again. |
| `config` `unreadable` | Exit 5, the settings file can’t be read at all | [file] isn’t a settings file Clause Tracer can read. Fix it or remove it, then run the command again. |
| `secret_store_unavailable` | Exit 5 | The system’s password store didn’t answer, so the key that unlocks your reviews can’t be read. Nothing is lost. Unlock your password store, then run the command again. |
| `secret_store_unavailable` `locked` | Exit 5 | The password store is locked or not set up yet, so the key for your reviews can’t be used. Unlock it or set it up, then run the command again. |
| `wrong_passphrase` | Exit 5 | That passphrase doesn’t open your reviews. Run the command again and type the passphrase you chose when your reviews were first saved. |
| `storage_corrupt` | Exit 5 | The review store on this computer can’t be read. Report the code below on GitHub. Code: [code] |
| `detector_failed` | Exit 5 | The personal-data check couldn’t finish on this computer, so nothing was sent anywhere. Report the code below on GitHub. Code: [code] |
| `detector_failed` `model_missing` | Exit 5 | The language model that finds names and addresses isn’t installed with this copy of Clause Tracer, so the personal-data check can’t run. Nothing was sent anywhere. Install Clause Tracer again, then run the command again. |
| `detector_failed` `model_wrong` | Exit 5 | The language model that finds names and addresses isn’t the version this copy of Clause Tracer needs. Nothing was sent anywhere. Install Clause Tracer again, then run the command again. |
| `detector_failed` `engine_failed` | Exit 5 | The personal-data check stopped with a fault. Nothing was sent anywhere. Run the command again. If it stops again, report the code below on GitHub. Code: [code] |
| `schema_too_new` | Exit 5 | These reviews were saved by a newer version of Clause Tracer. Install that version to open them. Nothing was changed. |
| `engine_busy` | Exit 5 | Another Clause Tracer command is using your reviews. Wait for it to finish, then run this command again. |
| `review_not_found` | Exit 2 | No review has the id [id]. Run `clause-tracer list` to see your reviews. |
| `network_unavailable` | Exit 4 | The internet dropped at step [n]. Nothing done so far is lost. Check your connection, then run `clause-tracer resume --review [id]` to carry on. |
| `service_failed` | Exit 4 | The AI service has a problem at step [n]. Nothing done so far is lost. Try again in a few minutes with `clause-tracer resume --review [id]`. |
| `invalid_api_key` | Exit 4 | [service] turned down your key at step [n]. Nothing done so far is lost. Check your key, then run `clause-tracer resume --review [id]` to carry on. |
| `no_credit` | Exit 4 | Your [service] credit ran out at step [n]. Add credit, then run `clause-tracer resume --review [id]`. Nothing done so far is lost. |
| `rate_limited` `wait` | Exit 4, the service gave a wait time | The AI service is busy, or your key’s limit is reached. It asked for a wait of [retry_after_seconds] seconds. Run `clause-tracer resume --review [id]` after that wait. Finished steps aren’t paid for again. |
| `rate_limited` | Exit 4 | The AI service is busy, or your key’s limit is reached. It gave no wait time, so try again in a minute with `clause-tracer resume --review [id]`. Finished steps aren’t paid for again. |
| `no_private_model` | Exit 4 | No private-mode model is available for step [n] right now. Wait, then run `clause-tracer resume --review [id]`. Nothing done so far is lost. |
| `model_timeout` | Exit 4 | The AI service didn’t answer at step [n]. Nothing done so far is lost. Run `clause-tracer resume --review [id]` to try again. |
| `request_refused` | Exit 4 | The AI service turned down the app’s request at step [n]. Nothing done so far is lost. Check that the app is up to date, then run `clause-tracer resume --review [id]`. |
| `spend_limit_reached` | Exit 4, paid tool only | A limit of paid runs is reached at step [n]. Nothing done so far is lost. |
| `no_cost_reported` | Exit 4, paid tool only | [service] sent a reply with no cost at step [n], so the paid run stopped. Nothing done so far is lost. |
| `spend_ledger_unreadable` | Exit 5, paid tool only | The file that keeps the total of paid runs cannot be read or written, so the paid run stopped. Nothing done so far is lost. |
| `model_reply_invalid` | Exit 4 | The AI service sent a reply that the app couldn’t read, at step [n]. Nothing done so far is lost. Run `clause-tracer resume --review [id]` to try again. |
| `review_cancelled` | Exit 6, a sent review stopped | Review [id] stopped at step [n]. Finished steps are kept. Run `clause-tracer resume --review [id]` to carry on. |
| `review_cancelled` `draft` | Exit 6, a draft stopped before its privacy check | Review [id] stopped before its privacy check. Finished steps are kept. Run `clause-tracer privacy --review [id]` to carry on. |
| `not_interrupted` | `resume` on a review that isn’t interrupted | Review [id] isn’t interrupted, so there’s nothing to resume. Its status is [status]. |
| `unreadable_file` | Exit 3, any reason not listed below | This file is damaged or isn’t a kind Clause Tracer can read, so it can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
| `unreadable_file` `too_slow` `child_crashed` `memory` `child_reply_invalid` `child_reply_too_large` `child_reply_unencodable` `child_error_code_unknown` | Exit 3 | Reading this file stopped before it finished, so it can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
| `unreadable_file` `page_too_slow` | Exit 3 | Reading page [n] of this file took too long, so the file can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
| `unreadable_file` `word_alt_chunk` | Exit 3 | This Word file holds content pulled in from another file, which Word shows but Clause Tracer can’t read. Open it in Word, save a copy as PDF, then load that PDF. |
| `scanned_pdf` | Exit 3 | This PDF is pictures of pages, so its text can’t be read. Load a Word version, or save the text as a .txt file and load that. |
| `old_word_file` | Exit 3 | This Word file can’t be read. It is an old Word file (.doc), or it is protected by a password. Open it in Word, remove any password, save it as .docx, then load that. |
| `encrypted_pdf` | Exit 3 | This PDF is locked, so its text can’t be read. Load a copy that has no password. |
| `empty_input` | Exit 3 | This file has no text. Load another file, or save the text as a .txt file and load that. |
| `not_text` | Exit 3 | This file doesn’t look like text. Load another file. |
| `not_utf8` | Exit 3 | This text file isn’t saved as UTF-8, so it can’t be read. Save it again as UTF-8 text, then load it. |
| `input_too_large` `size` | Exit 3 | This file is more than 20 MB. The limit is 20 MB. Load a copy with only the pages you want reviewed. |
| `input_too_large` `words` | Exit 3 | This file has more than 50,000 words. The limit is 50,000. Load a copy with only the pages you want reviewed. |
| `input_too_large` `chars` | Exit 3 | This PDF has more than 400,000 characters of text. The limit is 400,000. Load a copy with only the pages you want reviewed. |
| `input_too_large` `pages` | Exit 3 | This PDF has more than 1,000 pages. The limit is 1,000. Load a copy with only the pages you want reviewed. |
| `input_too_large` `hidden_items` | Exit 3 | This file has more than 50,000 pieces of hidden text, such as invisible characters or text that can’t be seen. The limit is 50,000. Load a clean copy, such as a PDF saved again from the program that made it, or a .txt file of the text. |
| `input_too_large` `part` | Exit 3, one part of a Word file is too large, or it has too many paragraphs | This Word file holds more than Clause Tracer can read. Save the text as a .txt file and load that. |
| `word_symbol_unread` | Warning | This Word file uses symbols that may be missing or read as the wrong character, such as ticks or boxes from a symbol font. Check any tick box or symbol in the main text yourself. |
| `word_numbering_unknown` | Warning | Some list numbers in this Word file use a style Clause Tracer can’t rebuild, so those items have no number. Clauses near them may be split wrongly. |
| `word_notes` | Warning | This Word file has footnotes or endnotes. Their words aren’t checked against your playbook, so read them yourself. |
| `contrast_not_checked` | Warning, per page | Page [n] is too large to check for text the same colour as the page, so hidden text on it may be missed. Read page [n] yourself. |
| `layers_not_checked` | Warning | The layers of this PDF couldn’t be read, so text in a hidden layer may be missed. Check the PDF in a PDF reader that shows its layers. |
| `pdf_form_fields` | Warning, per page | Page [n] has filled form fields. Text typed into them isn’t read, so check those fields yourself. |
| `pdf_annotations` | Warning, per page | Page [n] has comments or other additions, such as text boxes or stamps. Their words aren’t read, so check them yourself. |
| `pdf_copy_off` | Warning | This PDF asks for its text not to be copied. Clause Tracer reads it to check it. |
| `lookalike_letters` | Warning | Some words in this contract have letters from another alphabet that look like English ones, so they may not say what they seem to. Check names, amounts and key words yourself. |
| `scanned_page` | Warning, per page | Page [n] is a picture, not text, so it is skipped. Read page [n] yourself. |
| `undecodable_page` | Warning, per page | Some text on page [n] can’t be read as letters, so it is left out. Read page [n] yourself. |
| `not_english` | Warning | This contract doesn’t look like it’s in English. Clause Tracer is built and tested for English contracts only. Fewer names and addresses are found for you, and more labels may be wrong or unsure. Check the privacy list carefully. |
| `unreadable_file` `cannot_open` | Exit 3, the file named on the command line can’t be opened | This file can’t be opened. Check its name and folder, then run the command again. |
| `playbook_format` `wrong_format` `not_json` `unreadable` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. Playbook files end in .ctplaybook. |
| `playbook_format` `too_large` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It is larger than 256 KB, the limit for a playbook file. |
| `playbook_format` `duplicate_key` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It names the same field twice, so what it says isn’t clear. |
| `playbook_format` `newer_version` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It was saved by a newer version of Clause Tracer. Install that version to use it. |
| `playbook_format` `bad_content` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. A field is missing, too long, or holds a value Clause Tracer doesn’t accept. |
| `playbook_format` `hidden_characters` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It holds hidden characters, which can change what its text says. |
| `playbook_format` `why_notes` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It holds “why this matters” notes, which a playbook file never has. |
| `playbook_format` `playbook_problem` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. One of its positions can’t be checked, such as two positions with the same id or limits in the wrong order. |
| `storage_corrupt` `unfinished` | Exit 5, the app stopped while it made the store | The review store was not finished when it was made, so it holds no reviews. Delete reviews.db and key-source.json in [folder], then run the command again. |
| `not_a_draft` | Exit 2, `privacy` or `send` on a review that was already sent | Review [id] was already sent, so it can’t change here. Its status is [status]. |
| `not_confirmed` | Exit 2, `send` before the privacy check is confirmed | Review [id] has no confirmed privacy check, so it can’t be sent. Run `clause-tracer privacy --review [id]`, check the list, then confirm it. |
| `pick_playbook` | Exit 2, `send` on a draft whose playbook was deleted | The playbook of review [id] was deleted, so the review can’t be sent. Start a new review with another playbook. |
| `passphrase_mismatch` | Exit 5 | The two passphrases don’t match. Run the command again and type the same passphrase twice. |
| `passphrase_empty` | Exit 5 | The passphrase is empty. Run the command again and type a passphrase. |
| `passphrase_unreadable` | Exit 5 | The passphrase holds characters Clause Tracer can’t read. Run the command again and type it again. |
| `no_terminal` | Exit 5, a passphrase is needed and standard input isn’t a terminal | Your reviews are kept safe with a passphrase, and it can only be typed in a terminal. Run the command in a terminal. |
| `stopped_by_user` | Exit 6, Ctrl+C outside a run | Clause Tracer stopped because you pressed Ctrl+C. |
| `not_ready_to_rerun` | Exit 2, `rerun` on a review that is not ready to check or done | Review [id] can't be re-run yet. Its status is [status]. A review can be re-run only when it is ready to check or done. Finish or resume it first. |
| `playbook_deleted` | Exit 2, `rerun` on a review whose playbook was deleted | The playbook of review [id] was deleted, so the review can't be re-run. Its results are kept. Start a new review with another playbook to check the contract again. |
| `rerun_party_kept` | Printed before a re-run starts | Your party details were kept. |
| `rerun_reset` | One line for each position whose rule changed | [position] changed in the playbook, so its decision and your label were cleared. Your note was kept. |
| `rerun_orphan` | One line for each check whose position is no longer in the playbook | [position] is no longer in the playbook. Its decision and note are kept. |
| `draft_saved` | Output of `review`, no code | Review [id] is saved as a draft. Clauses: [clauses] · Personal details found: [items] · Warnings: [warnings] |
| `next_privacy` | Output, no code | Next, check the personal details: run `clause-tracer privacy --review [id]`. |
| `privacy_heading` | Output, no code | What gets replaced in review [id] · Items: [count] |
| `privacy_row` | Output, no code, standard output is a terminal | Item [row]: [placeholder], shown as [variants], in [places] places |
| `privacy_row` `hidden` | Output, no code, standard output isn’t a terminal | Item [row]: [placeholder], in [places] places |
| `privacy_row` `one` | Output, no code, standard output is a terminal, one place | Item [row]: [placeholder], shown as [variants], in 1 place |
| `privacy_row` `hidden_one` | Output, no code, standard output isn’t a terminal, one place | Item [row]: [placeholder], in 1 place |
| `privacy_hidden_note` | Output, no code, standard output isn’t a terminal | Real names are shown only on the screen, so this list shows placeholders only. |
| `privacy_caution` | Output, no code | The check can miss things. Read the contract for any name or detail it missed. |
| `privacy_empty` | Output, no code | No personal details were found in review [id]. |
| `next_confirm` | Output, no code | If the list is right, confirm it: run `clause-tracer privacy --review [id] --confirm`. |
| `privacy_confirmed` | Output, no code | The privacy check of review [id] is confirmed. Next, send it: run `clause-tracer send --review [id]`. |
| `review_ready` | Output of `send` and `resume`, no code | Review [id] ran every step and is ready to check. |
| `cache_missed` | Output of the paid tool, no code | [n] calls asked [service] to reuse a part it had seen, and it did not. Check the result before the next paid run. |
| `key_prompt` | Prompt of `clause-tracer key set`; the typed key is not shown | OpenRouter key (the typed key is not shown):  |
| `key_saved` | Output of `key set`, no code | The [service] key is saved. Check it with `clause-tracer key check`. |
| `key_empty` | Exit 5 | No key was typed. Run `clause-tracer key set` and type the key. |
| `key_ok` | Output of `key check`, no code | [service] accepts the key. |
| `key_rejected` | Exit 4, OpenRouter answered that the key is wrong | [service] turned down the key. Run `clause-tracer key set` to save a new one. |
| `key_not_checked` | Exit 4, no answer from OpenRouter | Clause Tracer could not reach [service] to check the key. Check your connection, then run `clause-tracer key check` again. |
| `no_key` | Exit 2, `send`, `resume` or `rerun` with no saved key | No [service] key is saved yet. Run `clause-tracer key set`, then run this command again. |
| `review_outdated` | Exit 2, a rewrite or message rewrite when a saved step of the review is not saved any more | The saved results of this review can't be used for a rewrite any more. Run the review again first. Nothing was sent. |
| `practice_no_ai` | Exit 2. The practice review has ready-made results | The practice review never uses the AI service. Nothing was sent. Start a real review to use it. |
| `private_off_ask` | Prompt of `privacy --private-mode off` | Turn private mode off for this review? The contract goes to AI models that may keep it. Names and addresses are still replaced. Type yes to turn it off: |
| `private_is_on` | Output of `privacy --private-mode`, no code | Private mode is on for review [id]. |

**Waiting for a rewrite.** While a rewrite call waits, the rewrite dialog on the review page and the "Rewrite with AI" dialog on the output page show this line, and no other. It goes when the call ends or the dialog closes.

| Where | Words |
| --- | --- |
| Rewrite dialog on the review page, and "Rewrite with AI" on the output page | Checking the rewrite. |

**Failed AI calls, in a dialog or on a page.** The words of each code below show in the rewrite dialogs (inside the dialog, with the typed instruction kept) and, for `no_key`, on the Send, Resume and Re-run screens. Any other code of those requests opens the error page. On the key page, `network_unavailable`, `service_failed` and `model_timeout` show their words, not the words of a wrong key.

| Code | Words |
| --- | --- |
| `no_key` | No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent. |
| `invalid_api_key` | OpenRouter didn't accept the key. Check it in Settings, then try again. |
| `no_credit` | Your OpenRouter credit ran out, or your key's limit is reached. Add credit or raise the limit, then try again. |
| `network_unavailable` | The AI service can't be reached. Check your internet connection, then try again. |
| `service_failed` | The AI service has a problem. Try again in a few minutes. |
| `model_timeout` | The AI service took too long to answer. Try again. |
| `rate_limited` | The AI service is busy. Try again in a minute. |
| `no_private_model` | No private-mode model is available right now. Try again later. |

| `private_is_off` | Output of `privacy --private-mode`, no code | Private mode is off for review [id]. The contract goes to AI models that may keep it. Names and addresses are still replaced. |
| `list_row` | Output of `list`, no code, standard output is a terminal | Review [id]: [name], [status], last changed [date] |
| `list_row` `hidden` | Output of `list`, no code, standard output isn’t a terminal | Review [id]: [status], last changed [date] |
| `list_row` `damaged` | Output of `list`, no code | Review [id]: this review is damaged, so it can’t be shown. |
| `list_empty` | Output of `list`, no code | No reviews yet. |
| `status` `draft` | A status, no code | Draft |
| `status` `running` | A status, no code | Running |
| `status` `ready_to_check` | A status, no code | Ready to check |
| `status` `interrupted` | A status, no code | Interrupted |
| `status` `failed` | A status, no code | Failed |
| `status` `done` | A status, no code | Done |
| `placeholder_label` `person` | A placeholder, no code | Person [number] |
| `placeholder_label` `company` | A placeholder, no code | Company [number] |
| `placeholder_label` `address` | A placeholder, no code | Address [number] |
| `placeholder_label` `email` | A placeholder, no code | Email [number] |
| `placeholder_label` `phone` | A placeholder, no code | Phone [number] |
| `placeholder_label` `id` | A placeholder, no code | ID [number] |
| `placeholder_label` `bank` | A placeholder, no code | Bank [number] |
| `playbook_imported` | Output of `review --playbook`, no code | Playbook “[name]” · Side: [side] · Positions: [positions] |
| `passphrase_intro` | Before the first passphrase prompt, no code | This computer has no password store, so a passphrase keeps your reviews safe. If you forget it, your reviews can’t be opened again. |
| `passphrase_new` | Prompt, no code; a space follows | Choose a passphrase: |
| `passphrase_again` | Prompt, no code; a space follows | Type the passphrase again: |
| `passphrase_ask` | Prompt, no code; a space follows | Passphrase for your reviews: |
| `ask_add` | Prompt, no code | Text to replace, as the contract writes it: |
| `ask_your_name` | Prompt, no code | Name of the [side] in this contract (your side): |
| `ask_other_name` | Prompt, no code | Name of another party, or press Enter to finish: |
| `ask_address` | Prompt, no code | That party’s address, or press Enter to leave it empty: |
| `ask_which_party` | Prompt, no code | Which party in this contract is the [side]? Type its number, or press Enter to keep [name]: |
| `party_row` | Output, no code | [row]. [name] |
| `party_saved` | Output, no code | Party details saved. |
| `party_needs_name` | Exit 2, your name is empty | Your party needs a name, so nothing was saved. Run `clause-tracer privacy --review [id] --party` again and type your name. |
| `bad_party_number` | Exit 2, `rerun`, no party has that number | There is no party [row], so nothing changed. Run `clause-tracer rerun --review [id]` again and type a number from 1 to [count]. |
| `next_party` | Output, no code | Next, type the party details: run `clause-tracer privacy --review [id] --party`. |
| `need_party` | Exit 2, `--confirm` with no party details | Review [id] has no party details, so its list can’t be confirmed. Run `clause-tracer privacy --review [id] --party`. |
| `privacy_added` | Output, no code | Replaced in [places] places, as [placeholder]. |
| `privacy_added` `one` | Output, no code | Replaced in 1 place, as [placeholder]. |
| `add_not_found` | Exit 2, `--add`, the text isn’t found | That text isn’t in the contract, so nothing changed. Run the command again and type it as the contract writes it. |
| `add_already` | Exit 2, `--add`, the text is already replaced | That text is already replaced, so nothing changed. Run `clause-tracer privacy --review [id]` to see its item. |
| `add_empty` | Exit 2, `--add`, nothing typed | No text was typed, so nothing changed. Run the command again and type the text. |
| `bad_row` | Exit 2, no item has that number | There is no item [row] in the list. Run `clause-tracer privacy --review [id]` to see the item numbers. |
| `bad_kept_row` | Exit 2, `--tick`, no unticked line has that number | There is no unticked line [row]. Run `clause-tracer privacy --review [id]` to see the unticked lines. |
| `bad_variant` | Exit 2, `--split`, no name has that number | Item [row] has no name [variant]. Run `clause-tracer privacy --review [id]` and count its names from the left. |
| `split_one` | Exit 2, `--split`, one name only | Item [row] has only one name, so it can’t be split. Pick an item with two names or more. |
| `same_row` | Exit 2, `--same`, one item twice | Both numbers are the same item. Give two different item numbers. |
| `same_kind` | Exit 2, `--same`, two kinds | Items [first] and [second] are different kinds, so they can’t be joined. Join two items of the same kind. |
| `keep_party` | Exit 2, `--untick` on a party item | Item [row] comes from the party details, so it’s always replaced. To change them, run `clause-tracer privacy --review [id] --party`. |
| `change_hint` | Output, no code | To replace something the check missed, run `clause-tracer privacy --review [id] --add person`. To leave an item in the text, run `clause-tracer privacy --review [id] --untick` with its number. |
| `kept_heading` | Output, no code | Unticked by you, so not replaced: |
| `kept_row` | Output, no code, standard output is a terminal | Unticked [row]: [variants] |
| `kept_row` `hidden` | Output, no code, standard output isn’t a terminal | Unticked [row]: hidden |
| `doubt_heading` | Output, no code | Check these. None of them changes what is replaced. |
| `doubt_row` `short_name` | Output, no code | Item [row]: the name ends in a word of one or two letters, so part of it may be missing. |
| `doubt_row` `near_duplicate` | Output, no code | Item [row]: another item is spelled almost the same. If they’re one name, join them with `--same`. |
| `doubt_row` `two_kinds` | Output, no code | Item [row]: the same text is also listed as another kind. Read both items before you confirm. |
| `doubt_place` `skipped_common` | Output, no code | Clause [clause]: “[text]” is also an ordinary word, so it isn’t replaced here. To replace it, use `--add`. |
| `doubt_place` `no_cue_run` | Output, no code | Clause [clause]: “[text]” may be a name, and it isn’t replaced. If it’s a name, use `--add`. |
| `doubt_place` `hidden` | Output, no code, standard output isn’t a terminal | Clause [clause]: some words may need replacing. They’re shown only on the screen. |
| `doubt_place` `skipped_common_top` | Output, no code, outside the clauses | Outside the clauses: “[text]” is also an ordinary word, so it isn’t replaced here. To replace it, use `--add`. |
| `doubt_place` `no_cue_run_top` | Output, no code, outside the clauses | Outside the clauses: “[text]” may be a name, and it isn’t replaced. If it’s a name, use `--add`. |
| `doubt_place` `hidden_top` | Output, no code, outside the clauses, not a terminal | Outside the clauses: some words may need replacing. They’re shown only on the screen. |
| `report_saved` | Output of `report`, no code | Report for review [id] saved to [file]. |
| `report_notice` | Output of `report`, no code | This PDF isn’t encrypted, and auto-delete won’t remove it. It has your contract text and real names. |
| `report_unchecked` | Output of `report`, no code, a position is not checked | Not checked yet: [count]. |
| `report_glyphs` | Output of `report`, no code, the font lacks a character | The report font can’t draw [count] of the characters in this report. They show as a replacement mark. |
| `report_not_ready` | Exit 2 | Review [id] hasn’t finished its steps, so it has no report yet. |
| `report_exists` | Exit 2 | [file] already exists. Choose another name, or add `--force` to replace it. |
| `report_folder_missing` | Exit 2 | The folder [folder] doesn’t exist. Make it first, or choose another file. |
| `confirm_stale` | Exit 2, `send` after the list changed | The privacy check of review [id] changed after it was confirmed, so it can’t be sent. Run `clause-tracer privacy --review [id]`, check the list, then confirm it. |

### 4.20 Start page (`boot.html`)

The page shows only the logo while the app starts. It shows a card when the start waits or fails.

| Element | Copy |
| --- | --- |
| Heading while it waits, after 10 seconds | Still starting |
| Text while it waits | Your system may be asking for the password of its password store. Look for that window and answer it. The key that opens your reviews is kept there. |
| Heading when the start fails | Clause Tracer can't open your reviews |
| `secret_store_unavailable` | The system's password store didn't answer, so the key that unlocks your reviews can't be read. Nothing is lost. Unlock your password store, then close Clause Tracer and open it again. |
| `secret_store_unavailable`, reason `locked` | The password store is locked or not set up yet, so the key for your reviews can't be used. Unlock it or set it up, then close Clause Tracer and open it again. |
| `wrong_passphrase` | That passphrase doesn't open your reviews. Close Clause Tracer, open it again and type the passphrase you chose when your reviews were first saved. |
| `storage_corrupt` | The review store on this computer can't be read. Report the code below on GitHub. |
| `schema_too_new` | These reviews were saved by a newer version of Clause Tracer. Install that version to open them. Nothing was changed. |
| `engine_busy` | Clause Tracer is already open, or one of its commands is using your reviews. Close it, then close this window and open Clause Tracer again. |
| `config` | The settings file isn't usable. Fix it or remove it, then close Clause Tracer and open it again. |
| Any other code | Clause Tracer stopped while it was starting. Your saved reviews are safe. Close it and open it again. If it stops again, report the code below on GitHub. |
| Code line, under every failure | Code: [code] |
| Passphrase dialog, a new passphrase | This computer has no password store, so a passphrase keeps your reviews safe. If you forget it, your reviews can't be opened again. |
| Passphrase dialog, nothing typed | The passphrase is empty. |
| Passphrase dialog, the two differ | The two passphrases don't match. |

### 4.21 Windows installer

The other pages of the installer show the standard words of Inno Setup.

| Element | Copy |
| --- | --- |
| Windows older than 11 | Clause Tracer needs Windows 11. This computer runs an older version of Windows. Nothing was installed. |
| No WebView2 | Clause Tracer needs Microsoft Edge WebView2, the part of Windows that shows its window. This computer doesn't have it. Open Microsoft's page, install WebView2, then run this installer again. Nothing was installed. |
| Button | Open Microsoft's page |
| Button | Close |
| The uninstaller's question, title | Delete your reviews too? |
| The uninstaller's question, text | Your reviews, playbooks, customers, settings and key are still on this computer. If you keep them, they are there when you install Clause Tracer again. If you delete them, this can't be undone. |
| First button of the question, the default | Keep them |
| Second button of the question | Delete everything |
| The deletion did not work; the app stays installed | Not everything was deleted, so Clause Tracer is still installed. Open Clause Tracer, go to Settings and choose Delete everything. Then uninstall it again. |

## 5. Localisation notes

Version 1 is English only (Spec 9). Write now so translation later is cheap:

- Build sentences from whole strings with placeholders (`[n] positions aren't checked yet`), never by joining fragments. Arabic and French change word order.
- Give every count its own singular and plural string ("1 playbook" / "2 playbooks"). Arabic has more plural forms.
- Leave room: French runs about 20% longer than English. Long button labels are the tightest.
- Keep label names (Preferred, Acceptable, Walk-away, Unsure) as single terms in a glossary file, so they translate once.
- "Walk-away" and "pencilled in" are idioms. Translators need the glossary meaning, not the words.

## 6. Disagreements found, with fixes

Found on 7 Nov 2026 by comparing every string in the prototype with the spec. **All fixes below were applied the same day** to the prototype and the spec, using the recommended option each time ("position" over "rule", no "my" in controls, one count on the review screen). Kept as a record of why the words are what they are.

### 6.1 Terms used two ways

| # | Where | Now | Fix |
| --- | --- | --- | --- |
| 1 | Review counter, Help, Spec 4.4 and 14.1 | "2 of 11 rules checked", "parts no rule checked", but "Position 1", "9 positions aren't checked yet" | Pick one word. Recommended: keep **position** (the glossary term) everywhere: "2 of 11 positions checked · 35 parts not covered". "Rule" is plainer, but then it must replace "position" everywhere, including the editor. |
| 2 | Review, running log, Settings, Spec | "Not covered", "grey parts", "uncovered parts", "parts no rule checked" | Use **not covered**: "Summarise not-covered parts", "I've read the 37 not-covered parts". |
| 3 | Settings heading, Spec 14.3 | "AI key" | **OpenRouter key**, as everywhere else. |
| 4 | Running toast, Settings notifications | "You'll get a message when it's done", "Shows a message when a review is done" | **notification**. "Message" means only the message to the other side. |
| 5 | Unloaded-document banner | "which the app hasn't seen" | "which isn't loaded", as in the panel and the dialog. |
| 6 | Starter wording, three versions | "check the limits fit you", "change the limits to yours", "Make the limits yours" | **Make the limits yours** everywhere. |
| 7 | Running, no private model | "No private-mode model is free" | "available". "Free" reads as no cost. |
| 8 | New review | "Press Replace" | "Click Replace". |
| 9 | Help "How a review works", Spec 3 step 10 | "Looks right or Change it" | Walk-away and unsure labels take a three-way decision (Spec 4.4). Help: "You check every label: confirm it or change it." |

### 6.2 "My" in the app's own controls

The voice rule (Spec 14.4) keeps "I" and "my" for the user's own words. These controls break it:

| Now | Fix |
| --- | --- |
| Delete all my data (Settings, button and dialog) | Delete everything · Delete everything? |
| Send my ‘why this matters’ notes to the AI | Send “why this matters” notes to the AI |
| Tell me when a review finishes | Notify when a review finishes |
| Copy to my playbooks (Starter preview) | Copy to your playbooks |
| Include my notes (Output) | Include your notes |
| Write it myself (Rewrite) | Write it yourself |
| (my copy) in the playbook picker | Remove. The picker lists only the user's playbooks. |

Decision: controls don't use "my". The not-covered tick, "I've read the 37 not-covered parts", stays in first person because the user is stating something they did.

### 6.3 Wrong or clashing numbers on the review screen

| # | Problem | Fix |
| --- | --- | --- |
| 1 | § 12.2 (position 4) has a **walk-away** pin and list row, but its panel says **Unsure** ("The quote found doesn't match the contract word for word"). | Make the pin and the row Unsure, since this is the sample for the quote-check state (Spec 14.2). Then recount the summary bar and the checking line. |
| 2 | The summary bar counts positions (Walk-away 4, Acceptable 4 including 3 missing). The checking line counts labels ("5 walk-away · 1 acceptable · 3 missing"). Same screen, different numbers. | Keep one count. Recommended: the summary bar's (positions). Drop the second line, or make it match. |
| 3 | The panel lead for acceptable says "fine by your rules". | "This one is acceptable by your playbook." |

### 6.4 Spec text to update

- Spec 14.3 and 6.1 step 11: "Summarize uncovered parts" becomes "Summarise not-covered parts". Spec 14.4: "colour" is already British; make the rest of the spec British too, or note that the app's copy is British.
- Spec 14.3: "AI key" becomes "OpenRouter key". "Delete all my data" becomes "Delete everything".
- Spec 4.4 and 14.1: "rules checked" becomes "positions checked" .
- Spec 14.3 Notifications: "Tell me when a review finishes" becomes "Notify when a review finishes".

### 6.5 Small things

- Quotation marks are mixed: 'Reasonable' (straight), ‘why this matters’ (single curly), ‘Master Agreement,’ (US comma inside). Use double curly quotes, with the punctuation outside: “Master Agreement”,
- Contract check shows "Contract check: clauses" and "Contract check" as two headings. Keep one: "Contract check".
- Settings: "Private mode default for new reviews" reads awkwardly. Use "Private mode for new reviews".
- Change it uses a short position name ("Days until paid") in its title and the full one below it. Short names aren't in the spec. Either add them to the playbook model or use the full name.

### 6.6 Second review, 7 Nov 2026

A review of this file against its own rules. All applied the same day to this file, the prototype and the spec.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The unedited-starter row in 4.3 wasn't synced. | Now matches the prototype. |
| 2 | Examples broke the deck's own rules: straight quotes, "Your rule", "(opens in a new tab)" in a desktop app, "playbook(s)". | Curly quotes, "Your position", "(opens in your browser)", separate singular and plural strings. |
| 3 | Two verbs for one action in the privacy check: "hide" and "replace". | **Replace** everywhere. "Hidden" now only means hidden text. |
| 4 | Each label had two definitions: one in the review's “?”, another in Help. | One definition each, used in both. "Deal-breaker" is gone. |
| 5 | Leads that judged ("This one is good") or were unclear ("This one isn't in the contract"). | "This one meets your preferred level." "The contract doesn't mention this." |
| 6 | Errors with no fix (too large, empty) and an empty state that repeated its button. | Each now says what to do next. |
| 7 | The hidden-text banner named only a colour ("marked in yellow"). | "outlined in the contract". Colour is never the only signal. |
| 8 | The background toast had 11 words. | "Running in the background". |
| 9 | The sample review cost $0.39 on the review screen but $0.42 when it finished running. "Check 5 →" counted nothing visible. | $0.39 everywhere, with $2.71 credit left. "Check 9 →", the unchecked count. |
| 10 | "licence" in the spelling rule, but "MIT license" in the copy. | "MIT License", a proper name, as the one exception. |

### 6.7 Cross-check with the spec and design system, 7 Nov 2026

The spec, this file, `design-system.md` and the prototype were compared. All fixes were applied the same day.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The licence: the repo was AGPL-3.0, the spec said "MIT or Apache 2.0", and the app said "MIT License" and "Open source". | The **Functional Source License** (FSL-1.1-ALv2) everywhere. The app says "source available", never "open source". |
| 2 | The spec still said not-covered parts get a grey mark on the page, but ADR 0001 says they're only listed. Help said every label is "a stamp in the margin". | Not covered parts aren't marked on the page. Help: "Each is shown as a stamp." |
| 3 | Two spec lines missed the earlier fixes: the unloaded-document banner and "parts not checked by any rule". | Synced with 4.7. |
| 4 | "Orange marks" in the privacy check named only a colour. | "the marked words" |
| 5 | The Models dialog named the steps differently from Settings. | The Settings names in both. |
| 6 | "The AI judgment tag" described a separate tag, but it's a pencilled stamp. | Word list updated. |

### 6.8 Decisions of 12 Nov 2026 (ADRs 0011, 0012 and 0014)

The copy deck and the prototype were brought into line with the three accepted decision records.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The spec and this file said the AI writes the message and a one-line summary of each not-covered part. | The app builds the message from the ticked lines; “Rewrite with AI” is optional. Not-covered parts show a clause type and the clause's first line. |
| 2 | ADR 0012 calls the link “show where I looked”, but the app never says “I”. | The heading is “Where it was searched”. |
| 3 | Settings and the Models list named two steps “Summarise not-covered parts” and “Write message”. | “Sort not-covered parts” and “Rewrite message”. |
| 4 | A position whose missing level is preferred vanished when nothing was found. | It is listed under “Searched, nothing found” in the Missing tab, and can be checked. |
| 5 | Help promised encryption without saying what it does and doesn't cover. | The new “What's protected” section says both. |
| 6 | Two parts of ADR 0012 had no copy: text that can't be decoded, and a way to see a Word file's earlier wording. | Contract check now warns about unreadable pages and lists every tracked change. A value resting on unreadable text is unsure. The 1-in-20 warning level is a guess to tune on the test set. |

### 6.9 Decisions of 13 Nov 2026

| # | Problem | Fix |
| --- | --- | --- |
| 1 | "What gets sent" didn't say that known names are replaced in positions and rewrite instructions too (ADR 0008, 13 Nov 2026). | The Help text says so. |
| 2 | About said "You have the latest version", and the prototype had an "update available" state. Both need the app to ask GitHub, which version 1 never does (Spec 8.1). | The button opens the release page in the browser and the About card shows the current version. Both strings and the two prototype states are removed. |

### 6.10 Decisions of 14 Nov 2026

| # | Problem | Fix |
| --- | --- | --- |
| 1 | A rate limit from the AI service had no message of its own. It was handled like any network error. | Review running has a rate-limit state, with and without a wait time (section 4.6, and `running.html?state=rate-limit`). The Interrupted review offers Resume. |

### 6.11 Review for friction and machine-made text, 14 Nov 2026

Found by reading every screen as a first-time user and checking each string against the new signs in section 1.1. The prototype and this file were fixed together.

**Wrong or false text**

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The deposit ask-for line asked for a smaller deposit. The starter wants a bigger one (Spec 7: preferred is 50% or more; the sample gives 25%). | “Deposit (5.2): could the deposit on signing be 50% of the total?” in Output. It was the only copy: the message text and report preview don't list the deposit line. |
| 2 | The private-mode-off warning said names and addresses go to the AI as they are. Spec 4.2 and 8.2 say the privacy check always replaces them; private mode only controls whether providers may keep the contract. | “The contract goes to AI models that may keep it. Names and addresses are still replaced.” in the deck (4.5, 4.6), the privacy check warning and the running dialog. No other page held the old sentence. |
| 3 | “Unsure by your playbook” on three sources, though the playbook's limit didn't produce the label. | “Unsure:” on the liability cap, the conditional yes and the vague “reasonable revisions” source line. “By your playbook” stays on preferred, acceptable and walk-away. |
| 4 | “The smallest change that meets your position.” was never checked. | Deleted from the Rewrite dialog and the deck. |
| 5 | “Please” twice, and the quote-failed panel used a different wording from the deck. | “Look over the marked words.” The quote-failed lead now ends after “so it isn't used.” and the notice under it carries the deck's “Couldn't confirm the wording. Check 12.2 yourself.”, so the fact is said once. |
| 6 | “You just can't re-run them.” | “You can't re-run them.” (Playbooks, the pattern example in section 3, and 4.9.) |
| 7 | The About card said the button opens the release page twice. | The button keeps its hidden label. The line under it is “This is version 1.0.0.” The card still shows “Clause Tracer 1.0.0” above it, so the version appears twice. **Resolved 14 Nov 2026 (6.12):** the second line is removed. |
| 8 | The error heading was generic, and the heading and the log line said the same thing. | Heading “The review couldn't be opened”, shown on screen. One log line, “Tried to open your review.”, because the old first line (“Opened your review.”) contradicted the heading. The GitHub issues address is shown as text (the app opens nothing itself). “Try again” was added before “Back to reviews”. |

**Sample AI texts that break the app's promises**

| # | Problem | Fix |
| --- | --- | --- |
| 9 | The sample rewrite of 5.4 added a second sentence, a new term nobody asked for. | The After text is “Invoices will be paid within 15 days of the invoice date.” The suggestion card shows the same text. |
| 10 | The message rewrite promised the points stay the same, then added “That would help me plan the work” and “things that matter to me”. | The After text is “Thanks for sending the agreement. Before I sign, could we look at a few points?” and the payment line is unchanged. A sample rewrite changes tone only. |
| 11 | “What to check” on the liability cap was three sentences. | One question. The Spec 4.4 line “If you're not sure, choose Change it, then Unsure.” stays, as its own line below it, because the spec requires it for pencilled labels. |

**Friction**

| # | Problem | Fix |
| --- | --- | --- |
| 12 | Three wordings for what Resume does. | “Resume picks up from the first unfinished step.” (Spec 6.3 uses the same words.) The rate-limit rows already said it. |
| 13 | The done screen showed the cost twice, and the running screen showed “About 1 min left” and “about 3 minutes”. | The cost is in the progress block only; the footer shows the credit left. The footer keeps no time estimate. |
| 14 | The hardest key step had no link. | “[Open privacy settings (opens in your browser)]” to `https://openrouter.ai/settings/privacy`, with a maintainer note that the address is an assumption. Help's key guide is one line and doesn't repeat the step, so it has no link. |
| 15 | Tracked changes were warned about twice. | New review: “This Word file has 14 tracked changes. The next step lists every change.” Contract check keeps the full list and the “as if every change were accepted” sentence. |
| 16 | “Is this right?” didn't fit an unsure label or a search that found nothing. | Unsure: “Read 3.2 on the page. What do you want to do?” Nothing found: “Nothing found. Is it really not there?” Preferred, acceptable and walk-away keep “Is this right?”. The unsure answers (“Yes, ask about it”) still read as answers to a yes/no question. **Resolved 14 Nov 2026 (6.12):** “Ask about it”, “Change the label…”, “Doesn't matter for this deal”. |

**Prototype and deck disagreed**

Order of choice: the spec, then the deck's voice rules, then the clearer wording.

| Where | Choice |
| --- | --- |
| Home, auto-delete notice | The prototype's “2 reviews were deleted because they hadn't changed in 30 days.” (it says why). The “Change in Settings” link sits on that notice, not on the storage note. |
| Home, near-deletion cell | “Deletes in 2 days”: it names what happens. The spec only says 3 days or fewer. |
| New review, “Add a missing party” | The button says “Add a missing party” (Spec 14.1 words). The dialog keeps “Add a party” and its “Add party” button. |
| New review, “Saved as a draft” | Added to the deck as the footer text. |
| Contract check, drag hint | Added to the deck. “You can also press M or S.” was dropped from it, because the footer already says “M merge with next · S split”. |
| Running, privacy badge | The prototype's ending, “except for legally required safety screening”. Spec 8.2 gives that wording. The deck was fixed. |
| Output, “Check them in review” | “Go back and check” in the notice and the dialog: one name for one action. |
| Output, legal line | “Not legal advice. Check every result yourself.” Section 4.17 and the voice rules set it for every message and report page. “[What this means]” belongs to the unchecked notice, not the legal line. |
| Output, “Copy message” | “Copy message”: on the Both tab a bare “Copy” could mean the report. |
| Output, “Contains your wording only, no placeholders.” | Added to the deck. |
| Output, labels changed | The prototype now shows the deck's text, with both buttons. The dialog's duplicate notice (“Labels changed. Regenerate?”) was removed. A “Keep this message” toast, “Message kept”, was added. |
| Output, save PDF | The prototype's notice, as Spec 4.7 requires. “Saved with the review.” stays as the footer line. |
| Playbook editor, invalid | “Acceptable has to be more than 15, the preferred limit.” as a pattern, with the Preferred number as the value, and “less than” when higher is better. |
| Settings, model can't do a step | “This model can't do this step. Pick another model.” in both. |
| Settings, untested model | “This model isn't tested with Clause Tracer yet. Results may be less reliable.” in both. “Results”, not “labels”, because the untested step may be a rewrite. |
| Settings, storage path and model-choice line | Rows added to the deck. |
| Help, “Start a review”, “Key settings”, “See all shortcuts” | Rows added to the deck. |
| Other rows added from the prototype | Home: sidebar, count, row menu, “Edited 1 hour ago”, offline notice. New review: other file card states and notice buttons. Contract check: the state after Fix it. Privacy check: legend. Running: reading log, interrupted progress and footer. Review: top bar actions, panel links. Editor: Add, blank playbook. Everywhere: sidebar. |
| Privacy check, over credit | The footer repeated the cost and the credit left from the notice above it. The footer text was removed in that state. |

**Open: owner to decide**

- “Test this rule on the open contract” (`playbook-editor.html`): matched no feature in the spec. **Resolved 14 Nov 2026 (6.12, item 8):** removed.
- “Replay tips” (`help.html`): matched no feature in the spec. **Resolved 14 Nov 2026 (6.12, item 8):** removed.

**Left as found**

- Praise in the practice review: “You found it.” in the answer card and “Changed to Walk-away. Well spotted.” in the toast. **Resolved 14 Nov 2026 (6.12, item 11):** “You found it.” stays, because it is a fact. The toast is “Changed to Walk-away.”
- Help's “See all shortcuts” opens a dialog with the same five rows as the card above it. **Resolved 14 Nov 2026 (6.12):** the dialog holds the full list.
- Spec 4.7 point 5 says “matches your rules”, but the app says “playbook”. **Resolved 14 Nov 2026 (6.12):** the spec says “playbook”.
- The About card shows the version twice (item 7). **Resolved 14 Nov 2026 (6.12):** once.


### 6.12 Owner decisions of 14 Nov 2026 (friction and voice)

The owner answered the open items of 6.11 and decided eight more. The deck and the prototype were fixed together. The decision numbers are the owner's.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The deck didn't say who writes each sentence in the detail panel, and the prototype put the AI wording line on only one panel. | For number and yes/no labels, code builds every sentence from templates and checked numbers: the lead, the source line, “why it could be the other level”, “What to check”, the question to ask and Missing text. For words labels, which the AI judged, the AI writes the reason, the two readings and the question; that text passes the scans and carries the AI wording line. Sections 4.7 and 4.8 have a “Written by” column (code, AI or user). The line is under the AI-written block in `review.html#detail-5` and `#detail-10`, and under no code-written block. |
| 1 | The sample AI sentence under “Why it could be preferred” ended “this is your preferred level”. The scans forbid an AI sentence that names a label other than code's own, or states an acceptable limit. | “If the Master Agreement doesn't change the cap, the fees-paid cap in 11.1 stands.” The level is named only by the code-written heading. The Reason and the question on that panel are marked AI. |
| 1 | The prototype panel showed the stamp first. Spec 14.1 and design-system section 6 say the quote first. | Quote first in every detail panel, then the stamp. The gap is marked fixed in design-system 8.3. |
| 4 | The formal source line took the room of the quote and the question in the panel. | The panel shows the quote, the stamp, the lead sentence, “What to check” and the decision buttons. The source line moves inside “More”, with the level matched and the evidence trail. |
| 5 | Warnings that the user had already read kept their full-width banner. | After the user clicks a banner's action (“Show me”, “Got it”), the hidden-text, unloaded-document and unedited-starter banners shrink to a chip in the summary bar that names the warning and reopens the banner or its dialog. The unloaded-document banner gets “What this means”, which opens its dialog, and the unedited-starter banner gets “Got it”. The playbook-changed banner stays until the review is re-run (“Re-run” is not a read action). The practice banner stays. Chip words: 1 piece of hidden text · Example playbook, unedited · [n] document not loaded. *Replaced 14 Nov 2026: see 6.13. The chips are now “Read first” rows, because the summary bar is gone.* |
| 6 | A first review sent the user to an empty picker, then to the starter preview. | On the first review, when the user has no playbook, step 2 already has a copy of the starter selected, with “Copied from the starter…” and “Make the limits yours”. The user can still pick or copy another (`new-review.html?state=first-run`). |
| 7 | “Show on the page” closed the panel, so the user lost the panel while looking at the clause. | It scrolls the page to the clause beside the open panel and leaves the panel open. |
| 8 | “Test this rule on the open contract” and “Replay tips” matched no feature (6.11, open items). | Both removed, with nothing else that only they used. Neither was in the deck. |
| 9 | “Add to message” in the Rewrite dialog duplicated “Use as suggestion”, and Spec 4.7 puts suggestions in the message. | “Add to message” removed. The dialog has Edit, Copy, Regenerate, Cancel and Use as suggestion, all in 4.7. |
| 11 | “Changed to Walk-away. Well spotted.” praised the user. | “Changed to Walk-away.” “You found it.” stays, because it is a fact. |
| 10 | Text at 200% scrolls sideways on 11 of 15 pages in a 1366 px window. | Record only: the owner decided that version 1 must fit. Rows wrap and tables stack. Another task fixes the layout. Spec 14.4 states it next to the text sizes. |
| — | The About card said “Clause Tracer 1.0.0” and then “This is version 1.0.0.” | The second line is removed. |
| — | Help's “See all shortcuts” dialog repeated the five rows of the card above it. | The card shows the five. The dialog holds the full list: those five, M, S, Esc and Ctrl+/. |
| — | Spec 4.7 point 5 said “matches your rules”. | “matches your playbook”. |
| — | The unsure decision asked “What do you want to do?”, but the answers were “Yes, ask about it” and “No, change the label…”. | “Ask about it”, “Change the label…”, “Doesn't matter for this deal”. Walk-away keeps “Is this right?” with its yes and no answers. |

**Confirmed by the owner, 14 Nov 2026**

- When a value on any position is unsure because its wording is vague, such as “reasonable revisions” on position 5, code writes the lead sentence and the AI writes only the two readings and the question to ask. Spec 6.1 step 10 is the home of this rule.

### 6.13 Review screen rebuilt, 14 Nov 2026

The owner called the review screen overwhelming and set one rule: the contract and one column, showing the list or one label's detail, never both, and nothing covering the contract (design-system principle 12). The prototype, section 4.7, Spec 14.1 and 14.2 and the design system were changed together.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | The summary bar, up to five banners or chips, a counter, three tabs and a detail dialog competed for the same screen. | The summary bar is removed. The Labels list is grouped by level (Walk-away, Unsure, Acceptable, Preferred). Each group heading is the stamp, the count and the `?`. “· 1 pencilled in” sits next to Unsure and “· 3 in Missing” next to Acceptable. A row has a pin, “§” and a description, with no stamp. |
| 2 | Three read warnings took the top of the screen, and once read they shrank to chips in the summary bar. | **Replaces owner decision 5 of 6.12 (chips in the summary bar).** Only two banners remain, the practice review and the changed playbook, and never more than one. Hidden text, an unloaded document and an unedited starter are “Read first” rows at the top of the Labels list: short name, tick slot, chevron. Hidden text and the starter open in the column with their full text, their actions and “All labels”. The unloaded document opens its dialog. A row counts as read after “Show me” or “Got it”: it turns faint with a tick, and it still opens. Strings: Read first · 1 piece of hidden text · Master Agreement not loaded · Example playbook, unedited. |
| 3 | The counter said “· 35 parts not covered”, which the Not covered tab already says. | The counter is one line: “2 of 11 positions checked”, with “Next unchecked” and J, and a 3 px bar. |
| 4 | The detail was a dialog that covered the contract. | It is a column view, “Detail”, in place of the list. The contract stays visible, scrolls to the clause and outlines it. The head has “All labels” (Escape does the same), “Next unchecked” with J, and the title. The quote, its two links, the stamp and the lead sentence sit in one card. Keys 1, 2 and 3 act on the open detail only. Deciding ticks the row and opens the next unchecked label. When none is left, a toast says “Every position is checked” and the list returns. |
| 5 | An empty note field showed on every detail. | “Add a note” is a link that reveals the field. |
| 6 | The “Ready to check” and “Done” text in the bar repeated Home's status. | Removed from the review. The bar holds back, the title, Private mode, a “…” More actions menu and Output. The menu has Search commands (Ctrl+K), Suggestions, Models and cost ($0.39), Re-run… and Start over…. |
| 7 | The page thumbnails took a column all the time. | They are hidden until the “Pages” button, at the left of the viewer bar, is pressed. The button and the thumbnails hide at 1100 px and below, and at 150% and 200% text. The thumbnail dots still use colour alone (design-system 8.3, open). |
| 8 | Every clause carried a wash, so the page was loud. | At rest only walk-away and unsure clauses are washed. Preferred and acceptable show their pin, and get their wash when selected. |
| 9 | The governing-law sentence was a tone strip (`.notice`) above the labels, so it competed with the warnings. | It is a small faint line (`.law-line`) at the bottom of the Labels list. The words are unchanged. |
| — | The 1.6 px drawn icons were replaced by Remix Icon. | See design-system section 4 and ADR 0007's amendment of 14 Nov 2026. No icon name changed, except that `wand` is gone, because nothing used it and 4.1 forbids it. |

Strings removed from the review: “1 document not loaded” (in the summary bar), “35 parts” and the counter's “· 35 parts not covered”, “Ready to check”, “Summary”, the unloaded-document banner sentence and its “What this means” button. The dialog keeps its own text (4.7, Dialogs).

### 6.14 First launch rebuilt, 15 Nov 2026

The owner accepted the new first launch. A thread was tried and removed the same day (owner, 15 Nov 2026). The deck, the prototype, the spec and the design system were changed together.

| # | Problem | Fix |
| --- | --- | --- |
| 1 | First launch was a form beside a picture, with a second headline half, a sample link and a sample note. | The picture fills the window. One paper card lies on it, with a contract-style running head (“Clause Tracer”, “Runs on this computer”) and two views: Welcome and Key (section 4.1). The headline is one sentence with no italic half. |
| 2 | The sample was a small link under the key form, and its note repeated what the practice banner says. | “Open the free sample contract” is the primary button of Welcome. “Check your own contract” opens Key. **Removed strings:** the italic headline half, “Or try a sample contract first, free”, and “One label in it is wrong on purpose. Find it, and see why real reviews need checking too.” on this page. The practice banner on the review still says it. |
| 3 | The key intro was joined to the headline's lede. | The lede is one sentence. The OpenRouter-key sentence moved to the Key view, with the cost: “It runs on your computer with your own OpenRouter key, the account that pays for the AI. A typical review costs about $0.30 to $0.60.” |
| 4 | A pasted key often has spaces or a line break around it. | The field removes them and says “Spaces removed.” **New string.** |
| 5 | Two primary buttons in one card would compete. | Each view has one primary button: “Open the free sample contract” in Welcome, “Save key” in Key. |
| 6 | The reading log showed finished and running lines alike (design-system 8.3). | Finished lines are ink and upright. The line of the step still running is graphite italic, with no dash (owner, 15 Nov 2026: only pencilled labels are dashed). No words changed. Stopped lines keep the Unsure colour. |
| 7 | The review had no sign on the page that a pin's label was done. | A pin is an outline until its label is decided, then filled. Its accessible name ends “, checked” or “, not checked”. The list row says the same to a screen reader, in hidden text. |

### 6.15 Window tabs, folding sidebar, switch, stepper, load dialog and pie, 15 Nov 2026

The owner asked for these, with pictures of other apps. The deck, the prototype, the spec and the design system were changed together. Words that were new, changed or removed:

| # | Change | Words |
| --- | --- | --- |
| 1 | Window tabs on every page except First launch and the prototype map. | **New:** Home · New review · Close tab, [name] · Open reviews. |
| 2 | The sidebar folds to an icon rail. | **New:** Collapse menu · Expand menu. |
| 3 | The Private mode dropdown (the “badge”) became a switch. Off asks once, on is one click. | **New:** Private mode · Private mode on · Private mode off (toasts). **Removed:** “Private mode: On” as the badge, “Turn private mode off…” as a menu item, and the toast “Private mode stays on”. |
| 4 | The four steps lost their numbers and became a stepper that moves. | **Removed:** “1”, “2”, “3” and “4” before the step names. Names kept: Contract, Contract check, Privacy check, Review. |
| 5 | “Upload” became “Load file”, and it opens a dialog. | **New:** Load file · Drop the contract here · Choose a file · Reading page 3 of 5 · Contract loaded · 5 pages · 45 clauses found · Done. **Changed:** “Upload a Word version” is now “Load a Word version”. |
| 6 | The two party cards became one. | **New:** the tags “Your party” and “Other side” sit by each party. Name and Address are in each block. |
| 7 | The review's 3 px bar became a pie, now also beside the title and in the tab. The rows lost their tick, and the group counts went faint. | **Changed:** “Every position is checked” and “Done. Every position is checked and you've read the rest.” are the counter. “To finish, read the not-covered parts, then tick the box in Not covered.” and “You can write the message now.” are the shorter notes. **Removed:** the 3 px bar (6.13, row 3). |
| 8 | The mixed state is a banner, not a badge value. | “Mixed: steps 1 and 2 ran in private mode, steps 3 and 4 didn't.” |
| 9 | The running footer follows the switch. | Off: “Private mode is off. The contract goes to AI models that may keep it.” |
| 10 | The review screen lost the Private mode switch (owner, 15 Nov 2026: “no point” in showing it there). The running footer now starts in step with the saved choice. | **Removed from the review:** the switch and its dialog. |
| 13 | The running screen lost the switch too (owner, 15 Nov 2026): the AI steps are already going, and private mode is chosen on the privacy check. The footer says it in words. | **Removed:** the switch in the bar. **Kept:** “Turn private mode off…” in the no-private-model stop, with its dialog and toast. |
| 11 | The running screen's four-part bar became a status pie beside the title, with the running small step under it (owner, 15 Nov 2026, after Linear's status icon). A list of the four stages was tried and rejected the same day. | **Changed:** the bar is gone. **New:** the eight small-step names in 4.6 (pipeline steps 5 to 11, Spec 6.1). |
| 12 | The “Run in background” button is gone (owner, 15 Nov 2026). It only showed a toast: Home already leaves the screen and the review keeps running. | **Removed:** Run in background · Running in the background (toast). **Changed:** the note under Cancel now starts “You can leave this screen.” |

Home's “Ready to check” gauge stays a solid disc. It does not show the share checked (design-system 5.8).

### 6.16 Review of all 16 screens against the three docs, 15 Nov 2026

One reviewer per screen compared the prototype with the spec, the design system and this deck. The owner decided the open points below. The decisions are already in the spec and the deck; this list is the record.

| # | Disagreement | Decision (owner, 15 Nov 2026) |
| --- | --- | --- |
| 1 | A mixed file: the spec and 4.3 said it blocks Continue, but its notice says the pages are skipped unless the user pastes their text. | It warns, and Continue works. Spec 14.2 and 4.3 now say so. |
| 2 | Delete buttons: design-system 4 said a destructive button is secondary, but every delete dialog uses the dark primary button. | The dialogs keep the dark primary button, never red. Design-system 4 now says so. |
| 3 | The running log line had a dashed underline, but only pencilled labels are dashed. | The dash is gone. The running line is graphite italic (design-system 4). |
| 4 | Number limits: 4.12 said 1–120, but starter position 9 has 0. | 0–120. Hint and error text changed. Reversed 15 Nov 2026: the screen follows Spec 4.1, so 0 or more, and percentages 0 to 100. |
| 5 | “Try again” on the error page opened a working review. | It stays on the error page. |
| 6 | Strings the deck lacked: the Customers empty state, the report summary, the report footer, the greeting and sign-off, the late-payment ask line, and “No playbooks match”. | Drafted and added to 4.8, 4.9 and 4.13. |
| 7 | Spec lines older than the deck: the review counter (thin bar, privacy badge, “35 parts not covered”), the Home line “11 of 11 positions checked”, the privacy legend and “Private mode default”. | The spec follows the deck. |
| 8 | Not covered held 35 parts, but clauses 1.1 and 14.6 were listed nowhere. | Both are listed, so the count is 37 everywhere. |
| 9 | Sample data disagreed: Customers counts against Playbooks, the dates on Home and Settings, and clause 14.5 did not hold the name “Ms Jones” that the privacy check asks about. | Customers counts follow Playbooks (1, 0, 0). “Today” in the prototype is 5 Nov 2026, so auto-delete dates follow it. Clause 14.5 now names Ms Jones. |
| 10 | The first-launch headline was a fixed 32 px, but design-system 6 says fluid 32–42 px. | Fluid. |
| 11 | The hidden-text chip: design-system 5 said “outlined in the contract”, but the deck says “Hidden text”. | “Hidden text”. |
| 12 | Stage 2 added a blocking input state, a file or paste that holds a NUL character, and the deck had no words for it. | “Not text” is added to 4.3 (owner, 19 Nov 2026), with the spec lines and the prototype states. |

# privacy

## Purpose
Find personal data in clauses and turn it into placeholder text.

## Spec
`docs/spec.md` sections 4.2 and 8, and section 6.1 steps 3 and 4.

## Input shape
`PrivacyInput` holds the document, its clauses, the typed parties and the defined
terms. Its fields are `document` (`Document`), `clauses` (`tuple[Clause, ...]`),
`parties` (`tuple[Party, ...]`) and `terms` (`tuple[DefinedTerm, ...]`).

The detector is passed in through the `PiiDetector` port of `core`:
`find(text: str) -> tuple[PiiSuggestion, ...]`. It sees the whole text once and
returns spans in whole-text offsets counted in code points. The adapter that
implements the port is built in stage 7; `FakePiiDetector` stands in for it in
tests and in the command-line run.

## Output shape
`PiiSuggestion` holds one flagged span: `span`, `kind` (a `PlaceholderKind`) and
`source` (a `PiiSource`).

`PlaceholderEntity` holds one placeholder: `id`, `kind`, `number` and every
`span` of that name.

`PrivacyCorrection` holds one change to the privacy list: `action` (a
`CorrectionAction`), `kind` (a `PlaceholderKind`) and `texts`, the texts the
change touches. A change is saved as a raw record
(`RawKind.PRIVACY_CORRECTION`) and never edited (D1).

`PlaceholderText` holds `text`, the entities and the `segments`. Each `Segment`
holds `kind`, `sent`, `original` and `entity_id`. Its three kinds are:

- `COPY`: the same characters in both texts;
- `ENTITY`: a name span in the contract and its token in the sent text;
- `ESCAPE`: one marker character in the contract and its escaped form in the
  sent text.

The segments tile both texts, so a quote maps back exactly.

`OpeningParty` holds one party as the contract names it: `name`, `address` (or
`None`) and `role`, the words inside the quotes, such as `the Agency`.

`NamesReplaced` holds `text`, the typed text after the replacement, and
`replacements`, a tuple of `NameReplacement`. Each `NameReplacement` holds
`span` (in the new text), `name` (the name as the user wrote it in that
text) and `placeholder` (such as `⟦Person 1⟧`).

## Public calls
Each call is pure (T1): it reads no file, clock or network, and it prints
nothing.

- `PrivacyInput`: the input shape above. It raises nothing and has no effects.
- `anonymise(document, entities)`: Input: a document and its entities. Output:
  the `PlaceholderText`, the entities as given, and the segments. Raises:
  `ValueError` with `privacy: duplicate entity id`, `privacy: duplicate
  placeholder`, `privacy: entity has no span`, `privacy: entity span is
  outside the text`, `privacy: entity span is empty`, `privacy: entity spans
  overlap` or `privacy: a placeholder number starts at 1`. Effects: none.
- `apply_corrections(text, suggestions, corrections, clauses)`: Input: the
  contract text, the found suggestions, the saved changes in order and the
  clauses. Output: the new suggestions: the kept rows are removed and the typed
  texts are added, then overlaps resolve and spans split at sentence starts.
  A party-details place is never removed by a keep. A typed place wholly inside
  a found place adds nothing. Raises: nothing. Effects: none.
- `dump_privacy_fixture(case)`: Input: a `PrivacyInput` whose document is a text
  document. Output: the fixture text, ending in one newline. Raises:
  `ValueError` with `privacy sample: text documents only`, `privacy sample:
  kind <kind> is not a text kind`, or a structure message from the input check
  (see the Sample fixture section). Effects: none.
- `find_contact(text, left_out, party_name)`: Input: the contract text, the
  hidden and deleted places in it and the name of one party. Output: the name to
  write to, or `None` when it is not sure. A company gives the one person who
  signs for it, then a comma and the company: "Sarah Jones, Brightline Studio
  Ltd". The line must say "Signed (or Executed) for and on behalf of [company]
  by [name]" or "Signed by [name] for and on behalf of [company]". Two signers,
  a blank, one word, an initial and a name in capitals are not sure. A party
  with no company ending gives its own name only when it signs for itself
  ("Signed by Karim Benali") or starts with a title such as "Mr", and nothing in
  it or beside it names an organisation. Text in a left-out place is never read.
  Raises: nothing. Effects: none.
- `find_doubts(document, entities, terms)`: Input: the contract, the final
  entities and the defined terms. Output: the doubts, in text order, each a
  `Doubt` with a span and a `DoubtCode`, sorted by place and then by code, with
  no duplicate. A doubt never changes what is replaced. Raises: nothing.
  Effects: none.
- `find_opening_parties(text, left_out, terms)`: Input: the contract text, the
  hidden and deleted places in it and the defined terms. Output: the parties of
  the opening lines, in the order of the contract, each an `OpeningParty`, or an
  empty tuple when one of them is not sure. It reads two forms, before the first
  numbered clause: a "Parties" block with one numbered entry for each party, and
  "between X ... and Y ...". Each party needs a quoted role that is a defined
  term. A blank such as `[Name]` is not a name, and a name that joins two with
  "and", or that could go on ("University of Leeds"), is not sure. An address
  needs clear words, such as "whose registered office is at", and a digit. Text
  in a left-out place is never read. Raises: nothing. Effects: none.
- `find_personal_data(case, detector, side_words=frozenset())`: Input: a
  `PrivacyInput`, a detector and the words of the playbook's side. Output: the
  kept suggestions, sorted and with no overlap. Raises: `ValueError` from a
  finder or a later step, and any error from the detector, which is never
  caught. Effects: none.
- `release_role_words(suggestions, text, party_spans, side_words, party_words)`:
  Input: the suggestions, the contract text, the spans of the party card, the
  words of the playbook's side and the folded words of the party names on the
  card. Output: the kept suggestions, in input order. A suggestion is released
  when its source is neither `PARTY_DETAILS` nor `USER`, its folded text is one
  role word or one side word that is a word of a role word, it is not a word of a party name on the card, and
  its span overlaps no party span. Raises: nothing. Effects: none.
- `find_typed(text, typed)`: Input: the contract text and a typed text. Output:
  every whole-word place of the typed text, as spans of `text`. Case does not
  matter, except that one word typed with a capital matches only places that
  start with a capital. Raises: nothing. Effects: none.
- `group_entities(document, suggestions)`: Input: a document and its
  suggestions. Output: one numbered entity for each name, in first-place order.
  Raises: `ValueError` with `privacy: suggestion span is outside the text` or
  `privacy: suggestions overlap`. Effects: none.
- `governing_law_places(text)`: Input: one text, usually a governing-law
  clause. Output: the kept place of every governing-law phrase in it, in order,
  as spans of `text`. It reads the owner's closed place list and never edits it.
  Raises: nothing. Effects: none.
- `kept_rows(corrections)`: Input: the saved changes in order. Output: the rows
  the user left in the contract, each as a kind and its texts, in the order they
  were kept. A restore removes a row and an add removes the added texts from it.
  Raises: nothing. Effects: none.
- `load_privacy_fixture(text)`: Input: fixture text written by
  `dump_privacy_fixture`. Output: the `PrivacyInput`. Raises: `ValueError` with
  the prefix `privacy sample: ` when the text is not a well-formed text fixture
  (for example `privacy sample: not JSON`). Effects: none.
- `placeholder_token(kind, number)`: Input: a placeholder kind and its
  number, from 1. Output: the token that stands for that name.
- `map_to_original(placeholder, span)`: Input: the placeholder text and a
  non-empty span of its sent text. Output: the matching span of the contract,
  with an edge inside a placeholder snapped out to the whole name. Raises:
  `ValueError` with `privacy: span is outside the placeholder text` or
  `privacy: an empty span has no place`. Effects: none.
- `regroup_entities(document, entities, corrections)`: Input: the document, the
  entities and the saved changes in order. Output: the entities after the merges
  and splits, numbered again by kind in first-place order. A merge or split
  whose text is gone changes nothing. Raises: nothing. Effects: none.
- `render_privacy_report(case, entities, placeholder)`: Input: the privacy
  input, its entities and its placeholder text. Output: the report text (see
  below). Raises: none. Effects: none.
- `replace_known_names(text, entities, original_text)`: Input: the typed text,
  the confirmed entities and the contract text. Output: the `NamesReplaced`,
  with every known name replaced by its placeholder. Raises: nothing. Effects:
  none.
- `contract_still_has(name, placeholder_text)`: Input: a name and the
  placeholder text of the contract. Output: `True` when the name, in the same
  case, stands in that text as a whole word outside every token. Raises:
  nothing. Effects: none.
- `without_words_the_contract_sends(entities, original_text, placeholder_text)`:
  Input: the confirmed entities, the contract text and its placeholder text.
  Output: the entities with each company name that `contract_still_has` finds
  left out (with every span of the same match key); persons, addresses, ids
  and e-mails keep every span. Raises: nothing. Effects: none.
- `restore_reply(placeholder, document, reply)`: Input: the placeholder text,
  the document and an AI reply. Output: the reply with each token replaced by
  the entity's first place. Raises: `ValueError` with `privacy: entity has no
  span`, `privacy: entity span is outside the text` or `privacy: unknown
  placeholder`. Effects: none.
- `restore_text(placeholder, document)`: Input: the placeholder text and the
  document that it came from. Output: the whole contract text, with each copied
  part taken from the sent text. Raises: `ValueError` with `privacy: segments
  do not tile the texts`. Effects: none.

## Rules
**Source priority and the cut rule.** Overlaps are resolved in this order:
`USER`, `PARTY_DETAILS`, `PATTERN`, `RULE`, then `NER`; then the longer span,
the earlier start and the kind rank of `TIE_RANK`. A lower-priority suggestion
is cut around the kept span, never dropped whole, so the part outside a kept
span may be a fragment. A fragment with no letter or digit is dropped.
One fragment joins instead: a `RULE` company piece that is only a comma and a
company ending (`, Inc`), and that starts where a person or company span stops,
becomes part of that span, which keeps its kind and source.

**The allow-list and question 11.** A defined term stays readable. It is kept
unless it is the name of a party, or all of its words belong to a person or
company name inside its own definition (the Mercury rule). A term that only the
detector flags stays readable.

**A name before a company ending.** A name found by a signature line, an
honorific or a job title is a company, not a person, when a company ending
stands right after it (`Signed by Beta Gadgets, Inc.`). Its other forms are
companies too, unless the same place is also found as a person.

**Short names of found companies.** A company that nobody typed is found where
its ending is written. The same name without its endings is then hidden too,
also without a part in brackets, where it starts with a capital (`Beta Gadgets`
after `Beta Gadgets, Inc.`).

1. A one-word short name is not hidden when the contract also writes the word in
   small letters outside a web or mail address.
2. These are never a short name: role and legal words (with `the`, `and`, `of`
   and `&`), company endings only, and a place on the owner's list.
3. A short name whose words are all inside a typed party that is read as a person
   is left alone.
4. A defined term made only of words of the short name, whose definition holds
   the full name (or the short name, when it has several words), is a nickname.
   Its capital copies are hidden, also when rule 1 stops the short name itself.

**The governing-law place.** A place on the owner's closed list stays readable.
A suggestion that runs into the place is cut at its edges, except a person or
company span, which stays whole.

**The sentence cut.** A detector span that crosses a sentence start is cut at
the start, and each piece is kept. A piece that is only white space is dropped.

**Role words and side words.** The find step releases a suggestion that is only
a role word (`ROLE_WORDS`, such as "customer" or "provider") or a word of the
playbook's side, unless it is on the party card. A `PARTY_DETAILS` or `USER`
suggestion is never released, so the user's own choice wins.

**Soft line breaks.** The code finders also read a copy of the text, the
same length, in which each soft break is a space: a line break is soft when
both lines hold text, the next line does not start a clause, the first line
does not end in `.`, `:` or `;`, and the first line is at least 60 percent of
the 90th-percentile line length, counted without trailing white space (blank
lines and clause starts end an item).
A break beside the `@` of an e-mail, or before a dot of its domain, is read
across in any line length, and the copy writes it as `x` so the address stays
one word. The results of both views are joined before the role words and the
overlaps are resolved. The detector still runs once, on the text. The rule is
in `soft_breaks.py`.

**Line ends.** A Windows line end (`\r\n`) reads as a space and a newline, and
an old Mac line end (a lone `\r`) reads as a newline, before any finder runs. The
view keeps the same length, so the finds of a Windows or Mac file match those of
a file with `\n`. The text itself is not changed, and the detector still gets it
as it arrived.

**Variant grouping.** The variants of one name share one entity by default.
Numbers run by kind in order of first appearance. A short form that fits two or
more full names gets its own placeholder, because code never guesses.

**Tokens and numbering.** Each entity becomes one token such as
`⟦Person 1⟧`. The number starts at 1 for each kind.

**The escape form.** The marker character `⟦` becomes `[` and `⟧` becomes `]`.
Each marker is its own `ESCAPE` segment; every other run of characters is a
`COPY` segment.

**Restoring a reply.** `restore_reply` puts back the contract text of the
entity's first place, which is the place with the smallest start.

**Mapping an edge.** `map_to_original` snaps an edge that falls inside a
placeholder out to the whole name.

**Known names in typed text.** The names are the contract text at each
entity span, so every variant counts, and each is grouped under its
entity's placeholder. Matching is on whole words with the wide fold; a
one-word name matches without regard to case (D19). A longer name wins over
a shorter name that it contains. A well-formed placeholder in the text is
left whole: no name is read inside it and it is not escaped, so running the
function on its own output changes nothing. Marker characters outside a
placeholder are escaped as `anonymise` escapes them.

**Real names.** The entities and the segment map hold real names from the
contract. They must stay out of logs and error messages.

**Look-alike letters.** In a word that mixes alphabets, each Cyrillic or Greek
letter that looks like a Latin one is read as that letter when `privacy`
searches. Outside a placeholder, the sent text keeps the letters of the contract.

**Typed companies.** A typed party is a company when its name ends in a company
ending: one of `EXTENDED_COMPANY_SUFFIXES`, or `llc`, `llp`, `plc`, `sa`, `sarl`,
`bv` or `nv` written with dots. Its name without any ending, and without a part
in brackets, is also a form of it.

**The company finder.** An ending can be in capitals, a part in brackets can
stand before it, and the part of a name after a tab is also read on its own.

## The printed report
The line kinds come in this order: `source`, `counts`, each `entity`, each
`span`, then each `text` line. The fields after the first word are:

| Line | Fields after the first word |
| --- | --- |
| `source` | the source name, then the source length |
| `counts` | `entities N`, `spans N`, `segments N` |
| `entity` | the id, the label and number (`Person 1`), then `places N` |
| `span` | the entity id, `start-end`, then the original text of the span |
| `text` | one piece of the placeholder text, one line for each piece between line breaks |

Every free-text field has each tab, carriage return and line break replaced by
one space.

The `span` lines hold the original text of each name, so the report of a real
contract holds real names. The report is for the developer and for the invented
sample. Do not send it to a log.

## Sample fixture
`sample_input.py` holds the input of `find_personal_data` for the sample: the
document, its clauses, the typed parties and the defined terms. `privacy` may not
import `ingest` or `links`, so the sample arrives as a committed JSON fixture and
a root test keeps it in step with both modules.

The format is `{"format": "clause-tracer-privacy-sample", "version": 1, ...}`
with these keys:

- `document`: `schema_version`, `source` (`name`, `kind`, `sha256`, `size`),
  `text` and `warnings` (`code`, `page`);
- `clauses`: `id`, `number`, `heading`, `level`, `parent_id`, `start`, `end`,
  `numbering_source` and `sentences` (`id`, `start`, `end`);
- `parties`: `name`, `address` and `yours`;
- `terms`: `term`, `definition` (`start`, `end`) and `uses` (`start`, `end`).

`dump_privacy_fixture` accepts text documents only: it refuses a document with
glyphs, pages or other non-text fields, and a source kind other than `text`,
`markdown` or `pasted`. `load_privacy_fixture` checks the JSON shape once at the
door. Both then run `_check_input`, which raises `ValueError` with the prefix
`privacy sample: ` on the first failure: a span outside the text, a level below
1, a duplicate clause or sentence id, a sentence outside its clause, a clause or
sentence out of order, or an empty party name.

The caller reads and writes the fixture. `privacy` code reads no file (T1).

`tests/goldens/` holds the expected report of the sample, written only by
`--update-goldens`.

## Known limits
- A person who is not a typed party and has no honorific, signature or job title
  is found only by the detector.
- A soft line break needs a full line before it (at least 60 percent of the
  90th-percentile line length). A name, company or address cut in a narrow
  column, in a short line or in a table cell is not joined, so it stays
  readable where the break falls. A typed party name still matches across any
  break, and a typed name still matches across a clause start.
- The pattern finders (email, phone, ID and bank values) read each run of white
  space, a line break too, as one space. A phone or keyword ID value does not
  run into a line that starts like a clause number (`3.`, `3.1`, `3 The`) or a
  list mark (`(2)`), so the rest of such a value stays readable there. An email
  is read across a break only beside its `@` or before a dot of its domain.
- A number at the start of the next line can be taken into a phone or ID value
  when it does not look like a clause number. This hides more, not less.
- A lower-priority suggestion is cut, so the part outside a kept span may be a
  fragment; punctuation-only fragments are dropped.
- A company ending left over after a space, not a comma, is not joined: with the
  typed party `Beta Gadgets Inc.`, the text `Beta Gadgets Limited` gives a second
  company placeholder over `Limited`.
- An `NER` match does not remove a defined term from the allow-list.
- Only `Ltd` and `Limited` swap.
- The address rule reads UK, US, Canadian and street-word styles. An address
  chain longer than 5 comma segments or 120 characters keeps its last part
  hidden (the nearest segments before the postcode, at most 5 and at most 120
  characters) and its earlier part readable. A chain whose nearest segment
  alone passes 120 characters gives the postcode alone.
- IBAN length per country is not checked.
- A name with an apostrophe or a hyphen (`O'Neil`, `Anne-Marie`) can be found in
  part: a one-word form such as `Neil` or `Anne` matches the word on one side of
  the mark, and the rest of the name stays readable. Only the check on real
  contracts closes this limit.
- A company name, a person name or a street word that starts with a capital
  outside Latin-1, such as `Łukasz` or a Greek or Cyrillic name, is not found:
  the patterns read A to Z and the Latin-1 capitals.
- A one-word company name that the contract also writes in small letters stays
  readable.
- A nickname with a word that is not in the company name (`BetaG`) stays
  readable.
- A role word that is not on the list and is also a short name is hidden
  (`Purchaser` for `Purchaser LLC`). The user can untick it.
- A short name that fits two longer names gets its own placeholder.
- A word that the company rule reads as an ending can make a wrong short name
  (`Acme-related SAS`).
- A US state code that is also a word (`ID`, `OK`, `OR`, `IN`, `ME`, `HI`, `LA`,
  `DE`) before five digits is replaced as a ZIP, so `Employee ID 12345` becomes
  an address (owner decision of 22 Nov 2026).
- An honorific before a company name stays inside the company span (`Mr
  Brightline Studio Ltd`).
- `Signed by Jane Roe, Limited Partner` reads as a company, because the company
  rule already reads `Jane Roe, Limited` as one. The name stays hidden.
- A company name with a comma before `NV` (`Delta, NV`) is not found, because
  `NV` is also the US state Nevada. `Delta, N.V.` and `Delta NV` are found.
- Non-UK bank formats and national ID numbers other than the NINO are left to
  the detector.
- A bare 8-digit company number needs a keyword, and only the 15 prefixes of
  `COMPANY_PREFIX` are found.
- A GB VAT number is found bare only with the `GB` prefix.
- A cue-less number that passes the Luhn check and starts with 3, 4, 5 or 6 is
  replaced as a card, and a card in 4-6-5 spacing is not found.
- A NINO in lower case is not found.
- The governing-law rule keeps only the places of a closed list that the owner
  writes, and two wordings of the clause.
- A phone shape with no cue gate also replaces a reference such as
  `ref 0123 456 7890`.
- A keyword ID value can run into a following number (`1234567 5`).
- A common-word name (layer 3) at the start of a sentence stays readable when no
  honorific, `'s` or earlier use shows it is a name.
- A defined term that only the detector flags, with no finder naming the full
  name, stays readable (it is allowed).
- Only `NER` spans are joined when they overlap.
- A word written wholly in Cyrillic or Greek letters is not read as Latin. Only a word that mixes alphabets is.
- The detector reads the contract as it is, with its look-alike letters.
- The detector marks some ordinary words and table rows as names (on the sample: "Agreement", "Time", "VAT", "Schedule"). The app has no filter for them (question 10).
- `LIMITED` or `INCORPORATED` in capitals after a word that is not on the list reads as an ending.
- A heading or role word in capitals can stay inside a company name (`ADDENDUM TO`, `CEO`), so the name without it can stay readable.
- A web-style name (`BETA.COM, INC.`) is read from the part after the dot, so the part before the dot stays readable.
- The ending `Limited Liability Company`, spelled out, is not read.

## Depends on
core only. The detector is passed in by cli.

## Run alone
`.venv/bin/uv run python -m clause_tracer.privacy`

Use `--input <path>` to read another privacy fixture.

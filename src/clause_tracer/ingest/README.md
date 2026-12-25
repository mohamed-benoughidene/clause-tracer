# ingest

## Purpose
Read a text file, a Markdown file, pasted text, a Word file or a PDF, and
split it into clauses with sentence ids.

## Spec
`docs/spec.md` section 6.1, steps 1–2.

## Public calls

### `read_file`

`read_file(data: bytes, *, name: str, on_page: Callable[[int | None], None] | None = None) -> Document`

Reads a file of any kind. The bytes decide the kind first: an OLE2 file
raises `OldWordFileError`, a PDF header in the first 1,024 bytes gives PDF,
and a zip gives WORD; only then does the name decide between Markdown and
text. Raises `InputTooLargeError` over 20 MB or 50,000 hidden items. Text and
Markdown go to `read_text_file`, with the same errors. A Word package goes to
`read_word_file`, with the same errors. A PDF goes to `read_pdf_file`, which
is the only reader that gets `on_page`. No side effects.

### `read_text_file`

`read_text_file(data: bytes, *, kind: FileKind, name: str) -> Document`

Reads a text or Markdown file. `kind` is `FileKind.TEXT` or `FileKind.MARKDOWN`;
another kind raises `ValueError`, which is a bug in the caller. Reads strict UTF-8.
Raises `InputTooLargeError` over 20 MB, 50,000 words or 50,000 hidden items,
`NotUtf8Error` for bytes that are not UTF-8, `NotTextError` for a NUL
character, and `EmptyInputError` when no character other than spaces, line
breaks and byte-order marks is present. No side effects.
`DOCUMENT_SCHEMA_VERSION` is the version it writes (2).

### `read_pasted_text`

`read_pasted_text(text: str) -> Document`

Reads pasted text exactly like a text file. Raises `InputTooLargeError` over
20 MB, 50,000 words or 50,000 hidden items, `NotUtf8Error` for a lone
surrogate, `NotTextError` for a NUL character, and `EmptyInputError` when no
character other than spaces, line
breaks and byte-order marks is present. The character count is checked before
the text is encoded. For a text with too many characters the error's context
holds `size_chars`; for one with too many bytes it holds `size_bytes`. Both hold
`limit_bytes`. No side effects.

### `read_word_file`

`read_word_file(data: bytes, *, name: str) -> Document`

Reads a Word file. The bytes must be a Word package: another kind raises
`ValueError`, which is a bug in the caller, and an OLE2 file raises
`OldWordFileError`. Raises `InputTooLargeError` over 20 MB, 50,000 words or
50,000 hidden items, `NotTextError` for a NUL character, `EmptyInputError`
when the body has no visible character, and `UnreadableFileError` when the package or a part is
refused. The reasons are `zip_invalid`, `zip64`, `too_many_members`,
`duplicate_member`, `zip_encrypted`, `not_a_word_file`, `size_mismatch`,
`zip_overlap`, `doctype`, `xml_invalid` and `word_alt_chunk`. When `lxml` runs
out of memory the call raises `MemoryError`, which the child process of `cli`
reports as `UnreadableFileError` with reason `memory`. Every
part is read inside the size caps and parsed with the hardened parser. No
side effects.

The text is the body as Word draws it:

- one line for each paragraph, each ended by `\n`;
- one line for each table row, its cells joined by `\t`; the paragraphs of
  one cell are joined by one space, and a nested table is flattened with
  `\t` between its cells and one space between its rows;
- a list number at the start of its paragraph, followed by exactly one space;
  a numbered paragraph in a table cell is counted in text order, like one in
  the body;
- `\t` for `w:tab` and `w:ptab`, `\n` for `w:br` and `w:cr`, `‑` for
  `w:noBreakHyphen`, and nothing for `w:softHyphen`;
- the cached result of a field, never its instruction;
- the accepted view of the tracked changes: the content of `w:del` and
  `w:moveFrom` is dropped, the content of `w:ins` and `w:moveTo` is read, and
  a deleted paragraph mark joins the next paragraph with no separator;
- a text box after the paragraph that holds it, read once;
- `mc:AlternateContent` once: the `Choice` branch when there is one, else the
  `Fallback` branch.

The default paragraph style and the default character style apply to a
paragraph or a run that names none, or that names a style the file does
not hold.

What it flags, in `Document.hidden`:

| Finding | Reason | Span |
| --- | --- | --- |
| A hidden run | `WORD_HIDDEN_RUN` | Over its words, or none in side text |
| White text on white, or text in the colour of its fill | `LOW_CONTRAST` | Over its words |
| Print under 2 points (`WORD_TINY_HALF_POINTS`) | `TINY_FONT` | Over its words |
| A comment | `COMMENT` | Over the commented words, or none |
| A part Word never shows | `WORD_PART_NEVER_SHOWN` | None |

A comment on a footnote or an endnote that the body references is not
flagged. It is in `Document.side_text` with no span. A comment on a header
or a footer is flagged as never shown. A comment whose words are not marked
at all is flagged `COMMENT` with no span.

A hidden or tiny run inside a note is flagged `WORD_HIDDEN_RUN` with no
span.

A comment's words, a note's words, and a header or footer stay out of
`Document.text`. They are in `Document.side_text`, in this order: comments
with their span, then the referenced notes, then the others, then headers,
then footers.

Tracked changes are in `Document.tracked_changes`, in document order, with
the earlier wording, the new wording, the author and the span of the new
wording. A change inside a content control, a hyperlink or any other
wrapper is listed too, and one change never crosses the edge of a wrapper.

The warnings, in this order, are `WARNING_WORD_NUMBERING_UNKNOWN`
(`word_numbering_unknown`) when a list format cannot be rebuilt,
`WARNING_WORD_SYMBOL_UNREAD` (`word_symbol_unread`) when a symbol or a symbol
font may show a missing or wrong character, `WARNING_WORD_NOTES`
(`word_notes`) when the file has a footnote or an endnote, and
`WARNING_NOT_ENGLISH` (`not_english`) when the text does not look English.

Known limits:

- Near-white colours such as `FEFEFE`, and theme colours, are not flagged.
- Table cell fills and table styles are not read.
- The labels `1)`, `A.`, `I.`, `a.` and `i.` are rebuilt in the text, but
  `split_clauses` does not read them as clause numbers.
- A list start over `WORD_MAX_LIST_START` (32,767) is read as 1, and a letter
  list past 780 (30 repeats of `z`, `WORD_MAX_LETTER_REPEATS`) is unknown.
- The last explicit `w:vanish` value wins; Word's toggle rule is not used.
- A text box is placed after its paragraph, not where the box sits.
- Only the body is checked for symbols; comments, notes, headers and footers
  are not.
- A Word file has no glyphs and no pages.

### `read_pdf_file`

`read_pdf_file(data: bytes, *, name: str, on_page: Callable[[int | None], None] | None = None) -> Document`

Reads a PDF with real text. The bytes must be a PDF: another kind raises
`ValueError`, which is a bug in the caller, and an OLE2 file raises
`OldWordFileError`. Raises `InputTooLargeError` over 20 MB, 1,000 pages,
50,000 words, 400,000 characters or 50,000 hidden items, `EncryptedPdfError`
when a password is needed, `ScannedPdfError` when every page is scanned, `EmptyInputError` when
no visible character is present, `NotTextError` for a NUL character, and
`UnreadableFileError` when the file is refused, with a reason: `pdf_invalid`,
`pdf_open_failed`, `page_size_invalid` or `pdf_geometry_invalid`. `on_page`
takes each page number as work starts and `None` after the last page. The
reader has no clock: the caller owns the clock.

The text is built from the characters PDFium returns, in its order, which is
the order of the content stream:

- a character is written from its code, never from the text range PDFium
  gives;
- a line break comes from a baseline that moved, measured across the direction
  of the text, by more than 0.7 of the drawn size (`LINE_BREAK_RATIO`), so a
  superscript stays on its line, and from a change of direction of more than
  10 degrees (`DIRECTION_BREAK_DEGREES`);
- a ligature is one glyph and two letters in the text;
- a line-end hyphen is written as `-` with its own glyph;
- the two halves of a character above U+FFFF are one character;
- a character that cannot be read is written as `�` and lies in an
  undecodable span: code 0, U+FFFD, a noncharacter (U+FDD0 to U+FDEF, and the
  codes that end in `FFFE` or `FFFF` on each plane), a control character other
  than a tab, a lone surrogate, or a character whose Unicode map is missing;
- a space that PDFium generated has no glyph, and a generated line break is
  dropped, because the reader writes its own line break.

`Page` and every `PageBox` are in the page as it is shown: after rotation and
inside the box PDFium gives, with a top-left origin in PDF points. A page
whose shown size is zero raises `page_size_invalid`, a page whose geometry is
not finite raises `pdf_geometry_invalid`, and a page that PDFium cannot load,
or whose text page it cannot make, raises `pdf_invalid` with the page number.

Furniture is a line in the top or bottom 8% of the page whose folded text,
with each run of digits replaced by `#`, appears on at least half of the pages
and on at least 3. A document of 1 or 2 pages has none. Furniture is marked in
`Document.furniture`, never removed.

A page is scanned when it draws an image and has fewer than 50 readable
characters: no white space, no generated character, no unreadable character,
and nothing in the invisible render mode. When every page is scanned the call
raises `ScannedPdfError`. A scanned page in a mixed file gives
`WARNING_SCANNED_PAGE` with its page number, and its invisible text stays in
`Document.text`.

The contrast check renders a page in greyscale at twice its size and reads
the pixels inside each glyph's box, widened by one pixel. A character is low
contrast when its fill alpha is under 26 of 255, or when the spread of the
pixels in its box is under 24 levels. Text from 6 to 8 points and a light
watermark stay unflagged. A page over 25 million pixels at that scale is not
rendered: its fill is still checked, and the page gives
`WARNING_CONTRAST_NOT_CHECKED`.

Text in an optional-content layer that is switched off stays in
`Document.text` and gets `HIDDEN_LAYER`. PDFium returns the text of that
layer and the layer's name, and `pikepdf` supplies which names are off. A
name is the stored bytes, decoded one byte to one character, on both sides,
so a name in UTF-16, in PDFDocEncoding or with a non-ASCII letter matches
too. A name is a key for matching; it is never shown to a user. A text
object inside a form object takes the layer of the form that draws it, and
a name that both carry appears once. A
name shared by two groups counts as off when either group is off, on the
side of more false alarms. `WARNING_LAYERS_NOT_CHECKED` is given once when
`pikepdf` cannot read a file that PDFium opens.

What it flags, in `Document.hidden`:

| Finding | Reason | Span |
| --- | --- | --- |
| A character drawn under 2 points (`TINY_FONT_PT`) | `TINY_FONT` | Over its words |
| A character in render mode 3 | `INVISIBLE_TEXT` | Over its words |
| A box wholly outside the shown page | `OFF_PAGE` | Over its words |
| A fill alpha under 26 of 255 (`OPACITY_LIMIT`), or a rendered spread under 24 levels (`CONTRAST_SPREAD_LIMIT`) | `LOW_CONTRAST` | Over its words |
| A character in a layer that is switched off | `HIDDEN_LAYER` | Over its words |
| A zero-width character, a bidi control or a tag character | `ZERO_WIDTH`, `BIDI_CONTROL`, `TAG_CHARACTER` | Over the character |

A character can have more than one reason, so it then gets one finding for
each. The opacity test and the contrast test give one `LOW_CONTRAST` finding,
not two. The contrast test skips tiny text, which the tiny-font test already
flags.

The warnings, in this order, are `WARNING_PDF_COPY_OFF` (`pdf_copy_off`) when
the file forbids copying, `WARNING_UNDECODABLE_PAGE` (`undecodable_page`) for
each page with more than one character in twenty unreadable,
`WARNING_SCANNED_PAGE` (`scanned_page`) for each scanned page of a mixed file,
`WARNING_PDF_FORM_FIELDS` (`pdf_form_fields`) for each page that draws a form
field holding a value, `WARNING_PDF_ANNOTATIONS` (`pdf_annotations`) for each
page that holds a comment, a text box, a stamp, a drawing or another addition,
`WARNING_LAYERS_NOT_CHECKED` (`layers_not_checked`) when `pikepdf` cannot read
the optional-content layers of a file that PDFium opens,
`WARNING_CONTRAST_NOT_CHECKED` (`contrast_not_checked`) for each page that is
too large to render for the contrast check,
and `WARNING_NOT_ENGLISH` (`not_english`) when the text does not look English.
Every kind can also carry `WARNING_LOOKALIKE_LETTERS` (`lookalike_letters`),
once for the document, when the text holds a word that mixes Latin letters or
digits with Cyrillic or Greek letters that look like them.
The value of a field is read, never its text: a widget whose own `/V` or whose
form field's value is neither empty nor `Off` is filled. A page whose only
words sit in fields has no text, so the file is refused as empty. A form
field, a link and the popup of a comment are not additions.

Known limits:

- The text follows the order that the file stores. A two-column page stored
  one column after the other reads column by column. A file that stores one
  line across both columns, then the next, gives mixed columns, with no
  warning.
- A reversed content stream is read in its drawn order.
- Sideways text is read as whole lines, but the order of lines is PDFium's,
  and in some sideways layouts a later line comes first.
- A signature page with a scanned signature can be named scanned.
- A data line in the band that repeats, such as a total on every page, is
  marked as furniture.
- A header that changes with each chapter is not found.
- The text of a form field is not in the document, and a page whose only words
  are in fields is refused as empty.
- The words of a comment, a text box, a stamp, a drawing or another
  annotation are not read; the page is named. A highlight or a line through
  text is named too. A word struck out or marked for removal by an annotation
  is still read as normal text; the page is named. A page whose only words are
  in additions is refused as empty.
- XFA forms are not checked.
- A superscript that moves the baseline by more than 0.7 of its size starts a
  new line.
- A font with no Unicode map gives characters that are all undecodable.
- A character map that gives U+FFFF gives no unreadable character: PDFium
  returns the character's own code, and the page gets no warning for it.
- Text drawn twice at one place is read from the first copy only.
- The tags of a tagged PDF (`/Artifact`) are not read.
- A layer set by `/OCMD`, by `/Usage` or by `/AS` is not read, and neither is
  a layer set on a form's own `/OC` entry or one beyond the depth or object
  cap of the walk. A group without a `/Name` is not matched, so its text gives
  no finding.
- White text on a light grey fill, such as `D9D9D9`, is a known miss: the
  rendered spread is over the limit.
- Very pale grey text on white is flagged only from level `#E8` and lighter;
  `#E7` and darker are not flagged (measured 1 Dec 2026).
- One dark pixel in the widened box keeps the spread high, so white text next
  to it is a known miss.
- Text under other text or under a photo is a known miss: the render shows
  what lies on top.
- A duplicate glyph whose first copy is white and whose second is black raises
  nothing: the page shows the black copy.

### `split_clauses`

`split_clauses(document: Document) -> tuple[Clause, ...]`

Reads only `document.text`. Returns the clauses in text order, each with its
id, number, heading, level, parent, span and sentences. A blank text gives no
clauses. When no marker is accepted, the text is split by paragraph. No errors
and no side effects.

### `split_clauses_with_fixes`

`split_clauses_with_fixes(document: Document, fixes: Sequence[ClauseFix]) -> tuple[Clause, ...]`

Replays the user's fixes in order on the clause starts, then builds the
clauses. A `JOIN` at an offset removes the start there, so that clause joins
the one before. A `SPLIT` at an offset adds a start inside the clause that
holds it, with the id `manual-<offset>`. A clause that a split cuts inside its
heading has no heading. A split inside the opening text (the text before the
first start, when it is not blank) adds the first start, at level 1 with no
parent. A `JOIN` at the first start joins the opening text, when that text is
not blank. A `MOVE` moves the start of the clause that holds the offset to that
offset, and keeps its id and number. An `UNDO` takes back the last fix in
force. With no fixes it returns the normal split. It raises `ValueError` for a
fix that does not fit: a join where no clause starts, a join of the first
clause with blank text or no text before it, a move of the first clause, a
split or a move at a clause edge or outside every clause, an undo that does not
name the last fix, and any fix when the split has no numbered clause.

### `find_cut_boxes`

`find_cut_boxes(document: Document, clauses: Sequence[Clause]) -> tuple[CutBox, ...]`

Finds a numbered clause that ends in the middle of a sentence, when the next
clause starts with the end of that sentence. It gives a `CutBox` only when the
cut is certain. `CutBox` has `before` and `after` (the two clause ids),
`offset` (where a `MOVE` makes the sentence whole) and `words` (the part of the
sentence that is in the wrong clause). The owner's table
`tests/tables/cut_boxes.toml` holds the expected answers. No errors and no side
effects.

## Limits
`ingest/limits.py` holds the input limits of Spec 9 and the caps of stage 5.
Each value marked `[Assumption]` is tuned in testing.

| Name | Value | What it caps |
| --- | --- | --- |
| `MAX_FILE_BYTES` | 20 MiB | The bytes of one input file |
| `MAX_WORDS` | 50,000 | The words of the text |
| `MAX_ZIP_MEMBERS` | 2,000 | The members of a Word package |
| `MAX_XML_PART_BYTES` | 32 MiB | One parsed XML part |
| `MAX_PARSED_TOTAL_BYTES` | 48 MiB | All parsed XML parts of one file |
| `MAX_XML_DEPTH` | 256 | The nesting depth of one XML part |
| `MAX_XML_TEXT_BYTES` | 9,000,000 | The UTF-8 bytes of one run of text, one comment, one processing instruction, or the attributes of one tag |
| `MAX_PDF_PAGES` | 1,000 | The pages of one PDF |
| `MAX_PDF_CHARS` | 400,000 | The characters of the text of one PDF |
| `MAX_HIDDEN_ITEMS` | 50,000 | The hidden findings of one document and their boxes, counted together |

A hidden item is one finding or one box of a finding: a finding with `n`
boxes is `1 + n` items. The limit covers the findings of every reader of one
document, and a document over it is refused; the findings are never cut.

Known limits of this limit: a text of about 5,000,000 invisible characters
still ends as `UnreadableFileError` with reason `memory`, because the runs are
collected before the findings; and a PDF with more than 50,000 items in which
every page is scanned raises `InputTooLargeError`, not `ScannedPdfError`.

`cli` limits the process that reads a file: 60 s, 1 GiB of memory, 5 s for each
PDF page and a 64 MiB reply ([`cli` README](../cli/README.md)). `ingest` itself
has no clock.

## Thresholds
`ingest/_thresholds.py` holds the numbers that decide what a reader finds, and
`ingest/language.py` holds the last one. Each is an `[Assumption]`, tuned in
testing.

| Name | Value | What it decides |
| --- | --- | --- |
| `WORD_TINY_HALF_POINTS` | 4 | A Word run under this size, in half points, is tiny |
| `WORD_MAX_LIST_START` | 32,767 | The highest list start that is used |
| `WORD_MAX_LETTER_REPEATS` | 30 | The most repeats in a letter list label |
| `LINE_BREAK_RATIO` | 0.7 | How far a baseline moves, in drawn sizes, to start a new line |
| `DIRECTION_BREAK_DEGREES` | 10 | The change of direction that starts a new line |
| `LINE_GAP_FACTOR` | 3.0 | The gap, in glyph heights, that splits a line for the furniture test |
| `FURNITURE_BAND` | 0.08 | The share of the page height, at top and bottom, where furniture is looked for |
| `FURNITURE_PAGE_SHARE` | 0.5 | The share of pages on which a line must repeat |
| `FURNITURE_MIN_PAGES` | 3 | The fewest pages on which a line must repeat |
| `UNDECODABLE_PAGE_RATIO` | 0.05 | The share of unreadable characters that warns about a page |
| `SCANNED_MAX_READABLE` | 50 | A page with an image and fewer readable characters is scanned |
| `TINY_FONT_PT` | 2.0 | The drawn size, in points, under which text is tiny |
| `OPACITY_LIMIT` | 26 | The fill alpha, of 255, under which text is low contrast |
| `CONTRAST_SPREAD_LIMIT` | 24 | The pixel spread, in grey levels, under which text is low contrast |
| `CONTRAST_BOX_PAD_PX` | 1 | The pixels added around a glyph box for the contrast test |
| `RENDER_SCALE` | 2.0 | The scale at which a page is rendered |
| `MAX_RENDER_PIXELS` | 25,000,000 | The largest page that is rendered |
| `MIN_WORDS_TO_JUDGE` | 10 | The fewest words before the language is judged |

## Shapes it returns
A `Document` (from `core`). A text, Markdown or pasted input has no glyphs: it
leaves `undecodable`, `tracked_changes` and `side_text` empty, and its `hidden`
holds only the Unicode findings. A Word file fills `hidden`, `tracked_changes`
and `side_text`, and leaves `glyphs`, `char_map`, `pages`, `furniture` and
`undecodable` empty. Its `warnings` hold `not_english` when the text does not
look English, and the three Word codes above when the file calls for them. A
PDF fills `char_map`, `glyphs`, `pages`, `furniture` and `undecodable`, leaves
`tracked_changes` and `side_text` empty, and its `warnings` hold the PDF codes
above. Any kind adds `lookalike_letters` when the text holds a flagged word.

`split_clauses` returns `Clause` shapes, each with `Sentence` shapes in
`sentences`. `numbering_source` is `NUMBERING_NUMBERS` (`"numbers"`) when a
marker opens the clauses, `NUMBERING_PARAGRAPHS` (`"paragraphs"`) when no
marker is accepted, and `"manual"` for a clause the user made with a split fix.

A text that does not look English carries the warning `not_english`
(`WARNING_NOT_ENGLISH`). Lingua names the language of the text, and the warning
is set when that language is not English. A text of fewer than 10 words is
never warned about, because it is too short to tell (`[Assumption]`, tuned in
testing). The warning never stops the read: the user can go on with the
contract.

## Unicode checks

`find_invisible` runs on the text of every reader: text, Markdown, pasted
text, Word and PDF. It finds three kinds of hidden character and keeps them
in `Document.text`, flagged in `Document.hidden` (D1).

- A tag character is U+E0000 to U+E007F. One finding covers each run. The
  flags of England, Scotland and Wales are not flagged: U+1F3F4, then the
  tags of `gbeng`, `gbsct` or `gbwls`, then U+E007F. Any other tag run after
  a black flag is a message, and is flagged whole.
- A bidi control is U+202A to U+202E or U+2066 to U+2069. Each one is
  flagged.
- A zero-width character is U+200B, U+200C, U+200D, U+2060 or U+2065
  anywhere, and U+FEFF except at index 0. U+FFF0 to U+FFF8, U+1BCA0 to
  U+1BCA3, U+1D173 to U+1D17A, U+E0080 to U+E00FF and U+E01F0 to U+E0FFF
  are flagged anywhere too, because the wide fold drops them. A soft hyphen
  (U+00AD) is never flagged. The judgement marks, held in
  `JUDGEMENT_MARKS`, are flagged only when a letter
  stands before the run and after it, so `Müller`, `Ångström` and `5 μg`
  stay unflagged. One shape selector (U+FE00 to U+FE0F or U+E0100 to
  U+E01EF) after a CJK ideograph is not flagged either, so a Japanese name
  with a chosen glyph stays clean; two or more selectors are flagged.

Two findings of one reason that touch merge into one span. When the reader
has glyphs, each finding holds the distinct glyph boxes of its characters.
The known limits are that look-alike letters wait for stage 8 and a line-end
hyphen is kept. The wide fold drops every one of these characters, so a
keyword that an invisible character divides still matches.

## Clause and sentence ids
Clause ids come from the number and the order: `5.1`, `7.1(a)(i)`, `S1` and
`S1.2` inside a schedule, `p1` for a clause with no number, `5.1~2` when a
number appears twice, and `4` for `Article IV`. `number` keeps the digits as
the text writes them: `01.2` gives `01.2`, and its id is `1.2`.

Sentence ids add `.s1`, `.s2` and so on to the clause id (`5.1.s3`). A clause's
sentences cover the whole clause: each starts where the one before ends. The
clause number stays in the first sentence.

A line that ends in a colon ends a sentence, so a lead-in line such as
`1.1 In this Agreement the following words have these meanings:` is a sentence
of its own. A hard-wrapped line that ends in a colon in the middle of a sentence
also breaks there: a known limit.

A line with a tab between two cells, such as a row of a table, starts a
sentence. A tab only at the start or the end of a line does not, so a hanging
indent stays one sentence. A sentence of only spaces, tabs and line breaks joins
the sentence after it. A line of prose right after a table joins the last row,
and a Markdown table, which uses `|` and not tabs, stays one sentence: known
limits.

## What the splitter reads, and what it does not
At the start of a line it reads:

- decimal numbers, `5.` and `5.1` to `5.1.2.3.4`;
- bracketed items, `(a)`, `(i)`, `(A)`, `(1)` and `a)` and `i)`;
- the keywords `Clause 5` and `Article IV`, with ids in Arabic numbers;
- a bare `3 Payment`, but never on a line with a tab, never with a month name,
  and before any numbering only a bare `1`;
- schedule headings (`Schedule`, `Annex`, `Appendix`, `Exhibit`), which start
  numbering again.

A schedule marker opens a clause only when nothing follows the designation, or
a separator follows it: `·`, `:`, `-`, `–` or `—`. A line such as
`Schedule 2 to this Agreement ...` is body text.

A number counts only when it follows on from the numbering so far. Markdown
symbols before a number are looked past and stay in the text.

A numbered clause has a heading when its marker is a decimal number, a keyword,
a schedule or a bare number, the rest of its line is short, does not end like a
sentence, and every later line in the clause is blank. A bracketed item such as
`(a)` never has a heading. An unnumbered heading clause takes its own line as
the heading, and only when a marker follows it, the line comes after a blank
line, or it is the first line of the text and in title case: every word starts
with a capital letter, except the joining words a, an, and, by, for, in, of,
on, or, the, to and with after the first word. So a first line such as
`This Agreement is made on`, wrapped in the middle of a sentence, is not a
heading. A line that opens with `Signed`, `Executed` or `In witness whereof` is
a heading whatever its length. The clause of text before the first clause has
no heading.

The line of a short unnumbered heading ends a sentence: the next sentence starts
at the next non-blank line. A long signature line does not end a sentence. A
short first line in title case that is not a title also becomes a heading,
such as a name at the top of an address, a label such as `CONFIDENTIAL` or
`Page 1 of 5`, or the first line of a title wrapped over two lines: a known
limit.

A PDF keeps no table, tab or blank line, and `split_clauses` reads only
the text. So in a PDF a table row that starts with a number can be read as
a clause, and a real clause after the table can then lose its number; a
page header or footer stays inside the clause around it, or becomes a
heading of its own; a line that wraps before a number and a full stop can
be read as a clause; and a signature line can join the clause before it.
In a Word file, a signature line with no empty paragraph before it joins
the clause before it too.
These are known limits (question 26 of the stage 5 plan).

In the paragraph case, a blank line between two non-blank lines starts a new
paragraph; when the text has no such blank line, every non-blank line is a
paragraph. A line holding only spaces, tabs and byte-order marks counts as
blank. The first clause starts at 0 and the last ends at the end of the text.
The clauses cover the whole text: each starts where the one before ends.

It does not read:

- Confusable letters and line-end hyphen joins in the match key: stage 8.
- Cross-references, defined terms and schedule references: `links` finds them.
- `A)` and `1)` without an opening bracket; "Section 5" and other keywords; a
  keyword with a decimal number ("Clause 5.1"); Roman numbers without a
  keyword; and unnumbered headings longer than 8 words or 60 characters, except
  a line that opens with `Signed`, `Executed` or `In witness whereof`.
- A number that skips a value: the text that follows stays in the clause
  before the gap. A numbered list inside a clause becomes clauses of its own.
  A split can be fixed by hand at the contract check (stages 6 and 12).

## Samples
`samples/developer-agreement.txt` is the sample contract of Spec 14.5.
`samples/plain-paragraphs.md` is a short Markdown letter with no numbers.
`samples/developer-agreement.pdf` and `samples/developer-agreement.docx` are the
same contract as a PDF and as a Word file, each built by a script in `scripts/`.
[The samples README](samples/README.md) says what each file is, which tests read
it, and the credit for the adapted contract. Samples are test data, never real
contracts.

## Golden files
`tests/goldens/developer-agreement.outline.txt` and
`tests/goldens/plain-paragraphs.outline.txt` hold the outline of each text
sample. `tests/goldens/developer-agreement.pdf.outline.txt` and
`tests/goldens/developer-agreement.docx.outline.txt` hold the outline of the
PDF and Word samples. Regenerate them only with `--update-goldens`, in a commit
of their own, and ask the owner to read the diff.

The pictures of the PDF reading table are in `tests/goldens/pictures/`: each
`<name>.mask.png` is the highlight mask of one span, and the `<name>.png` beside
it is the composite a person opens to look at. Regenerate them only with
`.venv/bin/uv run pytest src/clause_tracer/ingest/tests/test_pictures.py --update-goldens`,
in a commit of their own, and ask the owner to open the composites. The pictures
are made on Linux only, and CI skips them on Windows with
`CLAUSE_TRACER_SKIP_PICTURES=1`.

## Owner tables
Only the owner edits these tables (Constitution T11):

| File | Columns | Owner task |
| --- | --- | --- |
| `tests/tables/clause_split.toml` | `id`, `text`, `numbering`, then the expected `clauses` | S2-M3-T5 |
| `tests/tables/not_english.toml` | `id`, `text`, `warned` | S2-M5-T3 |
| `tests/tables/word_reading.toml` | `id`, `body`, `numbering`, `text`, `hidden`, `tracked_changes`, `side_text`, `warnings`, `styles`, `comments`, `footnotes`, `headers` | S5-M3-T9 |
| `tests/tables/pdf_reading.toml` | `id`, `builder`, `args`, `text`, `furniture`, `undecodable`, `warnings`, `pages`, `error`, `details` | S5-M4-T12 |
| `tests/tables/hidden_pairs.toml` | `id`, `pair`, `kind`, `builder`, `args`, `hidden`, `warnings`, `text` | S5-M5-T7 |

The wide match fold's table lives in `core`: `core/tests/tables/match_fold.toml`
(owner tasks S2-M5-T1 and S5-M5-T8).

## Fuzzing
`tests/test_file_mutation.py`, at the top of the repo, changes the bytes of
eleven seeds: five Word files built in the test, the Word sample, four built PDF
files and the PDF sample. Each changed file is read in a child with a 20-second
limit, and must give a `Document` or a named input error. A child that crashes
or gives an invalid reply fails the test. The test runs at the profile's example
count on every change and at 2,000 examples in the nightly job.

Atheris is not added. It installs on Linux x86_64 only and does not guide native
code (PDFium, qpdf, libxml2). On Windows the file mutation test runs at the
normal example count only: the nightly job runs on Linux.

## Run alone
`.venv/bin/uv run python -m clause_tracer.ingest` reads
`samples/developer-agreement.txt`.

`.venv/bin/uv run python -m clause_tracer.ingest --input <file>`
reads another file. The kind comes from the first bytes, then from the name, so
a PDF, a Word file, a text file and a Markdown file are all read. A `.md` or
`.markdown` suffix, in any case, is read as Markdown; every other name without
a known signature is read as text.

`.venv/bin/uv run python -m clause_tracer.ingest --full` prints each sentence in
full instead of its first 60 characters. The flag writes to standard output only.
The golden files always use the cut preview.

Exit 0 prints the outline and ends. Exit 3 means the file could not be read, or
it failed an input check; the message names the error code (`not_utf8`, for
example). The outline has one line for the source, the numbering and the
warnings, then one line for each clause and one for each of its sentences. Then
come these sections, each only when it is not empty and in this order: `page`
(number, width, height), `hidden` (reason, start, end, preview), `furniture`
(start, end, preview), `undecodable` (start, end), `tracked_change` (author,
start, end, earlier, then the new words) and `side_text` (kind, ref, author,
start, end, preview). A missing span prints `-` for both offsets and for the
preview. Cells are joined with one tab.

## Depends on
`core`, NUPunkt (sentence starts), Lingua (the not-English warning) and the
PDF libraries. Each library is imported in one file only.

Runtime libraries (stage 5), each imported in one file of `ingest` only (B4):

- `pypdfium2` 5.15.2 (PDFium 159.0.8149): `_pdfium.py`.
- `pikepdf` 10.18.3: `_layers.py`.
- `lxml` 6.2.1: `_xml.py`.

Test-only tools (stage 5), imported only in a `tests/` folder or in `scripts/`:

- `reportlab` 5.1.2: builds the PDF fixtures.
- `pillow` 13.0.0: writes the images inside those fixtures. It also ships with the app, because `pikepdf` requires it.
- `pdfplumber` 0.11.11: the cross-check of the PDF reader (ADR 0007 action item 4).

"""Helpers shared by the tests of the quote check (S8-M1-T6)."""

from clause_tracer.core import (
    Clause,
    ClauseId,
    Document,
    Evidence,
    FileKind,
    Sentence,
    SentenceId,
    SourceFile,
    Span,
)


def one_clause_document(text: str) -> tuple[Document, Clause]:
    """A document and one clause that both cover the whole text, in one sentence."""

    source = SourceFile(name="case.txt", kind=FileKind.TEXT, sha256="0" * 64, size=len(text))
    document = Document(
        schema_version=1,
        source=source,
        text=text,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )
    whole = Span(start=0, end=len(text))
    clause = Clause(
        id=ClauseId("c1"),
        number="1",
        heading=None,
        level=1,
        parent_id=None,
        span=whole,
        numbering_source="test",
        sentences=(Sentence(id=SentenceId("c1.s1"), span=whole),),
    )
    return document, clause


def evidence_for(quote: Span) -> Evidence:
    """Evidence that cites the one sentence of the clause and places the quote."""

    return Evidence(
        clause_id=ClauseId("c1"),
        sentence_ids=(SentenceId("c1.s1"),),
        quote=quote,
        placed=True,
    )

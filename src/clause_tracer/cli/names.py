"""The known-name callable that the steps pass to checking (S8-M3-T3).

`checking` cannot import `privacy`, so `cli` builds the callable from the
review's own outputs and passes it in as a plain function.
"""

from collections.abc import Callable, Mapping

from clause_tracer.core import Document, PlaceholderText, SentTextRecord
from clause_tracer.privacy import replace_known_names, without_words_the_contract_sends


def sent_words(call_outputs: Mapping[str, object]) -> str:
    """The contract text that the AI gets, or an empty text when the step has not run.

    Input:   the outputs of one review's steps.
    Output:  the text of `sent_text`. It leaves out the parts that are never sent, such as
             hidden text, so a name that stands only there stays hidden (S12D-M4-T5).
    Raises:  TypeError when the output has the wrong shape.
    Effects: none (T1).
    """

    sent = call_outputs.get("sent_text")
    if sent is None:
        return ""
    if not isinstance(sent, SentTextRecord):
        raise TypeError("the sent_text step did not return its record")
    return sent.text


def hide_names(call_outputs: Mapping[str, object]) -> Callable[[str], str]:
    """Return a function that replaces the review's known names in typed text.

    Input:   the outputs of one review's steps, holding `read` and `anonymise`.
    Output:  a function that takes typed text and returns it with every known
             name replaced by its placeholder.
    Raises:  TypeError when the read or anonymise output has the wrong shape,
             KeyError when either key is missing.
    Effects: none (T1).

    A company name that the sent text still holds as a whole word is not hidden:
    the AI has it already (S12D-M4-T5).
    """

    document = call_outputs["read"]
    if not isinstance(document, Document):
        raise TypeError("the read step did not return a document")
    placeholder = call_outputs["anonymise"]
    if not isinstance(placeholder, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    entities = without_words_the_contract_sends(
        placeholder.entities, document.text, sent_words(call_outputs)
    )

    def hide(text: str) -> str:
        return replace_known_names(text, entities, document.text).text

    return hide

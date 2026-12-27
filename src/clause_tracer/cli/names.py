"""The known-name callable that the steps pass to checking (S8-M3-T3).

`checking` cannot import `privacy`, so `cli` builds the callable from the
review's own outputs and passes it in as a plain function.
"""

from collections.abc import Callable, Mapping

from clause_tracer.core import Document, PlaceholderText
from clause_tracer.privacy import replace_known_names, without_words_the_contract_sends


def hide_names(call_outputs: Mapping[str, object]) -> Callable[[str], str]:
    """Return a function that replaces the review's known names in typed text.

    Input:   the outputs of one review's steps, holding `read` and `anonymise`.
    Output:  a function that takes typed text and returns it with every known
             name replaced by its placeholder.
    Raises:  TypeError when the read or anonymise output has the wrong shape,
             KeyError when either key is missing.
    Effects: none (T1).

    A company name that the placeholder text still holds as a whole word is not
    hidden: the AI has it already (S12D-M4-T5).
    """

    document = call_outputs["read"]
    if not isinstance(document, Document):
        raise TypeError("the read step did not return a document")
    placeholder = call_outputs["anonymise"]
    if not isinstance(placeholder, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    entities = without_words_the_contract_sends(
        placeholder.entities, document.text, placeholder.text
    )

    def hide(text: str) -> str:
        return replace_known_names(text, entities, document.text).text

    return hide

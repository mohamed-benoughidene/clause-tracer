"""The customer shape (stage 12a, system design 3.4).

A customer holds a name. The count of its playbooks is computed, never stored.
"""

import unicodedata
from dataclasses import dataclass

from clause_tracer.core.ids import CustomerId

MAX_CUSTOMER_NAME = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class Customer:
    """One customer of the user, with the name the user typed."""

    id: CustomerId
    schema_version: int
    name: str

    def __post_init__(self) -> None:
        if self.name.strip() == "":
            raise ValueError("a customer needs a name")
        if len(self.name) > MAX_CUSTOMER_NAME:
            raise ValueError("a customer name is at most 100 characters")
        if any(unicodedata.category(character) == "Cc" for character in self.name):
            raise ValueError("a customer name has no control characters")

"""Map cross-references, defined terms and override clauses between clauses.

Implements Spec section 6.1 step 5.
"""

from clause_tracer.links.clause_of import clause_of_span
from clause_tracer.links.mapping import map_links
from clause_tracer.links.render import render_link_map
from clause_tracer.links.sample_clauses import (
    SampleInput,
    dump_clause_fixture,
    load_clause_fixture,
)

__all__: list[str] = [
    "SampleInput",
    "clause_of_span",
    "dump_clause_fixture",
    "load_clause_fixture",
    "map_links",
    "render_link_map",
]

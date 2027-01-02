"""The fixed prompt rules every AI step carries (S8-M2-T4).

The six signs are the "Text the AI writes" table of ux-copy 1.1, one
rule line each, in the order of that section. The placeholder rule is
the exact sentence of system design 15.8.
"""

PLACEHOLDER_RULE = (
    "Placeholders such as ⟦Person 1⟧ stand for hidden names. Write each placeholder "
    "exactly as it appears in the text, never change, translate or invent one."
)

SIX_SIGNS_RULES = "\n".join(
    (
        "Add no point, number or motive that is not in the input.",
        "Point to the fact; do not evaluate it.",
        "Write no opener and no closer.",
        "Use one hedge at most, and give its reason.",
        "Give the contract's words or a clause number for every reason.",
        "Write no “I”, “we” or “as an AI”.",
    )
)

# The role of the user, for the side "service provider" (S10B-M2-T2, sheet D).
# It reaches the AI only in the user part of the extract and judge prompts.
SERVICE_PROVIDER = "service provider"

# The side word of the judge sentence when the playbook's side is empty (S10B-M2-T2).
SIDE_WHEN_EMPTY = "party that checks this contract"

ROLE_TEXT = (
    "The user is the party that does the work and is paid for it. A contract can call "
    "this party provider, contractor, consultant, developer, designer or supplier, and "
    'the other side client, customer or company. In a position, "I" and "my" mean '
    "the user. Answer for the user: a right or a limit that a clause gives only to the "
    "other side is not one of the user."
)

PARTY_SENTENCE = (
    'In a position, "I" and "my" mean the user. Answer for the user: a right or a '
    "limit that a clause gives only to the other side is not one of the user."
)


def user_line(side: str) -> str:
    """The role line for a side: the role text for the starter's side, else a neutral line.

    The side must already be through the known-name callable. An empty side
    reads as one party of the contract, never as "the ." (S10B-M2-T2).
    """

    cleaned = side.strip()
    if cleaned.casefold() == SERVICE_PROVIDER:
        return ROLE_TEXT
    lead = f"The user is the {cleaned}." if cleaned else "The user is one party of this contract."
    return f"{lead} {PARTY_SENTENCE}"


def help_line(help_text: str | None) -> str:
    """The help line of one position, or an empty line when it has no help text."""

    if not help_text:
        return ""
    return f"About this position: {help_text}"

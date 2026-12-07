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

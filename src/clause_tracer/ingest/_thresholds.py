"""The tuned numbers of the Word reader (S5-M3-T2)."""

from typing import Final

WORD_TINY_HALF_POINTS: Final[int] = 4
# [Assumption] question 21: tuned in testing.

WORD_MAX_LIST_START: Final[int] = 32_767
# [Assumption] tuned in testing.

WORD_MAX_LETTER_REPEATS: Final[int] = 30
# [Assumption] tuned in testing.

LINE_BREAK_RATIO: Final[float] = 0.7
# [Assumption] question 15: tuned in testing.

DIRECTION_BREAK_DEGREES: Final[float] = 10.0
# [Assumption] tuned in testing.

UNDECODABLE_PAGE_RATIO: Final[float] = 0.05
# [Assumption] ADR 0012 action item 2: tuned in testing (stage 10).

SCANNED_MAX_READABLE: Final[int] = 50
# [Assumption] Spec 9: tuned in testing.

LINE_GAP_FACTOR: Final[float] = 3.0
# [Assumption] question 13: tuned in testing.

FURNITURE_BAND: Final[float] = 0.08
# [Assumption] question 13: tuned in testing.

FURNITURE_PAGE_SHARE: Final[float] = 0.5
# [Assumption] question 13: tuned in testing.

FURNITURE_MIN_PAGES: Final[int] = 3
# [Assumption] question 13: tuned in testing.

TINY_FONT_PT: Final[float] = 2.0
# [Assumption] question 10: tuned in testing.

OPACITY_LIMIT: Final[int] = 26
# [Assumption] question 10: tuned in testing.

CONTRAST_SPREAD_LIMIT: Final[int] = 24
# [Assumption] question 2 and 10: tuned in testing.

CONTRAST_BOX_PAD_PX: Final[int] = 1
# [Assumption] question 2 and 10: tuned in testing.

RENDER_SCALE: Final[float] = 2.0
# [Assumption] question 2 and 10: tuned in testing.

MAX_RENDER_PIXELS: Final[int] = 25_000_000
# [Assumption] question 2 and 10: tuned in testing.

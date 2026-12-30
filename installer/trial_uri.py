"""Trial: how .NET writes the address of a page with a query, and what the guard says of it."""

import sys
import tempfile
from pathlib import Path

import clr

clr.AddReference("System")
from System import Uri  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shell"))
from clause_tracer_shell import guard  # noqa: E402

root = Path(tempfile.mkdtemp()) / "Clause Tracer" / "pages"
root.mkdir(parents=True)
for page, more in (("home.html", ""), ("review.html", "?review=ab&after=3"), ("review.html", "#x")):
    (root / page).write_text("x")
    url = (root / page).as_uri() + more
    seen = Uri(url)
    print("URI", repr(more), "| ToString", str(seen), "| Absolute", seen.AbsoluteUri)
    print("URI own page:", guard.is_own_page(str(seen), root), "| plain:", guard.is_own_page(url, root))

"""The product makes only the claims its evidence supports (owner's wording, 2026-12-24).

The tournament's final read found exactly one thing that beat holding the
S&P 500: the pullback rules that run the short-term stock section. The app as
a whole did not. So the pitch surfaces must not claim an edge, must not call
the picks "AI-curated" (short-term stocks have been rule-based since
2026-11-13), and the one result they do quote must keep the details that make
it honest: its dates, that it was paper money, and that it is not a promise.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SURFACES = [ROOT / "docs" / "index.html", ROOT / "cmd_settings.py", ROOT / "miniapp" / "index.html"]

BANNED = [
    r"AI-curated",
    r"Powered by AI",
    r"Your edge before",
    r"Claude picks from the subset with positive historical expectancy",
    r"automatically closed when target is hit",
]


def _text(p):
    return p.read_text(encoding="utf-8")


def test_no_surface_repeats_an_unsupported_claim():
    hits = []
    for p in SURFACES:
        src = _text(p)
        for pat in BANNED:
            for m in re.finditer(pat, src, flags=re.IGNORECASE):
                line = src.count("\n", 0, m.start()) + 1
                hits.append(f"{p.relative_to(ROOT)}:{line}: {pat}")
    assert not hits, "unsupported claim back on a pitch surface:\n" + "\n".join(hits)


def _result_card():
    src = _text(ROOT / "docs" / "index.html")
    i = src.index('<div class="tr-stat-label">Tested before we trusted it</div>')
    return src[i: src.index("</div>\n    </div>", i)]


def test_the_quoted_result_keeps_what_makes_it_honest():
    card = _result_card()
    for needed in ("Sep 21", "Dec 24, 2026", "paper money", "not a promise",
                   "short-term stock picks", "−3.5%", "+2.4%"):
        assert needed in card, f"result card lost {needed!r}"


def test_the_result_is_scoped_to_short_term_stocks_not_the_whole_app():
    card = _result_card().lower()
    assert "short-term stock picks now use that strategy" in card
    assert "all our picks" not in card and "every pick" not in card


def test_the_hero_makes_no_edge_claim():
    src = _text(ROOT / "docs" / "index.html")
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", src, flags=re.S).group(1)
    assert "edge" not in h1.lower()
    assert "plan" in h1.lower()

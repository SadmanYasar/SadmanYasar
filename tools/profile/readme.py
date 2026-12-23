"""Rewrite only the content between <!-- brief:start --> / <!-- brief:end --> markers in README.md."""

import json
import sys
from html import escape

from render import LINKS, ROOT, STACK, STATS, ops

README = ROOT / "README.md"


def img(name, alt, width="100%", ext="gif"):
    return f'<img src="./assets/{name}.{ext}" alt="{escape(alt)}" width="{width}" align="top">'


def pairs(items):
    """Half-width pieces two per row. Must touch with zero whitespace between them."""
    return ["".join(items[i:i + 2]) for i in range(0, len(items), 2)]


def linked(url, image):
    return f'<a href="{url}">{image}</a>' if url else image


def brief(stats):
    links = "".join(linked(url, img(name, label, "20%")) for name, _, label, url in LINKS)
    cards = [
        linked(url, img(f"op-{i + 1}", f"{title}: {desc}", "50%"))
        for i, (title, desc, _, url) in enumerate(ops(stats))
    ]
    return "\n".join([
        '<div align="center">',
        img(
            "hero_top",
            f"SADMAN YASAR SAYEM — 2000s PS2 Frutiger Aero Aquatic Atrium | "
            f"{stats.get('followers', 0):,} followers, {stats.get('stars', 0):,} stars, "
            f"{stats.get('prs_merged', 0):,} PRs merged, {stats.get('contributions_all_time', 0):,} commits",
        ),
        img("hero_bot", "Animated PS2 Low-Poly Cats by the Turquoise Canal"),
        links,
        img("city", "Aqua Tile Matrix: 52-Week Activity"),
        *pairs(cards),
        img("stack_footer", "2027 Toolkit: " + "; ".join(f"{k}: {v}" for k, v in STACK)),
        "</div>",
    ])


def replace_zone(text, name, content):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if text.count(start) != 1 or text.count(end) != 1:
        sys.exit(f"README.md must contain exactly one {start} and one {end}")
    head, rest = text.split(start)
    _, tail = rest.split(end)
    return f"{head}{start}\n{content}\n{end}{tail}"


def main():
    stats = json.loads(STATS.read_text())
    README.write_text(replace_zone(README.read_text(), "brief", brief(stats)))


if __name__ == "__main__":
    main()

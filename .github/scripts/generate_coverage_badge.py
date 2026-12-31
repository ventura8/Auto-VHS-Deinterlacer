"""Draw the README's coverage badge (``assets/coverage.svg``) from the Cobertura report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from string import Template

from defusedxml import ElementTree as et
from working_tree import confine_to_working_tree

LABEL_WIDTH = 61
# Verdana at 11 px; any other character is as wide as a digit.
DIGIT_WIDTH, WIDTHS, PADDING = 7.0, {".": 4.0, "%": 11.8}, 10
COLORS = ((90.0, "#4b0"), (75.0, "#97ca00"), (50.0, "#fe7d37"), (0.0, "#e05d44"))
BADGE = Template(
    '<svg xmlns="http://www.w3.org/2000/svg" width="$width" height="20" role="img" aria-label="coverage: $text">'
    "<title>coverage: $text</title>"
    '<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
    '<stop offset="1" stop-opacity=".1"/></linearGradient>'
    '<clipPath id="r"><rect width="$width" height="20" rx="3"/></clipPath>'
    '<g clip-path="url(#r)"><rect width="61" height="20" fill="#555"/>'
    '<rect x="61" width="$value_width" height="20" fill="$color"/><rect width="$width" height="20" fill="url(#s)"/></g>'
    '<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
    'text-rendering="geometricPrecision" font-size="11">'
    '<text x="31.5" y="15" fill="#010101" fill-opacity=".3" textLength="51">coverage</text>'
    '<text x="31.5" y="14" textLength="51">coverage</text>'
    '<text x="$middle" y="15" fill="#010101" fill-opacity=".3" textLength="$text_width">$text</text>'
    '<text x="$middle" y="14" textLength="$text_width">$text</text></g></svg>\n'
)


def total_coverage(xml_path: Path) -> float:
    """Return the covered share of lines and branches together, in percent."""
    root = et.parse(xml_path).getroot()
    covered = sum(int(root.get(name, "0")) for name in ("lines-covered", "branches-covered"))
    valid = sum(int(root.get(name, "0")) for name in ("lines-valid", "branches-valid"))
    return 100.0 * covered / valid if valid else 0.0


def badge(percent: float) -> str:
    """Return the badge as SVG."""
    text = f"{percent:.2f}%"
    text_width = round(sum(WIDTHS.get(character, DIGIT_WIDTH) for character in text))
    value_width = text_width + PADDING
    return BADGE.substitute(
        width=LABEL_WIDTH + value_width,
        value_width=value_width,
        text=text,
        text_width=text_width,
        middle=LABEL_WIDTH + value_width / 2,
        color=next(color for least, color in COLORS if percent >= least),
    )


def main() -> int:
    """Write the badge for a coverage report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coverage_xml")
    parser.add_argument("badge_svg")
    args = parser.parse_args()
    try:
        report = confine_to_working_tree(args.coverage_xml, "coverage_xml")
        target = confine_to_working_tree(args.badge_svg, "badge_svg")
    except ValueError as error:
        parser.error(str(error))
    target.write_text(badge(total_coverage(report)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

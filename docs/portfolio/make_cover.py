"""Plot the committed fictional US gap report for the portfolio cover."""

from io import BytesIO
from pathlib import Path
import re

import figure_style
from figure_style import COLORS, finish, label_bars, new_figure, style_axes
from PIL import Image


PORTFOLIO = Path(__file__).resolve().parent
ROOT = PORTFOLIO.parent.parent
REPORT = Path("examples/reports/us-gaps.md")
COUNTS = re.compile(r"^Cue found: (\d+) \| Cue not found: (\d+) \| Manual review: (\d+)$", re.MULTILINE)


def main():
    counts = COUNTS.search((ROOT / REPORT).read_text(encoding="utf-8"))
    if counts is None:
        raise ValueError(f"Report counts missing in {REPORT}")
    found, missing, manual = map(int, counts.groups())

    # Use Matplotlib’s bundled fonts for consistent weights across platforms.
    figure_style.SANS = "DejaVu Sans"
    figure_style.SERIF = "DejaVu Serif"
    fig, ax = new_figure(
        title=f"The US label demo flagged {missing} of {found + missing} text cues as missing.",
        subtitle="Checklist entries for one fictional US dietary supplement label transcript",
        title_chars=64,
    )
    bars = ax.barh(
        ["Cue found", "Cue not found", "Manual review"],
        [found, missing, manual],
        color=[COLORS["neutral"], COLORS["main"], COLORS["neutral"]],
        height=0.48,
    )
    ax.set_xlim(0, max(found, missing, manual) + 2)
    ax.set_ylim(-0.6, 2.6)
    ax.set_xticks([])
    ax.invert_yaxis()
    style_axes(ax, grid_axis=None)
    ax.tick_params(axis="y", labelsize=11, colors=COLORS["ink"], pad=9)
    label_bars(ax, bars, fmt="{:.0f}", pad=0.2)

    rendered = BytesIO()
    finish(
        fig,
        note="Manual-review items call for checks of artwork, records or applicability.",
        source=REPORT.as_posix(),
        credit="ByronLi0207/supplement-label-check",
        path=rendered,
    )
    rendered.seek(0)
    with Image.open(rendered) as image:
        # Publish only the rendered pixels to meet the repository's PNG check.
        cover = image.convert("RGB")
        cover.info.clear()
        cover.save(PORTFOLIO / "cover.png")


if __name__ == "__main__":
    main()

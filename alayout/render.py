"""Render a GDS cell to PNG with matplotlib (for the video screens).

    python -m alayout.render file.gds out.png [--cell NAME] [--layers]

--layers also writes one picture per step (out_01_nwell.png, ...), adding
one layer at a time, which is handy to explain how a layout is built.
"""
import argparse
import os

import gdstk
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

from . import layers as L

# drawing order (bottom to top), colour, alpha, hatch
STYLE = [
    ("nwell", "#9fd3a0", 0.35, None),
    ("diff", "#3cb44b", 0.65, None),
    ("tap", "#7a5d2d", 0.65, None),
    ("nsdm", "#ffffff", 0.0, None),   # implants: outline only
    ("psdm", "#ffffff", 0.0, None),
    ("poly", "#e6194b", 0.70, None),
    ("npc", "#ffffff", 0.0, None),
    ("licon1", "#111111", 0.9, None),
    ("li1", "#4363d8", 0.45, None),
    ("mcon", "#000080", 0.9, None),
    ("met1", "#911eb4", 0.40, None),
    ("via", "#222222", 0.9, None),
    ("met2", "#f58231", 0.40, None),
    ("via2", "#444444", 0.9, None),
    ("met3", "#46f0f0", 0.35, None),
]
OUTLINE = {"nsdm": "#2e7d32", "psdm": "#c62828", "npc": "#888888"}


def _polys_by_layer(cell):
    by = {}
    key = {v: k for k, v in L.DRAWING.items()}
    for p in cell.get_polygons():
        name = key.get((p.layer, p.datatype))
        if name:
            by.setdefault(name, []).append(p.points)
    return by


def render(gds, png, cell=None, upto=None, title=None, labels=True, dpi=160):
    """Draw all layers (or the first `upto` layers of STYLE) to a PNG."""
    lib = gdstk.read_gds(gds)
    c = next((x for x in lib.cells if x.name == cell), None) if cell else lib.top_level()[0]
    by = _polys_by_layer(c)
    (x0, y0), (x1, y1) = c.bounding_box()
    w, h = x1 - x0, y1 - y0
    fig, ax = plt.subplots(figsize=(min(16, 2 + w * 0.9), min(12, 1.5 + h * 0.9)))
    shown = STYLE if upto is None else STYLE[:upto]
    for name, color, alpha, hatch in shown:
        for pts in by.get(name, []):
            if name in OUTLINE:
                ax.add_patch(Polygon(pts, closed=True, fill=False, lw=0.8,
                                     ls="--", ec=OUTLINE[name]))
            else:
                ax.add_patch(Polygon(pts, closed=True, fc=color, ec=color,
                                     lw=0.3, alpha=alpha))
    if labels and upto is None:
        for lab in c.labels:
            if lab.texttype == 16:
                ax.text(lab.origin[0], lab.origin[1], lab.text, fontsize=8,
                        ha="center", va="center", weight="bold", color="black",
                        bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.5))
    ax.set_xlim(x0 - 0.2, x1 + 0.2)
    ax.set_ylim(y0 - 0.2, y1 + 0.2)
    ax.set_aspect("equal")
    ax.set_xlabel("x (um)")
    ax.set_ylabel("y (um)")
    handles = [plt.Rectangle((0, 0), 1, 1, fc=c_, alpha=max(a, 0.3) if a else 0.0,
                             ec=OUTLINE.get(n, c_), ls="--" if n in OUTLINE else "-")
               for n, c_, a, _ in shown]
    ax.legend(handles, [s[0] for s in shown], loc="upper left",
              bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)
    ax.set_title(title or c.name)
    fig.tight_layout()
    fig.savefig(png, dpi=dpi)
    plt.close(fig)
    return png


def render_layers(gds, png, cell=None):
    """One picture per build step: layer 1, layers 1-2, layers 1-3 ..."""
    base, ext = os.path.splitext(png)
    out = []
    for k in range(1, len(STYLE) + 1):
        name = STYLE[k - 1][0]
        path = f"{base}_{k:02d}_{name}{ext}"
        render(gds, path, cell, upto=k, title=f"step {k}: + {name}")
        out.append(path)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gds")
    ap.add_argument("png")
    ap.add_argument("--cell")
    ap.add_argument("--layers", action="store_true")
    a = ap.parse_args()
    render(a.gds, a.png, a.cell)
    if a.layers:
        render_layers(a.gds, a.png, a.cell)


if __name__ == "__main__":
    main()

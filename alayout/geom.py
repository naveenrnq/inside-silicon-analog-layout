"""Geometry helpers on top of gdstk.

A `Drawing` wraps one gdstk.Cell and also remembers every metal shape
together with the net it belongs to. The router uses that list to know
which areas are blocked for which net.

All coordinates are in um and are snapped to the 5 nm grid.
"""
import math
import gdstk

from . import layers as L
from . import rules as R
from .rules import snap


class Drawing:
    """A cell plus a record of (layer name, box, net) for every shape."""

    def __init__(self, name):
        self.cell = gdstk.Cell(name)
        self.shapes = []   # list of (layer_name, (x0, y0, x1, y1), net)
        self.pins = {}     # net -> list of (layer_name, box)

    # ---- basic drawing --------------------------------------------
    def rect(self, layer, x0, y0, x1, y1, net=None):
        """Draw a rectangle on a named layer ("met1", "poly", ...)."""
        x0, x1 = sorted((snap(x0), snap(x1)))
        y0, y1 = sorted((snap(y0), snap(y1)))
        lay, dt = L.DRAWING[layer]
        self.cell.add(gdstk.rectangle((x0, y0), (x1, y1), layer=lay, datatype=dt))
        self.shapes.append((layer, (x0, y0, x1, y1), net))
        return (x0, y0, x1, y1)

    def label(self, layer, x, y, text, pin=True):
        """Put a text label (and a small pin shape) on a metal layer.

        Magic reads datatype 16 as a port and datatype 5 as plain text.
        """
        lay, dt = L.LABEL[layer]
        self.cell.add(gdstk.Label(text, (snap(x), snap(y)), layer=lay, texttype=dt))
        if pin:
            lay, dt = L.PIN[layer]
            self.cell.add(gdstk.Label(text, (snap(x), snap(y)), layer=lay, texttype=dt))

    def pin(self, net, layer, box):
        """Mark a metal box as a pin of `net` (pin shape + text label)."""
        x0, y0, x1, y1 = box
        lay, dt = L.PIN[layer]
        self.cell.add(gdstk.rectangle((x0, y0), (x1, y1), layer=lay, datatype=dt))
        self.label(layer, (x0 + x1) / 2, (y0 + y1) / 2, net, pin=True)
        self.pins.setdefault(net, []).append((layer, box))

    def boundary(self):
        """Draw the prBoundary outline around everything."""
        (x0, y0), (x1, y1) = self.cell.bounding_box()
        lay, dt = L.BOUNDARY
        self.cell.add(gdstk.rectangle((x0, y0), (x1, y1), layer=lay, datatype=dt))

    # ---- placing a finished sub-drawing ---------------------------
    def merge(self, other, dx=0.0, dy=0.0, rename=None):
        """Copy all shapes of another Drawing, shifted by (dx, dy).

        `rename` maps local net names of `other` to nets of this drawing.
        We flatten (copy polygons) so Magic sees one simple cell.
        """
        rename = rename or {}
        for poly in other.cell.polygons:
            p = poly.copy()
            p.translate(snap(dx), snap(dy))
            self.cell.add(p)
        for lab in other.cell.labels:
            new = rename.get(lab.text, lab.text)
            x, y = lab.origin
            self.cell.add(gdstk.Label(new, (snap(x + dx), snap(y + dy)),
                                      layer=lab.layer, texttype=lab.texttype))
        for layer, (x0, y0, x1, y1), net in other.shapes:
            box = (snap(x0 + dx), snap(y0 + dy), snap(x1 + dx), snap(y1 + dy))
            self.shapes.append((layer, box, rename.get(net, net)))

    def bbox(self):
        (x0, y0), (x1, y1) = self.cell.bounding_box()
        return (x0, y0, x1, y1)

    def write_gds(self, path):
        lib = gdstk.Library(unit=1e-6, precision=1e-9)
        lib.add(self.cell)
        lib.write_gds(path)
        return path


# ---- contacts and vias ---------------------------------------------
def cut_positions(lo, hi, size, space):
    """Centres of as many cuts (size, space) as fit inside [lo, hi].

    The array is centred in the interval. Returns [] if none fits.
    """
    length = hi - lo
    n = int(math.floor((length + space) / (size + space) + 1e-9))
    if n < 1:
        return []
    used = n * size + (n - 1) * space
    start = lo + (length - used) / 2 + size / 2
    # keep the centre on the grid so the cut edges are on the grid too
    return [snap(start + i * (size + space) - size / 2) + size / 2 for i in range(n)]


def cut_array(dw, cut, x0, y0, x1, y1, size, space, net=None):
    """Fill the box (x0..x1, y0..y1) with square cuts. Returns count."""
    n = 0
    for cx in cut_positions(x0, x1, size, space):
        for cy in cut_positions(y0, y1, size, space):
            h = size / 2
            dw.rect(cut, cx - h, cy - h, cx + h, cy + h, net)
            n += 1
    return n


# Size of each cut and the metal pads needed around it, per cut layer.
# (cut size, lower metal enclosure, upper metal enclosure) as x/y pairs.
# The "1D" larger enclosure is applied in x for the lower and upper pad,
# which satisfies the "one of two adjacent sides" rules.
CUTS = {
    # mcon: li1 enclosure 0 (ct.4); met1 0.03 / 0.06 (m1.4, m1.5)
    "mcon": dict(size=R.MCON, lower=(0.0, R.LI_ENC_LICON_1D),  # li.5 / li.6 area
                 upper=(R.M1_ENC_MCON_1D, R.M1_ENC_MCON)),
    # via: met1 0.055/0.085 (via.4a, via.5a); met2 0.055/0.085 (m2.4, m2.5)
    "via": dict(size=R.VIA, lower=(R.M1_ENC_VIA_1D, R.M1_ENC_VIA),
                upper=(R.M2_ENC_VIA_1D, R.M2_ENC_VIA)),
    # via2: met2 0.04/0.085 (via2.4, via2.4a); met3 0.065 (m3.4)
    "via2": dict(size=R.VIA2, lower=(R.M2_ENC_VIA2_1D, R.M2_ENC_VIA2),
                 upper=(R.M3_ENC_VIA2, R.M3_ENC_VIA2)),
}


def via(dw, cut, x, y, net=None, lower=True, upper=True):
    """One cut centred at (x, y) plus the metal pads below and above it.

    Pads are widened in x when needed to meet the minimum area rules
    (li.6, m1.6, m2.6, m3.6), so a single stack is DRC clean on its own.
    """
    below = {"mcon": "li1", "via": "met1", "via2": "met2"}[cut]
    above = {"mcon": "met1", "via": "met2", "via2": "met3"}[cut]
    c = CUTS[cut]
    h = c["size"] / 2
    dw.rect(cut, x - h, y - h, x + h, y + h, net)
    if lower:
        _pad(dw, below, x, y, h + c["lower"][0], h + c["lower"][1], net)
    if upper:
        _pad(dw, above, x, y, h + c["upper"][0], h + c["upper"][1], net)


MIN_AREA = {"li1": R.LI_AREA, "met1": R.M1_AREA, "met2": R.M2_AREA, "met3": R.M3_AREA}


def _pad(dw, layer, x, y, hx, hy, net):
    """Pad of half size (hx, hy), widened in x to the min-area rule."""
    if 4 * hx * hy < MIN_AREA[layer]:
        hx = R.snap_up(MIN_AREA[layer] / (4 * hy))
    dw.rect(layer, x - hx, y - hy, x + hx, y + hy, net)


def via_stack(dw, x, y, bottom, top, net=None):
    """Stack cuts from layer `bottom` up to layer `top` at one point.

    Example: via_stack(dw, 1.0, 2.0, "li1", "met3") draws mcon, via, via2
    with all pads. Pads are square-ish so any later wire direction works.
    """
    order = L.METALS
    i0, i1 = order.index(bottom), order.index(top)
    for i in range(i0, i1):
        via(dw, L.CUT_ABOVE[order[i]], x, y, net)

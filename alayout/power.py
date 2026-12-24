"""Quick IR-drop and electromigration (EM) estimates for supply rails.

Sheet resistances and contact resistances are read from the PDK itself:
the "extract" section of libs.tech/magic/sky130A.tech (style ngspice,
typical values). There they are given in milliohm per square and
milliohm per contact; they match the SKY130 documentation
(li1 12.8, met1 0.125, met2 0.125, met3 0.047 ohm/sq).

EM: the maximum DC current density J_MAX below is an ASSUMPTION for
teaching (default 1 mA per um of width for met1..met3). It is NOT a
SKY130 sign-off number. Replace it with the foundry EM rules, which
depend on temperature, layer thickness, wire width and lifetime.
"""
import re

from . import verify

LAYER_KEYS = {"li1": "allli", "met1": "allm1", "met2": "allm2", "met3": "allm3"}
CUT_KEYS = {"mcon": "mcon", "via": "m2c", "via2": "m3c"}

# ASSUMPTION (see module docstring): mA per um of wire width
J_MAX = {"li1": 0.2, "met1": 1.0, "met2": 1.0, "met3": 2.0}
# ASSUMPTION: mA per single via cut
I_VIA_MAX = {"mcon": 0.2, "via": 0.2, "via2": 0.3}


def read_sheet_resistance(tech=None):
    """Return ({layer: ohm/sq}, {cut: ohm per cut}) from sky130A.tech."""
    tech = tech or verify.MAGICRC.replace("sky130A.magicrc", "sky130A.tech")
    text = open(tech).read()
    ext = text[text.index("\nextract"):]
    ext = ext[:ext.index("\n style", 10)] if "\n style" in ext[10:] else ext
    sheet, cut = {}, {}
    for layer, key in LAYER_KEYS.items():
        m = re.search(r"resist\s+\(" + key + r"\)/\w+\s+(\d+)", ext)
        sheet[layer] = int(m.group(1)) / 1000.0
    for c, key in CUT_KEYS.items():
        m = re.search(r"contact\s+" + key + r"\s+(\d+)", ext)
        cut[c] = int(m.group(1)) / 1000.0
    return sheet, cut


def rail_resistance(rs, length, width):
    """R = Rs * L / W (ohm). Length and width in um."""
    return rs * length / width


def ir_drop(i_ma, rs, length, width, distributed=False):
    """Voltage drop in mV for current i_ma through a rail.

    distributed=True: the current is drawn evenly along the rail (like
    many cells on a power strap), which halves the worst-case drop.
    """
    r = rail_resistance(rs, length, width)
    v = i_ma * r              # mA * ohm = mV
    return v / 2 if distributed else v


def width_for_drop(i_ma, rs, length, max_mv, distributed=False):
    """Minimum width (um) so the drop stays below max_mv."""
    k = 0.5 if distributed else 1.0
    return k * i_ma * rs * length / max_mv


def width_for_em(i_ma, layer, j_max=None):
    """Minimum width (um) from the assumed EM current density."""
    return i_ma / (j_max or J_MAX[layer])


def vias_for_current(i_ma, cut, i_via=None):
    """Number of via cuts so each carries at most the assumed limit."""
    import math
    return max(2, math.ceil(i_ma / (i_via or I_VIA_MAX[cut])))

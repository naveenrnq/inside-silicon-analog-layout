"""SKY130 GDS layer map (layer number, datatype).

Source: SkyWater SKY130 open PDK GDS layer table
(the same numbers appear in libs.tech/magic/sky130A.tech, section cifinput).

Every drawing layer has a (layer, datatype) pair. Text labels use
datatype 5 and pins use datatype 16 on the same layer number.
"""

# ---- drawing layers -------------------------------------------------
NWELL = (64, 20)   # N-well (for PMOS and N-taps)
DIFF = (65, 20)    # active area for transistors
TAP = (65, 44)     # active area for well / substrate taps
POLY = (66, 20)    # gate polysilicon
LICON1 = (66, 44)  # contact: diff/tap/poly  -> li1
NPC = (95, 20)     # nitride poly cut, required around poly contacts
NSDM = (93, 44)    # N+ source/drain implant
PSDM = (94, 20)    # P+ source/drain implant
LI1 = (67, 20)     # local interconnect
MCON = (67, 44)    # contact: li1 -> met1
MET1 = (68, 20)
VIA = (68, 44)     # via1: met1 -> met2
MET2 = (69, 20)
VIA2 = (69, 44)    # via2: met2 -> met3
MET3 = (70, 20)
BOUNDARY = (235, 4)  # prBoundary, cell outline (ignored by DRC)

# ---- labels (text) and pins ----------------------------------------
LABEL = {
    "nwell": (64, 5),
    "li1": (67, 5),
    "met1": (68, 5),
    "met2": (69, 5),
    "met3": (70, 5),
}
PIN = {
    "nwell": (64, 16),
    "li1": (67, 16),
    "met1": (68, 16),
    "met2": (69, 16),
    "met3": (70, 16),
}

# Name -> drawing layer, handy for loops and for the renderer
DRAWING = {
    "nwell": NWELL, "diff": DIFF, "tap": TAP, "poly": POLY,
    "licon1": LICON1, "npc": NPC, "nsdm": NSDM, "psdm": PSDM,
    "li1": LI1, "mcon": MCON, "met1": MET1, "via": VIA,
    "met2": MET2, "via2": VIA2, "met3": MET3,
}

# Routing layers in stacking order, and the cut between each pair
METALS = ["li1", "met1", "met2", "met3"]
CUT_ABOVE = {"li1": "mcon", "met1": "via", "met2": "via2"}

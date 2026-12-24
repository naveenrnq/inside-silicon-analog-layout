"""SKY130 periphery design rules used by this package (all values in um).

Each constant is named after the rule in the SkyWater SKY130 periphery
rule manual ("Periphery rules" in the skywater-pdk documentation).
Magic's sky130A.tech checks the same rules; every layout produced by
the flows is checked with Magic DRC, so these numbers are verified, not
assumed.

Naming: <LAYER>_<WHAT>, then the rule name in the comment.
"""

GRID = 0.005  # manufacturing grid (all coordinates snap to 5 nm)

# ---- diffusion / tap ------------------------------------------------
DIFF_W_MIN = 0.15        # difftap.1  min width of diff or tap
FET_W_MIN = 0.42         # difftap.2  min transistor width
DIFF_S = 0.27            # difftap.3  diff to diff / tap spacing
NWELL_ENC_PDIFF = 0.18   # difftap.8  nwell enclosure of P+ diff
NDIFF_NWELL_S = 0.34     # difftap.9  N+ diff to nwell spacing
NWELL_ENC_NTAP = 0.18    # difftap.10 nwell enclosure of N+ tap
PTAP_NWELL_S = 0.13      # difftap.11 P+ tap to nwell spacing

# ---- nwell ----------------------------------------------------------
NWELL_W = 0.84           # nwell.1   min width
NWELL_S = 1.27           # nwell.2a  min spacing

# ---- poly -----------------------------------------------------------
POLY_W = 0.15            # poly.1a   min width (= min L of nfet/pfet_01v8)
POLY_S = 0.21            # poly.2    poly to poly spacing
POLY_DIFF_S = 0.075      # poly.4    poly (field) to diff spacing
POLY_TAP_S = 0.055       # poly.5    poly to tap spacing
DIFF_EXT_GATE = 0.25     # poly.7    diff extension beyond gate
POLY_ENDCAP = 0.13       # poly.8    poly extension beyond diff (endcap)

# ---- licon1 (contact to diff / tap / poly) --------------------------
LICON = 0.17             # licon.1   exact size of a contact square
LICON_S = 0.17           # licon.2   contact spacing
DIFF_ENC_LICON = 0.04    # licon.5a  diff enclosure of contact
DIFF_ENC_LICON_1D = 0.06  # licon.5c diff enclosure, one direction
TAP_ENC_LICON_1D = 0.12  # licon.7   tap enclosure, one direction
POLY_ENC_LICON = 0.05    # licon.8   poly enclosure of contact
POLY_ENC_LICON_1D = 0.08  # licon.8a poly enclosure, one direction
LICON_GATE_S = 0.055     # licon.11  diff contact to gate spacing
PLICON_DIFF_S = 0.19     # licon.14  poly contact to diff spacing
PLICON_PSDM_S = 0.11     # licon.9   poly contact to psdm spacing
NPC_ENC_PLICON = 0.10    # licon.15  npc enclosure of poly contact

# ---- li1 (local interconnect) ---------------------------------------
LI_W = 0.17              # li.1      min width
LI_S = 0.17              # li.3      min spacing
LI_ENC_LICON_1D = 0.08   # li.5      li enclosure of licon, one direction
LI_AREA = 0.0561         # li.6      min area (um^2)

# ---- mcon (li1 -> met1) ---------------------------------------------
MCON = 0.17              # ct.1      exact size
MCON_S = 0.19            # ct.2      spacing
# ct.4: li1 enclosure of mcon = 0

# ---- met1 -----------------------------------------------------------
M1_W = 0.14              # m1.1      min width
M1_S = 0.14              # m1.2      min spacing
M1_ENC_MCON = 0.03       # m1.4      met1 enclosure of mcon
M1_ENC_MCON_1D = 0.06    # m1.5      met1 enclosure of mcon, one direction
M1_AREA = 0.083          # m1.6      min area (um^2)

# ---- via (met1 -> met2) ---------------------------------------------
VIA = 0.15               # via.1a    exact size
VIA_S = 0.17             # via.2     spacing
M1_ENC_VIA = 0.055       # via.4a    met1 enclosure of via
M1_ENC_VIA_1D = 0.085    # via.5a    met1 enclosure of via, one direction

# ---- met2 -----------------------------------------------------------
M2_W = 0.14              # m2.1      min width
M2_S = 0.14              # m2.2      min spacing
M2_ENC_VIA = 0.055       # m2.4      met2 enclosure of via
M2_ENC_VIA_1D = 0.085    # m2.5      met2 enclosure of via, one direction
M2_AREA = 0.0676         # m2.6      min area (um^2)

# ---- via2 (met2 -> met3) --------------------------------------------
VIA2 = 0.20              # via2.1a   exact size
VIA2_S = 0.20            # via2.2    spacing
M2_ENC_VIA2 = 0.04       # via2.4    met2 enclosure of via2
M2_ENC_VIA2_1D = 0.085   # via2.4a   met2 enclosure of via2, one direction
M3_ENC_VIA2 = 0.065      # m3.4      met3 enclosure of via2

# ---- met3 -----------------------------------------------------------
M3_W = 0.30              # m3.1      min width
M3_S = 0.30              # m3.2      min spacing
M3_AREA = 0.24           # m3.6      min area (um^2)

# ---- implants -------------------------------------------------------
SDM_W = 0.38             # nsd.1 / psd.1  min implant width
SDM_S = 0.38             # nsd.2 / psd.2  min implant spacing
SDM_ENC_DIFF = 0.125     # nsd.5a / psd.5a implant enclosure of diff/tap

# ---- derived values used by the generators --------------------------
# Source/drain column between two gates: contact plus licon.11 each side
SD_INNER = LICON + 2 * LICON_GATE_S            # 0.28
# Outer diffusion beyond the last gate: max(poly.7, licon.11+licon+licon.5a)
SD_OUTER = max(DIFF_EXT_GATE, LICON_GATE_S + LICON + DIFF_ENC_LICON)  # 0.265
# A met1 strap that can hold a via1 on top: via + 2 * via.4a
M1_VIA_W = VIA + 2 * M1_ENC_VIA                # 0.26
# Poly pad around a gate contact: licon.8 left/right, licon.8a up/down
POLY_PAD_W = LICON + 2 * POLY_ENC_LICON        # 0.27
POLY_PAD_H = LICON + 2 * POLY_ENC_LICON_1D     # 0.33


def snap(x, grid=GRID):
    """Round a coordinate to the 5 nm manufacturing grid."""
    return round(round(x / grid) * grid, 4)


def snap_up(x, grid=GRID):
    """Round up to the grid (used when a size must be at least x)."""
    import math
    return round(math.ceil(round(x / grid, 6)) * grid, 4)

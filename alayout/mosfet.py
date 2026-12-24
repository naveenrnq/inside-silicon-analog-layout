"""Parameterized multi-finger SKY130 MOSFET rows (nfet_01v8 / pfet_01v8).

The basic object is a *finger row*: one or more diffusion islands with
vertical poly gates. Every finger has a gate net and the two diffusion
columns next to it (left net, right net). A single multi-finger
transistor, an interdigitated current mirror and a common-centroid
differential pair are all just different finger lists.

Picture of one row (y grows upwards):

    gate tracks   ===== met1 bar + li1 bar + poly pads (one per gate net)
                  ||  ||  ||        poly gates going up to their track
    diffusion     |S|G|D|G|S|       li1 + met1 column on every S/D column
    S/D rails     ===== met2 rail (one per S/D net), via1 to its columns
    guard ring    tap + licon + li1 ring, met1 on the bottom side (body)

All gate tracks and S/D rails sit on a common routing grid with pitch
TRACK, so the router can pick them up at the row edges.
"""
import math
from dataclasses import dataclass

from . import rules as R
from .rules import snap
from .geom import Drawing, cut_positions, via

TRACK = 0.54   # routing pitch: poly pad 0.33 + poly.2 0.21 (see README)
WIRE = 0.26    # width of bars, rails and router wires (via + 2*via.4a)
PAD = 0.32     # square pad at every pin node (via + 2*via.5a)
RING_TAP = 0.29  # guard ring tap width: licon 0.17 + licon.7 0.12


@dataclass
class Finger:
    """One gate finger: device name, gate net, left and right S/D nets."""
    dev: str
    gate: str
    left: str
    right: str


def _grid_up(v, p=TRACK):
    """Smallest multiple of the routing pitch that is >= v."""
    return snap(math.ceil(round(v / p, 6)) * p)


def _grid_down(v, p=TRACK):
    return snap(math.floor(round(v / p, 6)) * p)


def split_islands(fingers):
    """Group fingers into diffusion islands.

    Two neighbours share one diffusion column only if the right net of
    the first equals the left net of the second; otherwise a diffusion
    break (difftap.3 spacing) is inserted.
    """
    islands = [[fingers[0]]]
    for f in fingers[1:]:
        if f.left == islands[-1][-1].right:
            islands[-1].append(f)
        else:
            islands.append([f])
    return islands


def finger_row(name, kind, w, l, fingers, body=None, ring=True,
               gate_order=None, rail_order=None):
    """Draw a row of fingers. Returns (Drawing, info).

    kind   "nfet" or "pfet" (sky130_fd_pr__nfet_01v8 / pfet_01v8)
    w, l   width per finger and gate length in um
    fingers list of Finger
    body   net name of the guard ring (default VSS for nfet, VDD for pfet)
    """
    assert kind in ("nfet", "pfet")
    assert w >= R.FET_W_MIN, "difftap.2: finger width must be >= 0.42 um"
    assert l >= R.POLY_W, "poly.1a: gate length must be >= 0.15 um"
    w, l = snap(w), snap(l)
    body = body or ("VSS" if kind == "nfet" else "VDD")
    dw = Drawing(name)

    # gate nets get tracks above the diffusion, S/D nets get rails below
    gate_nets = gate_order or list(dict.fromkeys(f.gate for f in fingers))
    sd_nets = rail_order or list(dict.fromkeys(
        n for f in fingers for n in (f.left, f.right)))

    # Gap from diffusion top to the first poly contact:
    # nfet licon.14 (0.19); pfet licon.9 + psd.5a (0.11 + 0.125 = 0.235),
    # because the poly contact must stay out of the psdm around the pdiff.
    gap = R.PLICON_DIFF_S if kind == "nfet" else R.PLICON_PSDM_S + R.SDM_ENC_DIFF
    # Vertical reference: put the first gate track exactly on the grid.
    off = w + gap + R.LICON / 2
    y_d0 = snap(_grid_up(off) - off)
    y_d1 = snap(y_d0 + w)
    gate_y = {n: snap(y_d1 + gap + R.LICON / 2 + k * TRACK)
              for k, n in enumerate(gate_nets)}
    rail_y = {n: snap(gate_y[gate_nets[0]] - (k + 1) * TRACK)
              for k, n in enumerate(sd_nets)}

    # ---- 1. diffusion islands, S/D columns and gates (x positions) --
    columns = []   # (x_center_of_contact, net)
    gates = []     # (x_left, finger)
    x = 0.0
    islands = split_islands(fingers)
    for isl in islands:
        x_start = x
        # first (outer) column: licon.5a to the edge, licon.11 to gate
        columns.append((snap(x + R.DIFF_ENC_LICON + R.LICON / 2), isl[0].left))
        x += R.SD_OUTER
        for i, f in enumerate(isl):
            gates.append((snap(x), f))
            x += l
            last = (i == len(isl) - 1)
            if last:
                columns.append((snap(x + R.LICON_GATE_S + R.LICON / 2), f.right))
                x += R.SD_OUTER
            else:
                columns.append((snap(x + R.SD_INNER / 2), f.right))
                x += R.SD_INNER
        dw.rect("diff", x_start, y_d0, x, y_d1)
        x += R.DIFF_S   # difftap.3 between islands
    x_diff_end = x - R.DIFF_S

    # ---- 2. S/D contacts, li1 and met1 columns ----------------------
    sd_m1_bottom = 0.0
    for cx, net in columns:
        h = R.LICON / 2
        # licon in diff: keep li.5 / licon.5c (0.08 >= 0.06) to diff ends
        for cy in cut_positions(y_d0 + R.LI_ENC_LICON_1D, y_d1 - R.LI_ENC_LICON_1D,
                                R.LICON, R.LICON_S):
            dw.rect("licon1", cx - h, cy - h, cx + h, cy + h, net)
        dw.rect("li1", cx - R.LI_W / 2, y_d0, cx + R.LI_W / 2, y_d1, net)
        # mcon on li1, keep m1.5 (0.06) inside the diffusion height
        mcons = cut_positions(y_d0 + R.M1_ENC_MCON_1D, y_d1 - R.M1_ENC_MCON_1D,
                              R.MCON, R.MCON_S)
        for cy in mcons:
            dw.rect("mcon", cx - h, cy - h, cx + h, cy + h, net)
        ry = rail_y[net]
        # top: cover the mcons (m1.5) and the via1 with via.5a (0.085) on
        # top and bottom, so every via corner is satisfied. Stays <= diff top.
        top = max(mcons[-1] + h + R.M1_ENC_MCON_1D, ry + R.VIA / 2 + R.M1_ENC_VIA_1D)
        bot = min(mcons[0] - h - R.M1_ENC_MCON_1D, ry - R.VIA / 2 - R.M1_ENC_VIA_1D)
        bot = min(bot, top - R.M1_AREA / WIRE - R.GRID)   # m1.6 min area
        dw.rect("met1", cx - WIRE / 2, bot, cx + WIRE / 2, top, net)
        # via1 down to this net's met2 rail
        via(dw, "via", cx, ry, net, lower=False, upper=False)
        sd_m1_bottom = min(sd_m1_bottom, bot)

    # ---- 3. gates, poly pads, poly contacts, gate li1 bars -----------
    pad_w = max(R.POLY_PAD_W, l)
    licon_x = {n: [] for n in gate_nets}
    for gx, f in gates:
        cxg = gx + l / 2
        yc = gate_y[f.gate]
        # poly.8: endcap below the diffusion; up to the pad on top
        dw.rect("poly", gx, y_d0 - R.POLY_ENDCAP, gx + l, yc, f.gate)
        dw.rect("poly", cxg - pad_w / 2, yc - R.POLY_PAD_H / 2,
                cxg + pad_w / 2, yc + R.POLY_PAD_H / 2, f.gate)
        licon_x[f.gate].append(cxg)
    # merge pads of neighbouring gates on the same net (poly.2 spacing)
    for (g1, f1), (g2, f2) in zip(gates, gates[1:]):
        if f1.gate == f2.gate:
            yc = gate_y[f1.gate]
            dw.rect("poly", g1 + l / 2, yc - R.POLY_PAD_H / 2,
                    g2 + l / 2, yc + R.POLY_PAD_H / 2, f1.gate)
    h = R.LICON / 2
    li_bars = []
    for n in gate_nets:
        yc = gate_y[n]
        for cxg in licon_x[n]:
            dw.rect("licon1", cxg - h, yc - h, cxg + h, yc + h, n)
            dw.rect("mcon", cxg - h, yc - h, cxg + h, yc + h, n)
        x0 = min(licon_x[n]) - h - R.LI_ENC_LICON_1D   # li.5
        x1 = max(licon_x[n]) + h + R.LI_ENC_LICON_1D
        li_bars.append(dw.rect("li1", x0, yc - h, x1, yc + h, n))
    # npc must enclose every poly contact by licon.15 (0.10)
    gy = [gate_y[n] for n in gate_nets]
    px0 = min(g for g, _ in gates) + l / 2 - pad_w / 2
    px1 = max(g for g, _ in gates) + l / 2 + pad_w / 2
    dw.rect("npc", px0 - 0.0, min(gy) - h - R.NPC_ENC_PLICON,
            px1 + 0.0, max(gy) + h + R.NPC_ENC_PLICON)

    # ---- 4. implants and well ---------------------------------------
    imp = "nsdm" if kind == "nfet" else "psdm"
    e = R.SDM_ENC_DIFF   # nsd.5a / psd.5a
    dw.rect(imp, -e, y_d0 - e, x_diff_end + e, y_d1 + e)

    # ---- 5. guard ring ----------------------------------------------
    cx0 = min(0.0, min(b[0] for b in li_bars), px0)
    cx1 = max(x_diff_end, max(b[2] for b in li_bars), px1)
    ctop = max(gy) + h + R.NPC_ENC_PLICON
    margin = 0.30  # >= difftap.3 (0.27) to diff and >= li.3 to li1 bars
    ring_info = None
    if ring:
        # bottom side met1 centre on a grid track, below every S/D rail
        lowest = min(rail_y.values()) - TRACK
        need = min(sd_m1_bottom - R.M1_S - PAD / 2, y_d0 - R.POLY_ENDCAP - margin - RING_TAP / 2)
        yb = min(lowest, _grid_down(need))
        ring_box = (snap(cx0 - margin - RING_TAP), snap(yb - RING_TAP / 2),
                    snap(cx1 + margin + RING_TAP), snap(ctop + margin + RING_TAP))
        ring_info = guard_ring(dw, ring_box, kind, body, yb)

    # ---- 6. pins at both row ends on the routing grid ---------------
    outer = ring_info["box"] if ring else (cx0, sd_m1_bottom, cx1, ctop)
    xl = _grid_down(outer[0] - 0.30)
    xr = _grid_up(outer[2] + 0.30)
    # pins[net] = list of groups; the points in one group are already
    # connected (the two ends of one bar, or all points of the ring)
    pins = {}
    for n in gate_nets:
        yc = gate_y[n]
        _bar(dw, "met1", xl, xr, yc, n)
        pins.setdefault(n, []).append([("met1", xl, yc), ("met1", xr, yc)])
    for n in sd_nets:
        yc = rail_y[n]
        _bar(dw, "met2", xl, xr, yc, n)
        pins.setdefault(n, []).append([("met2", xl, yc), ("met2", xr, yc)])
    if ring:
        pins.setdefault(body, []).append(ring_info["pins"])

    info = dict(kind=kind, w=w, l=l, fingers=fingers, body=body,
                gate_y=gate_y, rail_y=rail_y, pins=pins, columns=columns,
                gates=gates, x_pins=(xl, xr), ring=ring_info,
                devices=device_summary(fingers, w, l))
    return dw, info


def _bar(dw, layer, x0, x1, y, net):
    """Horizontal bar of width WIRE with square PAD at both ends."""
    dw.rect(layer, x0, y - WIRE / 2, x1, y + WIRE / 2, net)
    for x in (x0, x1):
        dw.rect(layer, x - PAD / 2, y - PAD / 2, x + PAD / 2, y + PAD / 2, net)


def guard_ring(dw, box, kind, net, y_bottom):
    """Tap ring (substrate or well contact) around `box`.

    nfet: P+ tap (psdm) to the p-substrate. pfet: N+ tap (nsdm) inside
    an nwell. Taps get licon, li1 all around (licon.16: all taps must be
    contacted) and met1 only on the bottom side, so met1 gate bars and
    met2 rails can leave the row over the other three sides.
    """
    x0, y0, x1, y1 = box
    t = RING_TAP
    sides = [(x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1),     # bottom, top
             (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)]     # left, right
    for s in sides:
        dw.rect("tap", *s, net)
    h = R.LICON / 2
    # contacts: horizontal sides full length, vertical sides between them
    for (sx0, sy0, sx1, sy1), horiz in zip(sides, (1, 1, 0, 0)):
        cxm, cym = (sx0 + sx1) / 2, (sy0 + sy1) / 2
        if horiz:
            xs = cut_positions(sx0 + R.TAP_ENC_LICON_1D, sx1 - R.TAP_ENC_LICON_1D,
                               R.LICON, R.LICON_S)
            pts = [(cx, cym) for cx in xs]
            dw.rect("li1", sx0, cym - h, sx1, cym + h, net)  # li.5 via 0.12 ends
        else:
            ys = cut_positions(sy0 + t + R.LICON_S, sy1 - t - R.LICON_S,
                               R.LICON, R.LICON_S)
            pts = [(cxm, cy) for cy in ys]
            dw.rect("li1", cxm - h, sy0, cxm + h, sy1, net)
        for cx, cy in pts:
            dw.rect("licon1", cx - h, cy - h, cx + h, cy + h, net)
    # met1 on the bottom side, centred on the routing grid line y_bottom
    yb = snap(y_bottom)
    bx0, bx1 = x0 + 0.06, x1 - 0.06
    dw.rect("met1", bx0, yb - PAD / 2, bx1, yb + PAD / 2, net)
    for cx in cut_positions(bx0 + R.M1_ENC_MCON_1D, bx1 - R.M1_ENC_MCON_1D,
                            R.MCON, R.MCON_S):
        dw.rect("mcon", cx - h, yb - h, cx + h, yb + h, net)
    # implant around the ring (nsd.5a / psd.5a) and nwell for pfet
    e = R.SDM_ENC_DIFF
    imp = "psdm" if kind == "nfet" else "nsdm"
    for sx0, sy0, sx1, sy1 in sides:
        dw.rect(imp, sx0 - e, sy0 - e, sx1 + e, sy1 + e)
    if kind == "pfet":
        n = R.NWELL_ENC_NTAP   # difftap.10, also covers difftap.8
        dw.rect("nwell", x0 - n, y0 - n, x1 + n, y1 + n, net)
    pins = [("met1", px, yb) for px in _grid_points(bx0 + PAD / 2, bx1 - PAD / 2)]
    return dict(box=box, pins=pins, y_met1=yb)


def _grid_points(a, b, p=TRACK):
    """All grid coordinates inside [a, b]."""
    i0 = math.ceil(round(a / p, 6))
    i1 = math.floor(round(b / p, 6))
    return [snap(i * p) for i in range(i0, i1 + 1)]


def device_summary(fingers, w, l):
    """Group fingers by device: {dev: dict(nf, w_total, nets)}."""
    out = {}
    for f in fingers:
        d = out.setdefault(f.dev, dict(nf=0, w=w, l=l, gate=f.gate,
                                       sd={f.left, f.right}))
        d["nf"] += 1
        d["sd"] |= {f.left, f.right}
    return out


def mosfet(name, kind="nfet", w=1.0, l=0.15, nf=4, dummies=0, ring=True,
           nets=("D", "G", "S", "B")):
    """A single multi-finger transistor (optionally with end dummies).

    Fingers alternate S-D-S-D so neighbouring fingers share a column.
    Dummy fingers sit at both ends, gate tied to the body net, both
    sides on the neighbouring S/D net (so they can never conduct).
    """
    d, g, s, b = nets
    fingers = []
    for i in range(nf):
        left, right = (s, d) if i % 2 == 0 else (d, s)
        fingers.append(Finger("M1", g, left, right))
    for _ in range(dummies):
        fingers.insert(0, Finger("DUMMY", b, fingers[0].left, fingers[0].left))
        fingers.append(Finger("DUMMY", b, fingers[-1].right, fingers[-1].right))
    return finger_row(name, kind, w, l, fingers, body=b, ring=ring)


def label_pins(dw, info, nets=None, side=0):
    """Put a pin + label on one pin node of each net (side 0 = left end).

    The label sits on the PAD square at the pin node, so Magic gives the
    net that name and makes it a port of the cell.
    """
    for net, groups in info["pins"].items():
        if nets is not None and net not in nets:
            continue
        nodes = groups[0]
        layer, x, y = nodes[min(side, len(nodes) - 1)]
        dw.pin(net, layer, (x - PAD / 2, y - PAD / 2, x + PAD / 2, y + PAD / 2))

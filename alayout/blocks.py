"""Glue used by the flows: place rows in a top cell, add ports, route,
write the LVS reference (with dummies), and run DRC + LVS.
"""
import os
import time

from .geom import Drawing
from .mosfet import PAD, TRACK
from . import netlist as NL
from . import route as RT
from . import verify as V


def shift_pins(pins, dx, dy):
    """Move every pin point of a row by (dx, dy)."""
    return {net: [[(l, round(x + dx, 4), round(y + dy, 4)) for l, x, y in g]
                  for g in groups] for net, groups in pins.items()}


class Assembly:
    """A top-level cell made of finger rows, ports and routes."""

    def __init__(self, name):
        self.dw = Drawing(name)
        self.name = name
        self.rows = []      # (name, info, dx, dy)
        self.pins = {}      # net -> list of pin groups (after shifting)
        self.ports = {}     # net -> (layer, x, y)
        self.keepouts = []  # boxes the router must not use (device areas)

    def add_row(self, row_name, dw_row, info, dx, dy):
        """Place a row. dx, dy must be multiples of TRACK (grid aligned)."""
        for v in (dx, dy):
            assert abs(v / TRACK - round(v / TRACK)) < 1e-6, "row offset off grid"
        self.dw.merge(dw_row, dx, dy)
        info = dict(info)
        info["pins"] = shift_pins(info["pins"], dx, dy)
        self.rows.append((row_name, info, dx, dy))
        if info.get("ring"):   # no routing over the transistors
            x0, y0, x1, y1 = info["ring"]["box"]
            self.keepouts.append((x0 + dx, y0 + dy, x1 + dx, y1 + dy))
        for net, groups in info["pins"].items():
            self.pins.setdefault(net, []).extend(groups)
        return info

    def add_port(self, net, layer, x, y):
        """A top-level pin: a PAD square with a pin label, on the grid."""
        h = PAD / 2
        box = self.dw.rect(layer, x - h, y - h, x + h, y + h, net)
        self.dw.pin(net, layer, box)
        self.pins.setdefault(net, []).append([(layer, x, y)])
        self.ports[net] = (layer, x, y)

    def label_net(self, net):
        """Text label (not a port) so the extracted netlist keeps the
        name of an internal net, e.g. N1 or TAIL in the OTA."""
        layer, x, y = self.pins[net][0][0]
        self.dw.label(layer, x, y, net, pin=False)

    def route(self, nets=None, margin=3 * TRACK, widths=None, order=None, **kw):
        """Maze-route the listed nets (default: every net with >1 group)."""
        nets = nets or [n for n, g in self.pins.items() if len(g) > 1]
        x0, y0, x1, y1 = self.dw.bbox()
        box = (x0 - margin, y0 - margin, x1 + margin, y1 + margin)
        todo = {n: self.pins[n] for n in nets}
        return RT.route_all(self.dw, todo, box, widths=widths, order=order,
                            keepouts=self.keepouts, **kw)

    def lvs_reference(self, circuit, path):
        """Write the schematic plus the dummy devices that the layout adds.

        Dummies are real transistors in the layout (gate tied to the body
        rail), so the LVS reference must list them too. Each dummy finger
        becomes one device; netgen merges parallel ones.
        """
        ref = NL.Circuit(circuit.name, list(circuit.pins), list(circuit.devices))
        k = 0
        for row_name, info, _, _ in self.rows:
            model = NL.NFET if info["kind"] == "nfet" else NL.PFET
            for f in info["fingers"]:
                if f.dev == "DUMMY":
                    k += 1
                    ref.devices.append(NL.Device(
                        f"DUM{k}", info["kind"], model, f.left, f.gate, f.right,
                        info["body"], info["w"], info["l"], 1, 1))
        NL.write_cdl(ref, path)
        return path


def signoff(dw, cell, workdir, ref=None, ref_cell=None):
    """GDS out, Magic DRC, Magic extraction, netgen LVS. Returns a dict."""
    os.makedirs(workdir, exist_ok=True)
    gds = os.path.join(workdir, cell + ".gds")
    dw.write_gds(gds)
    t0 = time.time()
    drc = V.magic_drc(gds, cell, workdir)
    res = dict(gds=gds, drc=drc["count"], drc_errors=drc["errors"])
    if ref:
        sp = V.magic_extract(gds, cell, workdir)
        lvs = V.netgen_lvs(sp, cell, ref, ref_cell or cell, workdir)
        res.update(lvs=lvs["match"], lvs_summary=lvs["summary"],
                   lvs_report=lvs["report"], layout_spice=sp)
    res["signoff_seconds"] = round(time.time() - t0, 2)
    return res


def report(res, title):
    """Print the sign-off numbers in a short, readable form."""
    print(f"== {title}")
    print(f"   GDS        : {res['gds']}")
    print(f"   Magic DRC  : {res['drc']} errors")
    for msg, n, box in res.get("drc_errors", [])[:10]:
        print(f"      {n} x {msg} at {box}")
    if "lvs" in res:
        print(f"   netgen LVS : {'MATCH' if res['lvs'] else 'MISMATCH'}")
        for ln in res["lvs_summary"].splitlines()[-4:]:
            print(f"      {ln}")


def offset_below(upper_bbox, row_bbox, gap_tracks=2):
    """Grid-aligned dy that puts a row below `upper_bbox` with a channel
    of at least `gap_tracks` routing tracks in between."""
    import math
    need = upper_bbox[1] - gap_tracks * TRACK - row_bbox[3]
    return round(math.floor(round(need / TRACK, 6)) * TRACK, 4)


def offset_above(lower_bbox, row_bbox, gap_tracks=2):
    """Grid-aligned dy that puts a row above `lower_bbox`."""
    import math
    need = lower_bbox[3] + gap_tracks * TRACK - row_bbox[1]
    return round(math.ceil(round(need / TRACK, 6)) * TRACK, 4)

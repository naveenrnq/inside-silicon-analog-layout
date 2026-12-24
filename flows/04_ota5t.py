"""Flow 04: complete 5-transistor OTA + bias mirror, netlist to layout.

  1. read flows/ota5t.cdl, recognise the diff pair and the two mirrors
  2. one finger row per matched group, common centroid where possible,
     dummies at the row ends, guard ring around every row
     (P+ substrate ring for NMOS rows, N+ well ring in nwell for PMOS)
  3. floorplan: simulated annealing orders the three rows (symmetric
     about one vertical axis, HPWL cost), then rows are stacked on the grid
  4. ports on the left side, A* maze routing of every net on met1/met2
  5. Magic DRC, Magic extraction, netgen LVS
"""
import json
import time
from common import outdir, save_results
from alayout import netlist, place, mosfet, blocks, render
from alayout.mosfet import TRACK

t0 = time.time()
out = outdir("04_ota5t")
ckt = netlist.read("ota5t.cdl")["OTA5T"]
print(netlist.summary(ckt))
dp = netlist.find_diff_pairs(ckt)[0]
mirrors = netlist.find_current_mirrors(ckt)
pm = next(m for m in mirrors if m["kind"] == "pfet")
nm = next(m for m in mirrors if m["kind"] == "nfet")


def build_row(row_name, names, pattern, kind, gate_order=None, rail_order=None):
    """Matched row for a group of devices (all same W per finger and L)."""
    devs = [ckt.device(n) for n in names]
    terms = {d.name: (d.g, d.s, d.d) for d in devs}
    body = "VSS" if kind == "nfet" else "VDD"
    seq = place.add_dummies(place.expand_units(pattern), 1)
    fingers = place.orient_fingers(seq, terms, dummy_gate=body)
    print(f"   {row_name:5s}: " + " ".join(s.replace("XM", "M") for s in seq)
          + f"   breaks={place.count_breaks(fingers)}")
    return mosfet.finger_row(row_name, kind, devs[0].w_finger, devs[0].l, fingers,
                             body=body, gate_order=gate_order, rail_order=rail_order)


a, b = dp["a"], dp["b"]
rows = {
    "PMIR": build_row("PMIR", [pm["ref"]] + pm["outs"],
                      place.common_centroid({pm["ref"]: 2, pm["outs"][0]: 2}), "pfet"),
    "NDP": build_row("NDP", [a, b], place.common_centroid({a: 2, b: 2}), "nfet",
                     gate_order=["INP", "INN", "VSS"]),
    "NBIAS": build_row("NBIAS", [nm["ref"]] + nm["outs"],
                       place.interdigitate({nm["outs"][0]: 2, nm["ref"]: 1}), "nfet"),
}

# ---- floorplan with simulated annealing ------------------------------
sizes, pinpos = {}, {}
for k, (dw, info) in rows.items():
    x0, y0, x1, y1 = dw.bbox()
    sizes[k] = (x1 - x0, y1 - y0)
    for net, groups in info["pins"].items():
        l_, x, y = groups[0][0]
        pinpos.setdefault(net, []).append((k, (x - x0, y - y0)))
nets = {n: p for n, p in pinpos.items() if len(p) > 1}
# start from a poor stacking (PMOS at the bottom) to show the annealer work
init, y = {}, 0.0
for k in ["PMIR", "NBIAS", "NDP"]:
    init[k] = (-sizes[k][0] / 2, y)
    y += sizes[k][1] + 3 * TRACK
pos, hist = place.anneal(sizes, nets, selfsym=list(rows), axis=0.0, gap=3 * TRACK,
                         seed=7, steps=6000, move_x=False, init=init)
order = sorted(rows, key=lambda k: -pos[k][1])          # top to bottom
h0, h1 = place.hpwl(init, sizes, nets), place.hpwl(pos, sizes, nets)
print("   floorplan (top->bottom):", order, f"  HPWL {h0:.1f} -> {h1:.1f} um")

# ---- stack the rows on the grid, centred on x = 0 ---------------------
top = blocks.Assembly("OTA5T")
placed = {}
for k in order:
    dw, info = rows[k]
    x0, _, x1, _ = dw.bbox()
    dx = round(round(-(x0 + x1) / 2 / TRACK) * TRACK, 4)
    dy = 0.0 if not placed else blocks.offset_below(top.dw.bbox(), dw.bbox(), 4)
    placed[k] = top.add_row(k, dw, info, dx, dy)

# ---- ports on a column left of everything -----------------------------
x0, y0, x1, y1 = top.dw.bbox()
port_x = round((round(x0 / TRACK) - 3) * TRACK, 4)
used = set()
for net in ckt.pins:
    y = top.pins[net][0][0][2]                     # y of the first pin found
    while round(y / TRACK) in used:
        y = round(y + TRACK, 4)
    used.add(round(y / TRACK))
    top.add_port(net, "met2", port_x, y)
for net in ("N1", "TAIL"):          # keep internal net names in extraction
    top.label_net(net)
r = top.route(order=["VSS", "VDD", "TAIL", "N1", "OUT", "IBIAS", "INP", "INN"])
print(f"   routed {r['routed']} failed {r['failed']} "
      f"wire {r['wirelength']} um, {r['vias']} vias, attempts {r['attempts']}")

# ---- sign-off ---------------------------------------------------------
ref = top.lvs_reference(ckt, f"{out}/OTA5T_lvs.cdl")
res = blocks.signoff(top.dw, "OTA5T", out, ref=ref)
blocks.report(res, "flow 04: 5T OTA + bias mirror")
render.render(res["gds"], f"{out}/OTA5T.png", title="5T OTA, SKY130 (open PDK)")
render.render_layers(res["gds"], f"{out}/OTA5T_steps.png")
x0, y0, x1, y1 = top.dw.bbox()
res.update(floorplan=order, hpwl_initial=round(h0, 1), hpwl_annealed=round(h1, 1), routed=r["routed"], failed=r["failed"],
           wirelength_um=r["wirelength"], vias=r["vias"],
           size_um=[round(x1 - x0, 2), round(y1 - y0, 2)],
           area_um2=round((x1 - x0) * (y1 - y0), 1))
print(f"   size       : {x1 - x0:.2f} x {y1 - y0:.2f} um")
save_results("04_ota5t", res, t0)

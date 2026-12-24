"""Flow 03: differential pair in common centroid, 1D (ABBA) and 2D.

1D: units of two fingers (S-D-S), pattern A B B A -> fingers AABBBBAA,
    dummies at both ends. Both devices have the same centroid.
2D: two rows, cross-coupled quad  A B B A / B A A B (one finger units).
    Cancels gradients in x and in y; the dummy capacitance lands on DA
    in one row and on DB in the other, so it is balanced as well.
Both versions are routed, DRC checked and LVS checked.
"""
import time
from common import outdir, save_results
from alayout import netlist, place, mosfet, blocks, render
from alayout.mosfet import TRACK

t0 = time.time()
out = outdir("03_diff_pair")
ckt = netlist.read("diffpair.cdl")["DIFFPAIR"]
print(netlist.summary(ckt))
pair = netlist.find_diff_pairs(ckt)[0]
A, B = ckt.device(pair["a"]), ckt.device(pair["b"])
terms = {A.name: (A.g, A.s, A.d), B.name: (B.g, B.s, B.d)}
w, l = A.w_finger, A.l
results = {}


def add_ports(top, info, x):
    """Ports on a column left of the rows, one per signal."""
    top.add_port("INP", "met2", x, info["gate_y"]["INP"] + TRACK)
    top.add_port("INN", "met2", x, info["gate_y"]["INN"] + TRACK)
    top.add_port("DA", "met2", x, info["rail_y"]["DA"])
    top.add_port("DB", "met2", x, info["rail_y"]["DB"])
    top.add_port("TAIL", "met2", x, info["rail_y"]["TAIL"])
    top.add_port("VSS", "met1", x, info["ring"]["y_met1"])


# ---------- 1D common centroid --------------------------------------
units = {A.name: A.nf // 2, B.name: B.nf // 2}          # 2 units each
seq = place.add_dummies(place.expand_units(place.common_centroid(units)), 1)
print("   1D pattern :", " ".join("A" if s == A.name else "B" if s == B.name else "d"
                                  for s in seq))
print(f"   centroids  : A {place.centroid(seq, A.name):.2f}  B {place.centroid(seq, B.name):.2f}")
fingers = place.orient_fingers(seq, terms, dummy_gate="VSS")
row, info = mosfet.finger_row("DP_ROW", "nfet", w, l, fingers, body="VSS",
                              gate_order=["INP", "INN", "VSS"])
top = blocks.Assembly("DIFFPAIR_CC1D")
info = top.add_row("row", row, info, 0, 0)
add_ports(top, info, info["x_pins"][0] - 3 * TRACK)
r = top.route()
print(f"   routed {r['routed']} failed {r['failed']}")
ref = top.lvs_reference(ckt, f"{out}/DIFFPAIR_CC1D_lvs.cdl")
# the reference subckt must carry the layout cell name
text = open(ref).read().replace(".subckt DIFFPAIR ", ".subckt DIFFPAIR_CC1D ")
open(ref, "w").write(text)
res1 = blocks.signoff(top.dw, "DIFFPAIR_CC1D", out, ref=ref)
blocks.report(res1, "flow 03a: diff pair, 1D common centroid ABBA")
render.render(res1["gds"], f"{out}/DIFFPAIR_CC1D.png", title="diff pair, common centroid A B B A")
results["cc1d"] = dict(drc=res1["drc"], lvs=res1["lvs"], pattern=seq,
                       failed=r["failed"], wirelength_um=r["wirelength"])

# ---------- 2D common centroid (cross-coupled quad) ------------------
rows2 = place.common_centroid_2d({A.name: 2, B.name: 2})
top2 = blocks.Assembly("DIFFPAIR_CC2D")
placed = []
for k, rseq in enumerate(rows2):
    print(f"   2D row {k}   :", " ".join("A" if s == A.name else "B" for s in rseq))
    f = place.orient_fingers(place.add_dummies(rseq, 1), terms, dummy_gate="VSS")
    rw, ri = mosfet.finger_row(f"DP2_ROW{k}", "nfet", w, l, f, body="VSS",
                               gate_order=["INP", "INN", "VSS"],
                               rail_order=["DA", "TAIL", "DB"])
    dy = 0.0 if k == 0 else blocks.offset_below(top2.dw.bbox(), rw.bbox(), 3)
    placed.append(top2.add_row(f"row{k}", rw, ri, 0, dy))
add_ports(top2, placed[0], placed[0]["x_pins"][0] - 3 * TRACK)
r2 = top2.route()
print(f"   routed {r2['routed']} failed {r2['failed']}")
ref2 = top2.lvs_reference(ckt, f"{out}/DIFFPAIR_CC2D_lvs.cdl")
text = open(ref2).read().replace(".subckt DIFFPAIR ", ".subckt DIFFPAIR_CC2D ")
open(ref2, "w").write(text)
res2 = blocks.signoff(top2.dw, "DIFFPAIR_CC2D", out, ref=ref2)
blocks.report(res2, "flow 03b: diff pair, 2D common centroid (cross-coupled quad)")
render.render(res2["gds"], f"{out}/DIFFPAIR_CC2D.png", title="diff pair, 2D common centroid")
results["cc2d"] = dict(drc=res2["drc"], lvs=res2["lvs"], pattern=rows2,
                       failed=r2["failed"], wirelength_um=r2["wirelength"])

save_results("03_diff_pair", dict(results=results,
             drc=res1["drc"] + res2["drc"], lvs=res1["lvs"] and res2["lvs"]), t0)

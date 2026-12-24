"""Flow 02: NMOS current mirror (1:1:2), interdigitated, with dummies.

Steps: read CDL -> find the mirror by topology -> interdigitated pattern
in units of 2 fingers (a unit S-D-S shares its drain) -> dummies at the
ends -> orient fingers for diffusion sharing -> draw the row -> maze
route -> Magic DRC -> Magic extraction -> netgen LVS.
"""
import time
from common import outdir, save_results
from alayout import netlist, place, mosfet, blocks, render
from alayout.mosfet import TRACK

t0 = time.time()
out = outdir("02_current_mirror")
ckt = netlist.read("mirror3.cdl")["NMIRROR3"]
print(netlist.summary(ckt))

# 1. recognise the mirror and make one unit (2 fingers) per 2 um x 2 fingers
m = netlist.find_current_mirrors(ckt)[0]
names = [m["ref"]] + m["outs"]
devs = {n: ckt.device(n) for n in names}
units = {n: devs[n].nf // 2 for n in names}            # 1, 1, 2
seq = place.add_dummies(place.expand_units(place.interdigitate(units)), 1)
print("   pattern    :", " ".join(s.replace("XM", "") for s in seq))
for n in names:
    print(f"   centroid {n}: {place.centroid(seq, n):.2f}")

# 2. finger orientation (S/D) with fewest diffusion breaks
terms = {n: (d.g, d.s, d.d) for n, d in devs.items()}
fingers = place.orient_fingers(seq, terms, dummy_gate="VSS")
print("   breaks     :", place.count_breaks(fingers))

# 3. draw the row (all devices share W per finger and L)
w, l = devs[names[0]].w_finger, devs[names[0]].l
row, info = mosfet.finger_row("MIRROR_ROW", "nfet", w, l, fingers, body="VSS")

# 4. top cell: place the row, add ports to the left, route
top = blocks.Assembly("NMIRROR3")
info = top.add_row("row", row, info, 0.0, 0.0)
xl = info["x_pins"][0]
ys = sorted({y for g in info["pins"]["IREF"] for _, _, y in g})
port_x = xl - 3 * TRACK
top.add_port("IREF", "met2", port_x, info["gate_y"]["IREF"] + TRACK)
top.add_port("OUT1", "met2", port_x, info["rail_y"]["OUT1"])
top.add_port("OUT2", "met2", port_x, info["rail_y"]["OUT2"])
top.add_port("VSS", "met1", port_x, info["ring"]["y_met1"])
r = top.route()
print(f"   routed     : {r['routed']}  failed: {r['failed']}  "
      f"wire {r['wirelength']} um, {r['vias']} vias")

# 5. sign-off. The LVS reference = the CDL plus the dummy transistors.
ref = top.lvs_reference(ckt, f"{out}/NMIRROR3_lvs.cdl")
res = blocks.signoff(top.dw, "NMIRROR3", out, ref=ref)
blocks.report(res, "flow 02: 1:1:2 current mirror, interdigitated + dummies")
render.render(res["gds"], f"{out}/NMIRROR3.png", title="NMOS mirror 1:1:2, interdigitated")
res.update(pattern=seq, routed=r["routed"], failed=r["failed"],
           wirelength_um=r["wirelength"], vias=r["vias"])
save_results("02_current_mirror", res, t0)

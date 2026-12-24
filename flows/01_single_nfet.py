"""Flow 01: one multi-finger nfet_01v8, checked with Magic DRC.

Shows: the finger row generator, contacts, li1/met1 straps, gate
contacts, implant, guard ring, pins, and a DRC run. We also extract it
and run LVS against a one-line CDL, as a first taste of verification.
"""
import time
from common import outdir, save_results
from alayout import mosfet, blocks, render, netlist

t0 = time.time()
name = "NFET_W1_NF4"
out = outdir("01_single_nfet")

# W per finger 1 um, L 0.15 um, 4 fingers -> total W = 4 um
dw, info = mosfet.mosfet(name, "nfet", w=1.0, l=0.15, nf=4, dummies=0)
mosfet.label_pins(dw, info)        # pins D, G, S, B on the left row end

cdl = f"""* reference netlist for flow 01
.subckt {name} D G S B
XM1 D G S B sky130_fd_pr__nfet_01v8 W=4 L=0.15 nf=4
.ends
"""
ref = f"{out}/{name}.cdl"
open(ref, "w").write(cdl)
print(netlist.summary(netlist.read(ref)[name]))

res = blocks.signoff(dw, name, out, ref=ref)
blocks.report(res, "flow 01: single nfet, W=1 um x 4 fingers, L=0.15 um")
render.render(res["gds"], f"{out}/{name}.png", title="nfet_01v8 W=1 L=0.15 nf=4")
render.render_layers(res["gds"], f"{out}/{name}_steps.png")
x0, y0, x1, y1 = dw.bbox()
res["area_um2"] = round((x1 - x0) * (y1 - y0), 2)
print(f"   cell size  : {x1 - x0:.2f} x {y1 - y0:.2f} um")
save_results("01_single_nfet", res, t0)

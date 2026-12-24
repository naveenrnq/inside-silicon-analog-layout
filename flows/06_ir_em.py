"""Flow 06: supply rail width, IR drop and EM quick calculator.

Sheet and via resistances come from the PDK (sky130A.tech extract
section). EM current densities are ASSUMPTIONS (see alayout/power.py).
Part A: the OTA from flow 04 (about 28 uA from VDD).
Part B: a what-if table for a bigger block (1 mA and 10 mA rails).
Part C: a plot of IR drop versus rail width, for the video.
"""
import json
import os
import time
from common import outdir, save_results, HERE
from alayout import power
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

t0 = time.time()
out = outdir("06_ir_em")
rs, rc = power.read_sheet_resistance()
print("   sheet resistance (ohm/sq) from sky130A.tech:", rs)
print("   contact resistance (ohm/cut)               :", rc)
print("   EM limits used (ASSUMED, not foundry data) :", power.J_MAX, "mA/um")

# ---- A: the OTA ------------------------------------------------------
idd_ma = 0.028
pex = os.path.join(HERE, "out/05_pex_sim/results.json")
if os.path.exists(pex):
    idd_ma = abs(json.load(open(pex))["post"]["idd"]) * 1e3
rail_len, rail_w = 20.0, 0.26          # um, router wire width in flow 04
drop = power.ir_drop(idd_ma, rs["met1"], rail_len, rail_w)
print(f"\n   A) OTA supply current {idd_ma * 1e3:.1f} uA on a {rail_len} um x {rail_w} um met1 rail:")
print(f"      R = {power.rail_resistance(rs['met1'], rail_len, rail_w):.2f} ohm, "
      f"IR drop = {drop * 1e3:.2f} uV, EM width needed = "
      f"{power.width_for_em(idd_ma, 'met1') * 1e3:.1f} nm (so min width rules)")

# ---- B: what-if table ---------------------------------------------------
rows = []
print("\n   B) rail 100 um long, target drop 10 mV (lumped load at the far end)")
print("      I(mA)  layer  W_IR(um)  W_EM(um)  W_use(um)  drop(mV)  vias")
for i_ma in (1.0, 10.0):
    for layer in ("met1", "met2", "met3"):
        w_ir = power.width_for_drop(i_ma, rs[layer], 100.0, 10.0)
        w_em = power.width_for_em(i_ma, layer)
        w = max(w_ir, w_em, 0.3 if layer == "met3" else 0.14)
        w = round(w + 0.0049, 2)
        d = power.ir_drop(i_ma, rs[layer], 100.0, w)
        nv = power.vias_for_current(i_ma, "via2" if layer == "met3" else "via")
        rows.append(dict(i_ma=i_ma, layer=layer, w_ir=round(w_ir, 3), w_em=round(w_em, 3),
                         w=w, drop_mv=round(d, 2), vias=nv))
        print(f"      {i_ma:5.1f}  {layer:5s} {w_ir:9.3f} {w_em:9.3f} {w:10.2f} {d:9.2f} {nv:5d}")

# ---- C: plot -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(7, 4))
widths = [0.14 + 0.02 * k for k in range(0, 300)]
for layer, c in (("met1", "#911eb4"), ("met2", "#f58231"), ("met3", "#1f9e9e")):
    ax.plot(widths, [power.ir_drop(1.0, rs[layer], 100, w) for w in widths], color=c,
            label=f"{layer} ({rs[layer]} ohm/sq)")
ax.axhline(10, ls="--", color="gray")
ax.text(5.2, 11, "10 mV budget", color="gray")
ax.set_yscale("log")
ax.set_xlabel("rail width (um)")
ax.set_ylabel("IR drop (mV)")
ax.set_title("1 mA through a 100 um SKY130 rail")
ax.legend()
fig.tight_layout()
fig.savefig(f"{out}/ir_drop_vs_width.png", dpi=150)
save_results("06_ir_em", dict(sheet_ohm_sq=rs, contact_ohm=rc, j_max_assumed=power.J_MAX,
                              ota_idd_ma=idd_ma, ota_drop_uv=round(drop * 1e3, 3),
                              table=rows), t0)

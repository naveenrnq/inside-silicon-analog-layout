"""Flow 05: parasitic extraction (PEX) of the OTA and ngspice comparison.

Needs flows/out/04_ota5t/OTA5T.gds (run flow 04 first; done automatically
if missing). Runs the same testbench twice, SKY130 tt corner, 27 C:
  pre-layout : the schematic CDL (W per finger, m = fingers)
  post-layout: Magic extraction with every parasitic capacitor
Measures open-loop gain, unity-gain bandwidth, phase margin, supply
current and the 10-90 % rise time of a unity-gain buffer step.
"""
import os
import re
import subprocess
import sys
import time
from common import outdir, save_results, HERE
from alayout import netlist, verify

t0 = time.time()
out = outdir("05_pex_sim")
gds = os.path.join(HERE, "out/04_ota5t/OTA5T.gds")
if not os.path.exists(gds):
    subprocess.run([sys.executable, "04_ota5t.py"], cwd=HERE, check=True)

# 1. netlists: schematic (split fingers) and layout with parasitics
ckt = netlist.read(os.path.join(HERE, "ota5t.cdl"))["OTA5T"]
pre = f"{out}/OTA5T_pre.spice"
netlist.write_cdl(ckt, pre, split_fingers=True)
post = verify.magic_extract(gds, "OTA5T", out, pex=True)
text = open(post).read()
caps = [ln for ln in text.splitlines() if ln.startswith("C")]
ctot = sum(verify._num(re.sub(r"f$", "", ln.split()[3])) for ln in caps
           if ln.split()[3].endswith("f"))
print(f"   PEX        : {len(caps)} capacitors, total {ctot:.1f} fF")
for ln in sorted(caps, key=lambda s: -float(s.split()[3].rstrip("f") or 0))[:6]:
    print("      ", ln)

CL = "200f"
IB = "10u"


def deck(netfile, tag):
    """Testbench text. Pins are connected by name (order from .subckt)."""
    sub = open(netfile).read()
    pins = re.search(r"^\.subckt\s+OTA5T\s+(.*)$", sub, re.M | re.I).group(1).split()
    conn = {"INP": "inp", "INN": "inn", "OUT": "out", "IBIAS": "ibias",
            "VDD": "vdd", "VSS": "0"}
    conn_b = dict(conn, INN="out", INP="inb", OUT="out")
    inst = lambda c, n: f"X{n} " + " ".join(c[p] for p in pins) + " OTA5T"
    return f"""* OTA5T {tag}, sky130 tt
.lib {{LIB}} tt
.include {os.path.abspath(netfile)}
.temp 27
VDD vdd 0 1.8
IB  vdd ibias {IB}
* open loop: AC on INP, both inputs at 0.9 V common mode
VIP inp 0 DC 0.9 AC 1
VIN inn 0 DC 0.9
{inst(conn, "OL")}
CL out 0 {CL}
* unity-gain buffer for the step test (separate copy)
VDD2 vdd2 0 1.8
IB2  vdd2 ibb {IB}
VSTEP inb 0 PULSE(0.7 1.1 10n 50p 50p 200n 400n)
X{'BUF'} {' '.join(dict(conn_b, VDD='vdd2', IBIAS='ibb', OUT='ob', INN='ob')[p] for p in pins)} OTA5T
CLB ob 0 {CL}
.control
op
echo NV vout_dc $&v(out)
echo NV vn1_dc $&v(xol.n1)
echo NV idd $&i(vdd)
ac dec 40 10 10G
let gdb = db(v(out))
let ph = 180/pi*cph(v(out))
meas ac nv_a0 find gdb at=10
meas ac nv_ugbw when gdb=0
meas ac nv_ph find ph when gdb=0
let a3 = nv_a0 - 3
meas ac nv_f3db when gdb=a3
echo NV a0_db $&nv_a0
echo NV ugbw_hz $&nv_ugbw
echo NV f3db_hz $&nv_f3db
tran 20p 150n
meas tran nv_tr trig v(ob) val=0.74 rise=1 targ v(ob) val=1.06 rise=1
echo NV rise_10_90_s $&nv_tr
wrdata {out}/{tag}_ac.txt
.endc
.end
"""


nums = {}
for tag, net in (("pre", pre), ("post", post)):
    o = verify.ngspice(deck(net, tag), out, f"tb_{tag}")
    v = verify.parse_nv(o)
    if "a0_db" not in v:
        print(o[-3000:])
        raise SystemExit(f"simulation {tag} failed")
    v["pm_deg"] = 180.0 + v["nv_ph"]          # phase margin from phase at UGBW
    nums[tag] = {k: v[k] for k in ("a0_db", "ugbw_hz", "pm_deg", "f3db_hz",
                                   "rise_10_90_s", "idd", "vout_dc")}

print("\n   metric              pre-layout     post-layout    change")
for k, unit, sc in (("a0_db", "dB", 1), ("f3db_hz", "kHz", 1e-3), ("ugbw_hz", "MHz", 1e-6),
                    ("pm_deg", "deg", 1), ("rise_10_90_s", "ns", 1e9),
                    ("idd", "uA", -1e6), ("vout_dc", "V", 1)):
    a, b = nums["pre"][k] * sc, nums["post"][k] * sc
    ch = (b - a) / a * 100 if a else 0
    print(f"   {k:14s} {a:12.3f} {b:14.3f} {unit:4s} {ch:+7.1f} %")
save_results("05_pex_sim", dict(pre=nums["pre"], post=nums["post"],
                                 n_caps=len(caps), cap_total_fF=round(ctot, 2),
                                 load=CL, ibias=IB, corner="tt", temp_c=27), t0)

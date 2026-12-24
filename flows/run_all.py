"""Run all six flows in order and print a one-line summary for each."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWS = ["01_single_nfet", "02_current_mirror", "03_diff_pair",
         "04_ota5t", "05_pex_sim", "06_ir_em"]
for f in FLOWS:
    t0 = time.time()
    p = subprocess.run([sys.executable, f + ".py"], cwd=HERE)
    r = json.load(open(os.path.join(HERE, "out", f, "results.json")))
    print(f"### {f}: exit {p.returncode}, DRC {r.get('drc', '-')}, "
          f"LVS {r.get('lvs', '-')}, {time.time() - t0:.1f} s\n")

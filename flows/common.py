"""Small helpers shared by the flow scripts."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))   # make "import alayout" work

OUT = os.path.join(HERE, "out")


def outdir(name):
    """flows/out/<name>/ (created if needed)."""
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    return d


def save_results(name, data, t0):
    """Write flows/out/<name>/results.json (read by the tests and README)."""
    data = dict(data)
    data["runtime_s"] = round(time.time() - t0, 1)
    clean = {k: v for k, v in data.items() if isinstance(v, (int, float, str, bool, list, dict))}
    with open(os.path.join(outdir(name), "results.json"), "w") as f:
        json.dump(clean, f, indent=2, default=str)
    print(f"   runtime    : {data['runtime_s']} s")
    return data

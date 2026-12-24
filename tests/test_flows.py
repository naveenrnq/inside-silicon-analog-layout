"""Run every flow and check the sign-off numbers it wrote.

    /home/user/nvenv/bin/python -m pytest -v tests
"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOWS = os.path.join(ROOT, "flows")
sys.path.insert(0, ROOT)


def run_flow(script, name):
    p = subprocess.run([sys.executable, script], cwd=FLOWS, capture_output=True,
                       text=True, timeout=1800)
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    with open(os.path.join(FLOWS, "out", name, "results.json")) as f:
        return json.load(f)


def test_01_single_nfet():
    r = run_flow("01_single_nfet.py", "01_single_nfet")
    assert r["drc"] == 0
    assert r["lvs"] is True


def test_02_current_mirror():
    r = run_flow("02_current_mirror.py", "02_current_mirror")
    assert r["drc"] == 0
    assert r["lvs"] is True
    assert r["failed"] == []


def test_03_diff_pair():
    r = run_flow("03_diff_pair.py", "03_diff_pair")
    for k in ("cc1d", "cc2d"):
        assert r["results"][k]["drc"] == 0
        assert r["results"][k]["lvs"] is True
        assert r["results"][k]["failed"] == []


def test_04_ota5t():
    r = run_flow("04_ota5t.py", "04_ota5t")
    assert r["drc"] == 0
    assert r["lvs"] is True
    assert r["failed"] == []


def test_05_pex_sim():
    r = run_flow("05_pex_sim.py", "05_pex_sim")
    assert r["n_caps"] > 0
    for tag in ("pre", "post"):
        assert r[tag]["a0_db"] > 20          # it is an amplifier
        assert r[tag]["ugbw_hz"] > 1e6
    # parasitics can only slow the circuit down
    assert r["post"]["ugbw_hz"] <= r["pre"]["ugbw_hz"]


def test_06_ir_em():
    r = run_flow("06_ir_em.py", "06_ir_em")
    assert r["sheet_ohm_sq"]["met1"] == pytest.approx(0.125)
    assert r["sheet_ohm_sq"]["li1"] == pytest.approx(12.8)


def test_checks_catch_errors(tmp_path):
    """The checkers must fail on purpose-made mistakes (no fake passes)."""
    from alayout import mosfet, verify
    from alayout.geom import Drawing
    # DRC: two met1 shapes 0.10 um apart violate m1.2 (0.14 um)
    dw = Drawing("BAD")
    dw.rect("met1", 0, 0, 1, 0.3)
    dw.rect("met1", 0, 0.4, 1, 0.7)
    gds = dw.write_gds(str(tmp_path / "bad.gds"))
    r = verify.magic_drc(gds, "BAD", str(tmp_path))
    assert r["count"] > 0 and any("m1.2" in e[0] or "Metal1 spacing" in e[0]
                                  for e in r["errors"])
    # LVS: correct layout, wrong width in the reference -> no match
    dw, info = mosfet.mosfet("NF", "nfet", w=1.0, l=0.15, nf=2)
    mosfet.label_pins(dw, info)
    gds = dw.write_gds(str(tmp_path / "nf.gds"))
    sp = verify.magic_extract(gds, "NF", str(tmp_path))
    ref = tmp_path / "nf.spice"
    ref.write_text(".subckt NF D G S B\nXM1 D G S B sky130_fd_pr__nfet_01v8 "
                   "W=3 L=0.15 nf=2\n.ends\n")
    assert verify.netgen_lvs(sp, "NF", str(ref), "NF", str(tmp_path))["match"] is False
    ref.write_text(".subckt NF D G S B\nXM1 D G S B sky130_fd_pr__nfet_01v8 "
                   "W=2 L=0.15 nf=2\n.ends\n")
    assert verify.netgen_lvs(sp, "NF", str(ref), "NF", str(tmp_path))["match"] is True


def test_via_stack_drc(tmp_path):
    """li1 -> met3 via stacks (mcon, via, via2) are DRC clean on their own."""
    from alayout import verify
    from alayout.geom import Drawing, via_stack
    dw = Drawing("VSTACK")
    for k in range(3):
        via_stack(dw, k * 1.2, 0, "li1", "met3", "N")
    gds = dw.write_gds(str(tmp_path / "vs.gds"))
    assert verify.magic_drc(gds, "VSTACK", str(tmp_path))["count"] == 0

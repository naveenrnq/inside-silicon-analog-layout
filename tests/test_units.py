"""Fast unit tests (no external tools needed)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alayout import netlist, place, rules, mosfet, route  # noqa: E402

CDL = """* test
.subckt T A B OUT VDD VSS
XM1 N1 A T VSS sky130_fd_pr__nfet_01v8 W=4 L=0.5 nf=2 $ comment
XM2 OUT B T VSS sky130_fd_pr__nfet_01v8
+ W=4 L=0.5 nf=2
XM3 N1 N1 VDD VDD sky130_fd_pr__pfet_01v8 W=2u L=500n
XM4 OUT N1 VDD VDD sky130_fd_pr__pfet_01v8 W=2 L=0.5
R1 A B 1k
.ends
"""


def test_parse_and_topology():
    c = netlist.parse(CDL)["T"]
    assert len(c.devices) == 4
    m2 = c.device("XM2")
    assert m2.w == 4 and m2.l == 0.5 and m2.nf == 2
    assert abs(c.device("XM3").w - 2) < 1e-9 and abs(c.device("XM3").l - 0.5) < 1e-9
    assert netlist.find_diff_pairs(c)[0]["source"] == "T"
    mir = netlist.find_current_mirrors(c)
    assert mir[0]["ref"] == "XM3" and mir[0]["outs"] == ["XM4"]


def test_patterns():
    assert place.common_centroid({"A": 2, "B": 2}) == ["A", "B", "B", "A"]
    s = place.common_centroid({"A": 4, "B": 4})
    assert place.centroid(s, "A") == place.centroid(s, "B")
    q = place.common_centroid_2d({"A": 2, "B": 2})
    assert q[1] == ["B", "A", "A", "B"]
    f = place.orient_fingers(place.add_dummies(place.expand_units(["A", "B", "B", "A"])),
                             {"A": ("G1", "S", "DA"), "B": ("G2", "S", "DB")}, "VSS")
    assert place.count_breaks(f) == 0
    assert f[0].dev == "DUMMY" and f[0].left == f[0].right == "S"


def test_rules_grid():
    assert rules.snap(0.1234) == 0.125
    assert rules.SD_INNER == 0.28
    assert mosfet.TRACK >= rules.POLY_PAD_H + rules.POLY_S - 1e-9


def test_anneal_deterministic():
    blocks = {"a": (2, 1), "b": (2, 1), "c": (2, 1)}
    nets = {"n": [("a", (1, 0.5)), ("c", (1, 0.5))]}
    p1, _ = place.anneal(blocks, nets, selfsym=list(blocks), seed=3, steps=500, move_x=False)
    p2, _ = place.anneal(blocks, nets, selfsym=list(blocks), seed=3, steps=500, move_x=False)
    assert p1 == p2


def test_router_simple():
    from alayout.geom import Drawing
    dw = Drawing("R")
    dw.rect("met1", 1.0, 1.0, 1.3, 4.0, "OBST")      # a wall in the way
    r = route.route_all(dw, {"N": [[("met1", 0.0, 2.16)], [("met1", 2.7, 2.16)]]},
                        (-1, -1, 4, 6))
    assert r["failed"] == []
    assert route.width_for_current(2.0) == 2.0

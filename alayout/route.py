"""Grid based maze router (A*) on met1 + met2 with via1.

The routing grid has pitch TRACK (0.54 um) in x and y. Each grid point
exists on two layers:
    layer 0 = met1, preferred direction horizontal
    layer 1 = met2, preferred direction vertical
Moving along the preferred direction costs 1, against it `wrong_way`,
and a via costs `via_cost`. A* finds the cheapest path from the tree
already built for a net to the nearest unconnected pin of that net.

Blocking: every existing met1/met2 shape (devices, bars, rails, rings)
blocks all grid points whose via pad would come closer than the metal
spacing rule (m1.2 / m2.2 = 0.14 um) to it. Only the pin points of a net
are opened again, for that net only. Wires that the router has drawn
block other nets the same way.

Wire width: `width_for_current()` picks a width from a current and an
assumed maximum current density. The default density is an ASSUMPTION
for teaching (see README); use the foundry EM tables for real designs.
"""
import heapq
import math

from . import rules as R
from .rules import snap
from .mosfet import TRACK, WIRE, PAD

LAYERS = ("met1", "met2")
SPACING = {"met1": R.M1_S, "met2": R.M2_S}   # m1.2, m2.2


def width_for_current(i_ma, j_ma_per_um=1.0, min_w=WIRE):
    """Wire width (um) for a DC current, rounded up to the 5 nm grid.

    ASSUMPTION: j_ma_per_um = 1.0 mA per um of width is a teaching
    placeholder, not a SKY130 number. Real limits depend on temperature,
    layer, and lifetime; take them from the foundry EM rules.
    """
    return max(min_w, R.snap_up(i_ma / j_ma_per_um))


class Grid:
    """Routing grid over the box (x0, y0)-(x1, y1); points at k * TRACK."""

    def __init__(self, box, pitch=TRACK):
        x0, y0, x1, y1 = box
        self.p = pitch
        self.i0 = math.floor(round(x0 / pitch, 6))
        self.j0 = math.floor(round(y0 / pitch, 6))
        self.ni = math.ceil(round(x1 / pitch, 6)) - self.i0 + 1
        self.nj = math.ceil(round(y1 / pitch, 6)) - self.j0 + 1
        # owner[(layer, i, j)] = net name, or "#" for blocked
        self.owner = {}

    def xy(self, i, j):
        return snap((i + self.i0) * self.p), snap((j + self.j0) * self.p)

    def ij(self, x, y):
        return (round(x / self.p) - self.i0, round(y / self.p) - self.j0)

    def inside(self, i, j):
        return 0 <= i < self.ni and 0 <= j < self.nj

    def usable(self, node, net):
        o = self.owner.get(node)
        return o is None or o == net

    # ---- blocking from shapes -----------------------------------------
    def block_shapes(self, shapes, halo=PAD / 2):
        """Block grid points too close to any met1/met2 shape."""
        for layer, (x0, y0, x1, y1), net in shapes:
            if layer not in LAYERS:
                continue
            L = LAYERS.index(layer)
            r = halo + SPACING[layer] - 1e-6   # pad half size + spacing
            ia, ja = self.ij(x0 - r, y0 - r)
            ib, jb = self.ij(x1 + r, y1 + r)
            for i in range(ia - 1, ib + 2):
                for j in range(ja - 1, jb + 2):
                    if not self.inside(i, j):
                        continue
                    x, y = self.xy(i, j)
                    if x0 - r < x < x1 + r and y0 - r < y < y1 + r:
                        self.owner[(L, i, j)] = "#"

    def block_box(self, box, layers=(0, 1)):
        """Keep-out area: no routing on these layers inside the box."""
        x0, y0, x1, y1 = box
        for i in range(self.ni):
            for j in range(self.nj):
                x, y = self.xy(i, j)
                if x0 <= x <= x1 and y0 <= y <= y1:
                    for L in layers:
                        self.owner[(L, i, j)] = "#"

    def open_pin(self, layer, x, y, net):
        """Allow `net` (only) to use a pin point."""
        i, j = self.ij(x, y)
        self.owner[(LAYERS.index(layer), i, j)] = net
        return (LAYERS.index(layer), i, j)


def astar(grid, sources, targets, net, wrong_way=3.0, via_cost=4.0, max_iter=400000):
    """Cheapest path from any source node to any target node.

    Nodes are (layer, i, j). Heuristic: Manhattan distance to the
    nearest target (admissible because every step costs >= 1).
    """
    tset = set(targets)
    tlist = list(tset)

    def h(n):
        return min(abs(n[1] - t[1]) + abs(n[2] - t[2]) for t in tlist)

    openq = []
    g = {}
    prev = {}
    for s in sources:
        g[s] = 0.0
        heapq.heappush(openq, (h(s), 0.0, s))
    it = 0
    while openq and it < max_iter:
        it += 1
        f, gc, n = heapq.heappop(openq)
        if gc > g.get(n, 1e18):
            continue
        if n in tset:
            path = [n]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        L, i, j = n
        steps = []
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pref = (dj == 0) if L == 0 else (di == 0)
            steps.append(((L, i + di, j + dj), 1.0 if pref else wrong_way))
        steps.append(((1 - L, i, j), via_cost))
        for m, c in steps:
            if not grid.inside(m[1], m[2]) or not grid.usable(m, net):
                continue
            if m[0] != L and not grid.usable((L, i, j), net):
                continue
            ng = gc + c
            if ng < g.get(m, 1e18):
                g[m] = ng
                prev[m] = n
                heapq.heappush(openq, (ng + h(m), ng, m))
    return None


def route_net(grid, net, terminals, **kw):
    """Connect all terminal groups of one net (a Steiner-like tree).

    terminals: list of groups; each group is a list of nodes that are
    already connected to each other (e.g. both ends of one rail).
    Returns the list of paths, or None if a group cannot be reached.
    """
    tree = set(terminals[0])
    todo = [set(t) for t in terminals[1:]]
    paths = []
    while todo:
        targets = set().union(*todo)
        path = astar(grid, tree, targets, net, **kw)
        if path is None:
            return None
        paths.append(path)
        tree |= set(path)
        hit = path[-1]
        for grp in todo:
            if hit in grp:
                tree |= grp
                todo.remove(grp)
                break
        for node in path:          # reserve the wire for this net
            grid.owner[node] = net
    return paths


def reserve_wide(grid, paths, net, width):
    """Block neighbours of a wide wire for other nets."""
    extra = math.ceil(round((width / 2 + R.M1_S + PAD / 2) / grid.p, 6)) - 1
    if extra <= 0:
        return
    for path in paths:
        for L, i, j in path:
            for di in range(-extra, extra + 1):
                for dj in range(-extra, extra + 1):
                    node = (L, i + di, j + dj)
                    if grid.inside(i + di, j + dj) and grid.owner.get(node) is None:
                        grid.owner[node] = "#"


def draw_paths(dw, grid, paths, net, width=WIRE):
    """Turn grid paths into rectangles (wires, via1 cuts and pads)."""
    from .geom import via
    for path in paths:
        # split into runs on one layer; a layer change is a via
        run = [path[0]]
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:                    # via between a and b
                _draw_run(dw, grid, run, net, width)
                x, y = grid.xy(a[1], a[2])
                via(dw, "via", x, y, net)       # cut + 0.32 pads both layers
                run = [b]
            else:
                run.append(b)
        _draw_run(dw, grid, run, net, width)


def _draw_run(dw, grid, run, net, width):
    """Draw straight segments of a single-layer run (ends extended by w/2)."""
    layer = LAYERS[run[0][0]]
    hw = width / 2
    if len(run) == 1:
        x, y = grid.xy(run[0][1], run[0][2])
        dw.rect(layer, x - PAD / 2, y - PAD / 2, x + PAD / 2, y + PAD / 2, net)
        return
    seg = [run[0]]
    for n in run[1:]:
        if len(seg) >= 2 and _direction(seg[-2], seg[-1]) != _direction(seg[-1], n):
            _segment(dw, grid, seg[0], seg[-1], layer, hw, net)
            seg = [seg[-1]]
        seg.append(n)
    _segment(dw, grid, seg[0], seg[-1], layer, hw, net)


def _direction(a, b):
    return (b[1] - a[1], b[2] - a[2])


def _segment(dw, grid, a, b, layer, hw, net):
    xa, ya = grid.xy(a[1], a[2])
    xb, yb = grid.xy(b[1], b[2])
    dw.rect(layer, min(xa, xb) - hw, min(ya, yb) - hw,
            max(xa, xb) + hw, max(ya, yb) + hw, net)


def route_all(dw, nets, box, order=None, widths=None, tries=4, keepouts=(), **kw):
    """Route several nets on the Drawing `dw`.

    nets : {net: [group, ...]}, each group a list of (layer, x, y) pins
    box  : routing area (x0, y0, x1, y1)
    keepouts: boxes where no wire may go (e.g. over the transistors)
    If a net fails, it is moved to the front and everything is rerouted
    (simple rip-up and reroute), up to `tries` times.
    Returns dict(routed=[...], failed=[...], wirelength=um, vias=n).
    """
    widths = widths or {}
    order = list(order or sorted(nets, key=lambda n: -len(nets[n])))
    for attempt in range(tries):
        grid = Grid(box)
        grid.block_shapes(dw.shapes)
        for k in keepouts:
            grid.block_box(k)
        groups = {}
        for net, grps in nets.items():
            groups[net] = [[grid.open_pin(l, x, y, net) for l, x, y in g] for g in grps]
        result, failed = {}, []
        for net in order:
            paths = route_net(grid, net, groups[net], **kw)
            if paths is None:
                failed.append(net)
                continue
            result[net] = paths
            reserve_wide(grid, paths, net, widths.get(net, WIRE))
        if not failed:
            break
        order = failed + [n for n in order if n not in failed]
    for net, paths in result.items():
        draw_paths(dw, grid, paths, net, widths.get(net, WIRE))
    wl = sum(len(p) - 1 for ps in result.values() for p in ps) * TRACK
    nvia = sum(1 for ps in result.values() for p in ps
               for a, b in zip(p, p[1:]) if a[0] != b[0])
    return dict(routed=sorted(result), failed=failed, wirelength=round(wl, 2),
                vias=nvia, attempts=attempt + 1, grid=grid, paths=result)

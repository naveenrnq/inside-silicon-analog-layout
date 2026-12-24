"""Placement for analog layout.

1. Matched-device patterns for one row of fingers
   interdigitate()        A B A B ...   (cancels linear gradients in 1D)
   common_centroid()      A B B A ...   (same centroid for every device)
   common_centroid_2d()   A B / B A     (cross-coupled quad, 2 rows)
   add_dummies()          D ... D       (same surroundings for end fingers)

2. orient_fingers(): choose source/drain orientation of every finger so
   that neighbours share one diffusion column (fewer diffusion breaks,
   less area and less junction capacitance). Solved exactly by dynamic
   programming.

3. anneal(): a small simulated-annealing block placer with half-perimeter
   wirelength (HPWL) cost, an overlap penalty and a symmetry constraint.
   Fixed random seed, so the result is the same on every run.
"""
import math
import random

from .mosfet import Finger

DUMMY = "DUMMY"


# ---- 1. patterns ------------------------------------------------------
def interdigitate(counts):
    """Spread units of each device as evenly as possible.

    counts {"A": 2, "B": 2, "C": 4} -> e.g. ['C','A','C','B','C','A','C','B']
    Each device's units are placed at the positions that best follow its
    ideal spacing (largest-remainder method, deterministic order).
    """
    total = sum(counts.values())
    seq, placed = [], {k: 0 for k in counts}
    for i in range(total):
        # the device most "behind" its ideal share goes next
        best = max(counts, key=lambda k: ((i + 1) * counts[k] / total - placed[k],
                                          counts[k], -sorted(counts).index(k)))
        seq.append(best)
        placed[best] += 1
    return seq


def common_centroid(counts):
    """1D common centroid: first half interdigitated, second half mirrored.

    {"A": 2, "B": 2} -> A B B A. Every count must be even so both halves
    hold the same number of units of each device.
    """
    for k, v in counts.items():
        if v % 2:
            raise ValueError(f"common_centroid needs an even count for {k}")
    half = interdigitate({k: v // 2 for k, v in counts.items()})
    return half + half[::-1]


def common_centroid_2d(counts):
    """Two rows: row 0 = common_centroid, row 1 = the same with A<->B swapped.

    For a pair with 2 units each this is the cross-coupled quad
        A B B A
        B A A B
    which cancels gradients in x and in y.
    """
    row0 = common_centroid(counts)
    names = sorted(counts)
    swap = {names[0]: names[-1], names[-1]: names[0]}
    row1 = [swap.get(x, x) for x in row0]
    return [row0, row1]


def add_dummies(seq, n=1):
    """n dummy fingers at each end of a row."""
    return [DUMMY] * n + list(seq) + [DUMMY] * n


def expand_units(seq, fingers_per_unit=2):
    """Turn units into fingers (A B -> A A B B for 2 fingers per unit)."""
    return [x for x in seq for _ in range(fingers_per_unit)]


def centroid(seq, name):
    """Mean position of a device in a row (dummy-aware, 0-based)."""
    pos = [i for i, x in enumerate(seq) if x == name]
    return sum(pos) / len(pos)


# ---- 2. finger orientation -------------------------------------------
def orient_fingers(seq, devices, dummy_gate, dummy=DUMMY):
    """Build Finger objects for a sequence of device names.

    devices: {name: (gate, source, drain)}. Each real finger can be
    (source, drain) or (drain, source) from left to right. We pick the
    orientations with the fewest diffusion breaks (dynamic programming
    over the row). Dummy fingers copy the net of their neighbour on both
    sides, and their gate goes to `dummy_gate` (the body net), so a dummy
    can never conduct.
    """
    real = [i for i, x in enumerate(seq) if x != dummy]
    opts = []
    for i in real:
        g, s, d = devices[seq[i]]
        opts.append([(s, d), (d, s)])
    # DP: cost[k][o] = fewest breaks up to real finger k with orientation o
    INF = 10 ** 9
    cost = [[0, 0]] + [[INF, INF] for _ in real[1:]]
    back = [[None, None] for _ in real]
    for k in range(1, len(real)):
        for o in (0, 1):
            for po in (0, 1):
                # shared column only if the nets agree (a dummy in between
                # copies the left net, so the same test holds)
                brk = 0 if opts[k - 1][po][1] == opts[k][o][0] else 1
                c = cost[k - 1][po] + brk
                if c < cost[k][o]:
                    cost[k][o], back[k][o] = c, po
    o = 0 if cost[-1][0] <= cost[-1][1] else 1
    choice = [0] * len(real)
    for k in range(len(real) - 1, -1, -1):
        choice[k] = o
        o = back[k][o] if back[k][o] is not None else 0
    lr = {i: opts[k][choice[k]] for k, i in enumerate(real)}

    fingers = []
    for i, name in enumerate(seq):
        if name != dummy:
            g = devices[name][0]
            fingers.append(Finger(name, g, *lr[i]))
            continue
        # dummy: take the net of the nearest real neighbour on the left,
        # or on the right for dummies at the left end of the row
        left = [j for j in real if j < i]
        right = [j for j in real if j > i]
        net = lr[left[-1]][1] if left else lr[right[0]][0]
        fingers.append(Finger(DUMMY, dummy_gate, net, net))
    return fingers


def count_breaks(fingers):
    return sum(1 for a, b in zip(fingers, fingers[1:]) if a.right != b.left)


# ---- 3. simulated annealing block placer --------------------------------
def hpwl(pos, blocks, nets):
    """Half-perimeter wirelength. nets: {net: [(block, (px, py)), ...]}."""
    total = 0.0
    for pins in nets.values():
        xs = [pos[b][0] + p[0] for b, p in pins]
        ys = [pos[b][1] + p[1] for b, p in pins]
        total += (max(xs) - min(xs)) + (max(ys) - min(ys))
    return total


def _overlap(pos, blocks, gap):
    """Total overlap area between blocks, each grown by gap/2."""
    names = list(blocks)
    area = 0.0
    for i, a in enumerate(names):
        ax, ay = pos[a]
        aw, ah = blocks[a]
        for b in names[i + 1:]:
            bx, by = pos[b]
            bw, bh = blocks[b]
            ox = min(ax + aw + gap, bx + bw + gap) - max(ax, bx)
            oy = min(ay + ah + gap, by + bh + gap) - max(ay, by)
            if ox > 0 and oy > 0:
                area += ox * oy
    return area


def _symmetry(pos, blocks, pairs, selfsym, axis):
    """How far blocks are from mirror symmetry about x = axis."""
    err = 0.0
    for a, b in pairs:
        ca = pos[a][0] + blocks[a][0] / 2
        cb = pos[b][0] + blocks[b][0] / 2
        err += abs((ca + cb) / 2 - axis) + abs(pos[a][1] - pos[b][1])
    for a in selfsym:
        err += abs(pos[a][0] + blocks[a][0] / 2 - axis)
    return err


def _compact_y(pos, blocks, gap):
    """Keep the vertical order but close up the gaps (no overlaps)."""
    out, y = {}, 0.0
    for n in sorted(pos, key=lambda k: pos[k][1]):
        out[n] = (pos[n][0], y)
        y += blocks[n][1] + gap
    return out


def anneal(blocks, nets, pairs=(), selfsym=(), axis=0.0, gap=1.0,
           seed=1, steps=20000, t0=10.0, w_overlap=50.0, w_sym=50.0,
           init=None, move_x=True):
    """Simulated annealing placement.

    blocks : {name: (width, height)}
    nets   : {net: [(block, (pin x, pin y relative to block origin)), ...]}
    pairs  : symmetric pairs mirrored about x = axis
    selfsym: blocks centred on the axis
    move_x=False: blocks only move vertically and are re-stacked after
    every move (a 1D "stack order" search), as used for row floorplans.
    Returns (positions {name: (x, y)}, cost history list).
    """
    rng = random.Random(seed)
    names = sorted(blocks)
    if init is None:
        y = 0.0
        pos = {}
        for n in names:
            pos[n] = (axis - blocks[n][0] / 2, y)
            y += blocks[n][1] + gap
    else:
        pos = dict(init)
    if not move_x:
        pos = _compact_y(pos, blocks, gap)

    def cost(p):
        return (hpwl(p, blocks, nets) + w_overlap * _overlap(p, blocks, gap)
                + w_sym * _symmetry(p, blocks, pairs, selfsym, axis))

    cur = cost(pos)
    best, best_pos = cur, dict(pos)
    history = [cur]
    span = sum(h for _, h in blocks.values()) + gap * len(blocks)
    for step in range(steps):
        t = t0 * (1 - step / steps) + 1e-3
        new = dict(pos)
        if rng.random() < 0.3 and len(names) > 1:
            a, b = rng.sample(names, 2)            # swap two blocks (centres)
            (ax, ay), (bx, by) = pos[a], pos[b]
            (aw, ah), (bw, bh) = blocks[a], blocks[b]
            new[a] = (bx + (bw - aw) / 2, by + (bh - ah) / 2)
            new[b] = (ax + (aw - bw) / 2, ay + (ah - bh) / 2)
        else:
            n = rng.choice(names)                  # shift one block
            dx = rng.uniform(-1, 1) * span * 0.2 * t / t0 if move_x else 0.0
            dy = rng.uniform(-1, 1) * span * 0.2 * t / t0
            new[n] = (pos[n][0] + dx, pos[n][1] + dy)
        if not move_x:
            new = _compact_y(new, blocks, gap)
        c = cost(new)
        if c < cur or rng.random() < math.exp((cur - c) / t):
            pos, cur = new, c
            if c < best:
                best, best_pos = c, dict(new)
        if step % 500 == 0:
            history.append(cur)
    return best_pos, history

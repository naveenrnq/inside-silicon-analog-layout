"""A small CDL / SPICE netlist reader for analog layout.

Understands:
  * comments: lines starting with '*', and inline '$' or ';' comments
  * '+' continuation lines
  * .subckt NAME pin1 pin2 ... [param=value ...]  /  .ends
  * M lines:  M1 d g s b model W=.. L=.. [nf=..] [m=..]
  * X lines:  XM1 d g s b sky130_fd_pr__nfet_01v8 W=.. L=.. [nf=..] [m=..]
    (in SKY130 the MOSFETs are subcircuits, so X lines are the usual case)

The result is a Circuit: a list of Device objects plus a map from each
net to the (device, terminal) pairs on it. Two topology helpers find
current mirrors and differential pairs, which are the blocks that need
matched placement.
"""
import re
from dataclasses import dataclass, field

NFET = "sky130_fd_pr__nfet_01v8"
PFET = "sky130_fd_pr__pfet_01v8"
MOS_MODELS = {NFET: "nfet", PFET: "pfet"}
TERMS = ("d", "g", "s", "b")


@dataclass
class Device:
    name: str
    kind: str            # "nfet" or "pfet"
    model: str
    d: str
    g: str
    s: str
    b: str
    w: float             # total width in um (sum over fingers)
    l: float
    nf: int = 1
    m: int = 1

    @property
    def w_finger(self):
        return self.w / self.nf

    def nets(self):
        return {"d": self.d, "g": self.g, "s": self.s, "b": self.b}


@dataclass
class Circuit:
    name: str
    pins: list
    devices: list = field(default_factory=list)

    def nets(self):
        """net name -> list of (device name, terminal)."""
        out = {}
        for dev in self.devices:
            for t, n in dev.nets().items():
                out.setdefault(n, []).append((dev.name, t))
        return out

    def device(self, name):
        return next(d for d in self.devices if d.name == name)


# ---- reading -------------------------------------------------------
def _logical_lines(text):
    """Join '+' continuations and drop comments and blank lines."""
    lines = []
    for raw in text.splitlines():
        line = re.split(r"\s[$;]", raw, maxsplit=1)[0].rstrip()
        s = line.strip()
        if not s or s.startswith("*"):
            continue
        if s.startswith("+") and lines:
            lines[-1] += " " + s[1:].strip()
        else:
            lines.append(s)
    return lines


def _value(s):
    """Parse a SPICE number with an optional suffix (u, n, m, k ...)."""
    s = s.strip().lower()
    scale = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3,
             "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
    m = re.match(r"^([-+]?[0-9.]+(?:e[-+]?\d+)?)([a-z]*)$", s)
    if not m:
        raise ValueError(f"cannot read number '{s}'")
    num, suf = float(m.group(1)), m.group(2)
    for k in ("meg", "t", "g", "k", "m", "u", "n", "p", "f"):
        if suf.startswith(k):
            return num * scale[k]
    return num


def _params(tokens):
    """Split tokens into positional words and key=value parameters."""
    words, params = [], {}
    joined = " ".join(tokens)
    joined = re.sub(r"\s*=\s*", "=", joined)   # allow "W = 1"
    for tok in joined.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            params[k.lower()] = v
        else:
            words.append(tok)
    return words, params


def _um(v):
    """W and L in sky130 netlists are written in um ("W=2") or meters ("2u")."""
    x = _value(v)
    return x * 1e6 if x < 1e-3 else x


def parse(text):
    """Parse netlist text. Returns {subckt name: Circuit}."""
    circuits, cur = {}, None
    for line in _logical_lines(text):
        low = line.lower()
        if low.startswith(".subckt"):
            words, _ = _params(line.split()[1:])
            cur = Circuit(words[0], words[1:])
            circuits[cur.name] = cur
        elif low.startswith(".ends"):
            cur = None
        elif low.startswith(".") or cur is None:
            continue   # other dot cards, or lines outside any subckt
        elif low[0] in "mx":
            words, p = _params(line.split())
            name, nodes = words[0], words[1:]
            model = nodes[-1]
            if model not in MOS_MODELS or len(nodes) < 5:
                continue   # not a MOSFET we know (resistor, subckt, ...)
            d, g, s, b = nodes[:4]
            cur.devices.append(Device(
                name=name, kind=MOS_MODELS[model], model=model,
                d=d, g=g, s=s, b=b,
                w=_um(p.get("w", "1")), l=_um(p.get("l", "0.15")),
                nf=int(float(p.get("nf", "1"))), m=int(float(p.get("m", "1")))))
    return circuits


def read(path):
    with open(path) as f:
        return parse(f.read())


# ---- writing -------------------------------------------------------
def write_cdl(circuit, path=None, split_fingers=False):
    """Write a Circuit back as CDL/SPICE (X lines).

    split_fingers=False: W = total width with nf (for LVS).
    split_fingers=True : W = width per finger and m = nf (for simulation).
      Reason: in the SKY130 ngspice models "W=8 nf=4" is not the same as
      four W=2 transistors (the model bin is chosen from the total W),
      while the layout really contains four W=2 fingers.
    """
    out = [f".subckt {circuit.name} " + " ".join(circuit.pins)]
    for d in circuit.devices:
        if split_fingers:
            w, extra = d.w_finger, f" m={d.nf * d.m}" if d.nf * d.m > 1 else ""
        else:
            w = d.w
            extra = f" nf={d.nf}" if d.nf > 1 else ""
            extra += f" m={d.m}" if d.m > 1 else ""
        out.append(f"X{d.name.lstrip('Xx')} {d.d} {d.g} {d.s} {d.b} {d.model} "
                   f"W={w:g} L={d.l:g}{extra}")
    out.append(".ends")
    text = "\n".join(out) + "\n"
    if path:
        with open(path, "w") as f:
            f.write(text)
    return text


# ---- topology helpers ----------------------------------------------
def find_current_mirrors(circuit):
    """Groups of same-type devices with a common gate and common source,
    where at least one device is diode connected (gate == drain).

    Returns a list of dicts: {"ref": diode device, "outs": [devices]}.
    """
    groups = {}
    for d in circuit.devices:
        groups.setdefault((d.kind, d.g, d.s), []).append(d)
    mirrors = []
    for (kind, g, s), devs in groups.items():
        diodes = [d for d in devs if d.d == d.g]
        if diodes and len(devs) >= 2:
            ref = diodes[0]
            mirrors.append({"ref": ref.name, "outs": [d.name for d in devs if d is not ref],
                            "gate": g, "source": s, "kind": kind})
    return mirrors


def find_diff_pairs(circuit):
    """Pairs of same-type, same-size devices sharing a source net, with
    different gates and different drains (the classic input pair)."""
    pairs = []
    devs = circuit.devices
    for i, a in enumerate(devs):
        for b in devs[i + 1:]:
            if (a.kind == b.kind and a.s == b.s and a.g != b.g and a.d != b.d
                    and abs(a.w - b.w) < 1e-9 and abs(a.l - b.l) < 1e-9
                    and a.d != a.g and b.d != b.g):
                pairs.append({"a": a.name, "b": b.name, "source": a.s, "kind": a.kind})
    return pairs


def summary(circuit):
    """Readable text summary used in the videos."""
    lines = [f"subckt {circuit.name}  pins: {' '.join(circuit.pins)}"]
    for d in circuit.devices:
        lines.append(f"  {d.name:6s} {d.kind}  d={d.d} g={d.g} s={d.s} b={d.b}"
                     f"  W={d.w:g} L={d.l:g} nf={d.nf}")
    for m in find_current_mirrors(circuit):
        lines.append(f"  mirror : ref {m['ref']} -> {', '.join(m['outs'])} (gate {m['gate']})")
    for p in find_diff_pairs(circuit):
        lines.append(f"  diffpair: {p['a']} / {p['b']} (source {p['source']})")
    return "\n".join(lines)

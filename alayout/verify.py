"""Python wrappers around the open-source sign-off tools.

  Magic   : DRC, extraction for LVS, extraction with parasitics (PEX)
  netgen  : LVS (layout netlist vs schematic CDL/SPICE)
  ngspice : simulation with the SKY130 device models

Each function writes a small Tcl or SPICE script into a work folder,
runs the tool headless with subprocess, and parses the text output.
"""
import os
import re
import subprocess
import time

PDK_ROOT = os.environ.get("PDK_ROOT", "/home/user/pdk/sky")
PDK = os.path.join(PDK_ROOT, "sky130A")
MAGICRC = os.path.join(PDK, "libs.tech/magic/sky130A.magicrc")
NETGEN_SETUP = os.path.join(PDK, "libs.tech/netgen/sky130A_setup.tcl")
SPICE_LIB = os.path.join(PDK, "libs.tech/ngspice/sky130.lib.spice")

# Tool binaries. The sky130A.tech of current open_pdks needs Magic >= 8.3.411
# (Ubuntu 24.04 ships 8.3.105), so we prefer a source build in /home/user/opt/bin (override with NV_TOOLS).
_OPT = os.environ.get("NV_TOOLS", "/home/user/opt/bin")
MAGIC = os.environ.get("MAGIC", os.path.join(_OPT, "magic")
                       if os.path.exists(os.path.join(_OPT, "magic")) else "magic")
NETGEN = os.environ.get("NETGEN", os.path.join(_OPT, "netgen")
                        if os.path.exists(os.path.join(_OPT, "netgen")) else "netgen")
NGSPICE = os.environ.get("NGSPICE", "ngspice")


def _run(cmd, cwd, script_name=None, timeout=900):
    """Run a command, return (stdout+stderr text, seconds)."""
    env = dict(os.environ, PDK_ROOT=PDK_ROOT)
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                       text=True, timeout=timeout)
    out = p.stdout + p.stderr
    if script_name:
        with open(os.path.join(cwd, script_name + ".log"), "w") as f:
            f.write(out)
    return out, time.time() - t0


def _magic(tcl, workdir, name):
    """Write a Tcl script and run Magic without graphics."""
    os.makedirs(workdir, exist_ok=True)
    path = os.path.join(workdir, name + ".tcl")
    with open(path, "w") as f:
        f.write(tcl + "\nquit -noprompt\n")
    return _run([MAGIC, "-dnull", "-noconsole", "-rcfile", MAGICRC, path],
                workdir, name)


# ---- DRC -----------------------------------------------------------
def magic_drc(gds, cell, workdir):
    """Run full Magic DRC on one cell of a GDS file.

    Returns dict(count=int, errors=[(rule text, n boxes, first box um)]).
    """
    tcl = f"""
gds read {os.path.abspath(gds)}
load {cell}
select top cell
drc style drc(full)
drc check
drc catchup
set n [drc list count total]
puts "NV_DRC_COUNT $n"
foreach {{msg boxes}} [drc listall why] {{
    set b [lindex $boxes 0]
    puts "NV_DRC_ERR [llength $boxes] | $msg | $b"
}}
"""
    out, sec = _magic(tcl, workdir, cell + "_drc")
    m = re.search(r"NV_DRC_COUNT\s+(\d+)", out)
    if not m:
        raise RuntimeError("Magic DRC did not finish:\n" + out[-2000:])
    errors = []
    for line in out.splitlines():
        if line.startswith("NV_DRC_ERR"):
            n, msg, box = [s.strip() for s in line[10:].split("|")]
            # boxes come back in Magic internal units (here 0.005 um)
            vals = [float(v) * 0.005 for v in box.split()] if box else []
            errors.append((msg, int(n), vals))
    count = int(m.group(1))
    return dict(count=count, errors=errors, seconds=round(sec, 2))


# ---- extraction ----------------------------------------------------
def magic_extract(gds, cell, workdir, pex=False):
    """Extract a SPICE netlist from the layout.

    pex=False: devices and connectivity only (for LVS).
    pex=True : also parasitic capacitances to substrate and between
               nets (cthresh 0 keeps every capacitor).
    Returns the path of the .spice file.
    """
    suffix = "_pex" if pex else "_lvs"
    out_sp = os.path.join(os.path.abspath(workdir), cell + suffix + ".spice")
    if pex:
        opts = "ext2spice lvs\next2spice cthresh 0"
    else:
        opts = "ext2spice lvs"
    tcl = f"""
gds read {os.path.abspath(gds)}
load {cell}
select top cell
extract path {os.path.abspath(workdir)}
extract all
{opts}
ext2spice -p {os.path.abspath(workdir)} -o {out_sp}
"""
    out, _ = _magic(tcl, workdir, cell + suffix)
    if not os.path.exists(out_sp):
        raise RuntimeError("Magic extraction failed:\n" + out[-2000:])
    return out_sp


# ---- LVS -----------------------------------------------------------
def netgen_lvs(layout_spice, layout_cell, ref_netlist, ref_cell, workdir):
    """Compare layout and reference with netgen and the sky130 setup.

    netgen picks the reader from the file extension, so a .cdl reference
    is copied to <name>.cdl.spice first (CDL is SPICE syntax here).
    Returns dict(match=bool, property_errors=bool, summary=str, report=path).
    """
    os.makedirs(workdir, exist_ok=True)
    ref = os.path.abspath(ref_netlist)
    if not ref.endswith((".spice", ".sp", ".cir")):
        dst = os.path.join(os.path.abspath(workdir), os.path.basename(ref) + ".spice")
        with open(ref) as fi, open(dst, "w") as fo:
            fo.write(fi.read())
        ref = dst
    report = os.path.join(os.path.abspath(workdir), layout_cell + "_lvs.rpt")
    cmd = [NETGEN, "-batch", "lvs",
           f"{os.path.abspath(layout_spice)} {layout_cell}",
           f"{ref} {ref_cell}", NETGEN_SETUP, report]
    out, sec = _run(cmd, workdir, layout_cell + "_netgen")
    text = open(report).read() if os.path.exists(report) else ""
    unique = "Final result: Circuits match uniquely." in text
    prop_err = "Property errors were found" in text
    match = unique and not prop_err and "do not match" not in text
    keep = [ln.strip() for ln in text.splitlines()
            if re.search(r"Final result|Circuits match|do not match|Property errors"
                         r"|^Number of (devices|nets)|Cell pin lists", ln)]
    return dict(match=match, property_errors=prop_err, summary="\n".join(keep),
                report=report, seconds=round(sec, 2))


# ---- ngspice -------------------------------------------------------
def ngspice(deck_text, workdir, name):
    """Run ngspice in batch mode on a deck. Returns stdout text.

    Inside the deck use {LIB} where the sky130 model library goes.
    Lines printed with 'echo NV <name> <value>' are easy to parse.
    """
    os.makedirs(workdir, exist_ok=True)
    path = os.path.join(workdir, name + ".spice")
    with open(path, "w") as f:
        f.write(deck_text.replace("{LIB}", SPICE_LIB))
    out, sec = _run([NGSPICE, "-b", path], workdir, name, timeout=1800)
    return out


def parse_nv(out):
    """Collect 'NV key value' lines (and ngspice 'key = value' meas)."""
    vals = {}
    for line in out.splitlines():
        m = re.match(r"\s*NV\s+(\S+)\s+(\S+)", line)
        if m:
            vals[m.group(1)] = _num(m.group(2))
        m = re.match(r"\s*(\w+)\s*=\s*([-+0-9.eE]+)", line)
        if m and m.group(1).startswith("nv_"):
            vals[m.group(1)] = _num(m.group(2))
    return vals


def _num(s):
    try:
        return float(s)
    except ValueError:
        return s

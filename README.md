# alayout: analog layout automation in Python on the open SkyWater SKY130 PDK

Demo code for a tutorial series: from a CDL/SPICE netlist to a DRC clean,
LVS clean, parasitic-extracted analog layout, using only open tools
(gdstk, Magic, netgen, ngspice) and the open SKY130 PDK.

License: Apache License 2.0 (see LICENSE and NOTICE).

Nothing here uses a proprietary PDK, foundry rule deck or confidential
netlist. Every design rule number comes from the public SKY130 periphery
rules and is checked by Magic DRC on every flow run.

## What is where

```
alayout/              the Python package
  layers.py           SKY130 GDS layer/datatype map (+ label and pin datatypes)
  rules.py            the design rules used, one named constant per rule (poly.8, licon.5a, li.1 ...)
  geom.py             Drawing class on top of gdstk: rect, cut arrays, vias, via stacks li1->met3, pins
  mosfet.py           multi-finger nfet_01v8 / pfet_01v8 rows: contacts, li1/met1 straps,
                      gate contacts, implants, nwell, dummies, guard ring, pins on a routing grid
  netlist.py          CDL/SPICE reader (.subckt, M and X lines, + continuation, comments),
                      writer, current mirror and differential pair finders
  place.py            interdigitated / common-centroid (1D, 2D) patterns, dummies, finger
                      orientation by dynamic programming, simulated annealing placer (HPWL + symmetry)
  route.py            A* maze router on met1 (horizontal) + met2 (vertical) with via1, obstacle
                      blocking, rip-up and retry, wire width from current (EM assumption)
  verify.py           Magic DRC, Magic extraction (LVS and PEX), netgen LVS, ngspice wrappers
  blocks.py           glue for the flows: place rows, ports, route, LVS reference with dummies, sign-off
  power.py            IR drop / EM helpers, sheet resistances read from the PDK tech file
  render.py           GDS -> PNG with matplotlib, optional layer-by-layer pictures
flows/
  01_single_nfet.py   02_current_mirror.py   03_diff_pair.py
  04_ota5t.py         05_pex_sim.py          06_ir_em.py      run_all.py
  mirror3.cdl  diffpair.cdl  ota5t.cdl     input netlists
  common.py           shared helpers for the flow scripts
  out/<flow>/         everything a flow writes (GDS, PNG, netlists, reports, results.json)
tests/
  test_units.py       fast tests, no EDA tools needed
  test_flows.py       runs every flow, asserts DRC = 0 and LVS match, plus negative tests
```

Run one flow: `cd flows && python 04_ota5t.py`. Run all: `python flows/run_all.py`.
Tests: `python -m pytest -v tests`.

## Results (actual numbers from the last run, 2026-12-24)

Tools: Magic 8.3.520, netgen 1.5.295 (both built from source, see install),
ngspice-42, open_pdks sky130A 1.0.493-0-g0fe599b, Python 3 with gdstk 1.0.3.
DRC is Magic `drc(full)`; LVS is netgen with `sky130A_setup.tcl`.

| Flow | What it shows | Magic DRC | netgen LVS | Run time |
|---|---|---|---|---|
| 01 single nfet | nfet_01v8, W = 1 um x 4 fingers, L = 0.15 um, guard ring, pins; 4.64 x 3.33 um | 0 errors | match (1 device, 4 nets) | 4.8 s |
| 02 current mirror | 1:1:2 NMOS mirror from `mirror3.cdl`, mirror found by topology, interdigitated `C C A A B B C C` + dummies, 0 diffusion breaks, maze routed (20.5 um wire, 8 vias) | 0 errors | match (4 devices after parallel merge, 4 nets) | 1.9 s |
| 03 diff pair 1D | common centroid `A A B B B B A A` + dummies, centroids A = B = 4.50 | 0 errors | match | 3.5 s (both) |
| 03 diff pair 2D | cross-coupled quad, two rows `A B B A` / `B A A B` | 0 errors | match | (incl. above) |
| 04 5T OTA | `ota5t.cdl`: diff pair, PMOS mirror load, NMOS tail, NMOS bias diode; 3 matched rows (common centroid / interdigitated, dummies, guard rings), annealing floorplan (HPWL 42.2 -> 26.9 um), all 8 nets maze routed (85.3 um, 19 vias), 15.44 x 21.01 um | 0 errors | match (9 device groups incl. dummies, 8 nets) | 10.9 s |
| 05 PEX + ngspice | Magic extraction with all parasitic capacitors (27 caps, 47.2 fF total), same testbench pre and post layout | n/a | n/a | 15.3 s |
| 06 IR / EM | sheet and via resistances read from the PDK, rail width for IR and EM, what-if table, plot | n/a | n/a | 0.7 s |

Flow 05 numbers (tt corner, 27 C, VDD 1.8 V, IBIAS 10 uA, CL 200 fF, inputs at 0.9 V):

| metric | pre-layout | post-layout | change |
|---|---|---|---|
| DC open-loop gain | 37.53 dB | 37.53 dB | 0.0 % |
| -3 dB frequency | 1.720 MHz | 1.626 MHz | -5.5 % |
| unity-gain bandwidth | 126.4 MHz | 118.5 MHz | -6.3 % |
| phase margin | 79.5 deg | 77.1 deg | -3.0 % |
| 10-90 % rise, unity-gain buffer, 0.7 -> 1.1 V step | 4.23 ns | 4.29 ns | +1.5 % |
| supply current | 28.05 uA | 28.05 uA | 0.0 % |
| output DC level | 0.748 V | 0.748 V | 0.0 % |

The post-layout netlist also carries the source/drain areas (ad, as, pd, ps)
of every finger and the dummy transistors, so the difference is junction plus
wiring capacitance. The PEX here is capacitance only (no wire resistance).

Flow 06 (sheet resistance from `sky130A.tech`: li1 12.8, met1 0.125, met2 0.125,
met3 0.047 ohm/sq; mcon 9.3, via 4.5, via2 3.41 ohm per cut): the OTA draws
28 uA, so a 20 um x 0.26 um met1 rail drops only 0.27 mV. For 1 mA over a
100 um rail and a 10 mV budget you need 1.25 um of met1/met2 or 0.50 um of met3;
for 10 mA, 12.5 um (met1/met2) or 5.0 um (met3).

All 13 tests pass (`pytest -v tests`, about 42 s). The tests include negative
checks: a met1 spacing error must make Magic report m1.2, and a reference
netlist with the wrong width must make netgen report a mismatch.

## How the generators work (short version)

* Finger row (`mosfet.finger_row`): one or more diffusion islands with vertical
  gates. Each finger knows its gate net and its left/right diffusion nets, so a
  single transistor, a mirror and a common-centroid pair are just different
  finger lists. Gate nets get poly contact tracks above the diffusion (li1 bar +
  met1 bar), source/drain nets get met2 rails below, every S/D column is a
  li1 + met1 strap with via1 down to its rail. Track pitch 0.54 um = poly pad
  0.33 um (licon 0.17 + 2 x licon.8a 0.08) + poly.2 0.21 um.
* Guard ring: P+ tap ring (psdm) for NMOS, N+ tap ring (nsdm) in nwell for PMOS,
  licon + li1 all around (licon.16), met1 only on the bottom side so gate bars
  and rails can leave the row on the other sides.
* Dummies: one finger at each row end, gate on the body net, both diffusion sides
  on the neighbouring net, so they never conduct. Because they are real
  transistors in the layout, `Assembly.lvs_reference()` adds them to the LVS
  reference netlist (common practice; the original CDL is not changed).
* Router: every row pin lies on one global 0.54 um grid. A* searches met1
  (horizontal preferred) and met2 (vertical preferred) with a via cost. Grid
  points near any existing shape of another net are blocked (pad half size
  0.16 + spacing 0.14), the inside of each guard ring is a keep-out so no wire
  runs over the transistors, and a failed net is moved to the front and all nets
  are rerouted.

## Honest limitations

* Everything in flows 02, 03 and 04 is routed by the maze router; no hand-drawn
  straps were needed. It is a simple single-width, two-layer grid router (met1 +
  met2, wire 0.26 um); met3 is only used through `geom.via_stack` (DRC checked
  in the tests), not by the router.
* The EM current density (1 mA/um for met1/met2, 2 mA/um for met3, 0.2 mA per via)
  is a teaching ASSUMPTION, not SKY130 sign-off data. Sheet and via resistances
  are real PDK values.
* Magic `drc(full)` is the open rule deck shipped with the PDK. It is not a
  complete foundry sign-off (for example no density or antenna checks were run
  on these small cells).
* The annealing floorplanner works on whole rows; in flow 04 it chose the order
  NBIAS (top), NDP, PMIR (bottom) because that has the shortest wirelength.
* The routing pitch (0.54 um) is generous, so the cells are larger than a
  hand layout would be.
* SKY130 model note: in ngspice, `W=8 nf=4` does not give the same current as
  four `W=2` transistors (we measured 86 uA vs 147 uA at VGS = VDS = 0.9 V,
  L = 0.5 um), because the model bin follows the total W. The layout really has
  W = 2 um fingers, so the pre-layout simulation in flow 05 writes the
  schematic as `W=2 m=4` (`netlist.write_cdl(..., split_fingers=True)`); LVS uses
  the normal `W=8 nf=4` form.

## Install (Ubuntu 24.04)

1. System packages:
   ```
   sudo apt install build-essential git python3-venv ngspice \
        tcl-dev tk-dev libx11-dev libcairo2-dev m4 csh
   ```
   `sudo apt install magic netgen-lvs` gives Magic 8.3.105 and netgen 1.5.133.
   That Magic is too old for the current open_pdks tech file (it stops with
   "Magic version 8.3.411 is required by this techfile"), so build both from
   source (a few minutes each):
   ```
   git clone https://github.com/RTimothyEdwards/magic && cd magic
   git checkout 8.3.520
   ./configure && make -j4 && sudo make install
   cd .. && git clone https://github.com/RTimothyEdwards/netgen && cd netgen
   git checkout 1.5.295
   ./configure && make -j4 && sudo make install
   ```
   (For this demo machine they were installed without root under
   `/home/user/opt/bin`; set `NV_TOOLS=/path/to/bin`, or `MAGIC=`, `NETGEN=`,
   `NGSPICE=` to point `verify.py` at your binaries.)
2. The PDK through volare (open_pdks build of SKY130):
   ```
   python3 -m venv ~/nvenv && . ~/nvenv/bin/activate
   pip install volare
   volare enable --pdk sky130 0fe599b2afb6708d281543108caf8310912f54af
   export PDK_ROOT=~/.volare        # verify.py reads PDK_ROOT
   ```
   The version used here is sky130A 1.0.493-0-g0fe599b (that hash).
3. Python packages: `pip install -r requirements.txt`
4. Check: `python -m pytest -v tests`

## Viewing the layouts

`python -m alayout.render flows/out/04_ota5t/OTA5T.gds ota.png --layers` writes a
full picture and one picture per layer step. The GDS files also open in KLayout
(with the SKY130 layer properties from `$PDK_ROOT/sky130A/libs.tech/klayout`)
or in Magic (`magic -rcfile $PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc`,
then `gds read file.gds`).

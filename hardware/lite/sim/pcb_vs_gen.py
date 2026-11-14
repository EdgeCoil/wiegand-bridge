# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 parity: every pad's net on the committed board against netlist.py, so the copper the sim extracts belongs to
the circuit the generator describes. Pads the generator leaves unnamed must be unconnected on the board.
    python3 pcb_vs_gen.py ../wiegand-bridge-lite.kicad_pcb"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pcbnew
from netlist import PARTS
b = pcbnew.LoadBoard(sys.argv[1])
gen = {ref: pads for ref, fp, val, lcsc, pads in PARTS}
bad = 0; n = 0
fps = {fp.GetReference(): fp for fp in b.Footprints()}
for ref, pads in gen.items():
    if ref not in fps: print("MISSING on board:", ref); bad += 1; continue
    for p in fps[ref].Pads():
        n += 1
        want = pads.get(p.GetNumber(), "")
        got = p.GetNetname()
        if want != got and not (want == "" and (got == "" or got.startswith("unconnected"))):
            print(f"  {ref}.{p.GetNumber()}: board {got!r}, generator {want!r}"); bad += 1
for ref in fps:
    if ref not in gen: print("EXTRA on board:", ref); bad += 1
print(f"{n} pads on {len(gen)} parts: {bad} mismatches")
sys.exit(1 if bad else 0)

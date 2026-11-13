# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""JLCPCB placement, pad by pad (rev 3): every LCSC part placed as this board's CPL places it (fab.py's
ROT_FIX / ROT_FIX_LCSC, no offsets) on JLCPCB's own EasyEDA footprint, each pad checked against ours.
Uses the edgecoil-pcb toolkit's jlc_verify (needs it on PYTHONPATH, and network access to easyeda.com).

    PYTHONPATH=~/edgecoil/edgecoil-pcb python3 jlc_check.py      # exit 1 on a mismatch not in ACCEPT

Why: the AP63200 (C2071868) is drawn 270 degrees from our TSOT-26 land; at 0 its FB would have landed
on the BST pad, and verify.py's checks (DRC, polarity by our own footprints) cannot see that.
"""
import os
import sys

import pcbnew

import edgecoil_pcb.jlc_verify as V

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fab import ROT_FIX, ROT_FIX_LCSC  # noqa: E402
from netlist import PARTS  # noqa: E402

# Known and accepted (each with its reason). Anything else BAD fails.
ACCEPT = {
    "C19077539": "D2 SMAJ18CA, bidirectional (no polarity): JLCPCB's land is SMA L4.4, ours L4.3; the pads sit "
                 "0.40 mm apart, part centred (0.000). Carried from rev 2; for the auditor to judge",
    "C36411": "L1 inductor, non-polar: JLCPCB numbers its pads the other way round; pads within 0.15 mm",
}
fpkey = {lc: fp for _r, fp, _v, lc, _p in PARTS if lc}
V.jlc_place = lambda lcsc, x, y, r, fpname=None: (x, y, (r + ROT_FIX.get(fpkey.get(lcsc), 0) + ROT_FIX_LCSC.get(lcsc, 0)) % 360)
_fpid = pcbnew.FOOTPRINT.GetFPIDAsString
pcbnew.FOOTPRINT.GetFPIDAsString = lambda self: (lambda s: s if ":" in s else "lib:" + s)(_fpid(self))

if __name__ == "__main__":
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        V.main([os.path.join(HERE, "wiegand-bridge-lite.kicad_pcb")])
    bad = 0
    for line in buf.getvalue().splitlines():
        code = line.split()[1] if len(line.split()) > 1 else ""
        if line.startswith("BAD") and code in ACCEPT:
            line = "acc" + line[3:] + f"   [accepted: {ACCEPT[code]}]"
        elif line.startswith("BAD"):
            bad += 1
        print(line)
    print("JLC PLACEMENT OK" if not bad else f"{bad} PLACEMENT MISMATCH(ES)")
    sys.exit(1 if bad else 0)

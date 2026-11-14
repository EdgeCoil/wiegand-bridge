# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 s4: a train of Wi-Fi bursts (350 mA, 1 us edges, 50 % duty) for 4 ms at 0.5-50 kHz, looking for a repetition
rate that pumps the loop or the copper (a single step cannot show a resonance). Worst corners from s1: set-point lo /
caps lo / slow loop for the minimum, set-point hi / caps lo / slow loop for the maximum; USB 3.79 V and 16 V.
    python3 s4_train.py [--lumped]"""
import itertools, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import netlist, run, HERE
import s1_burst as s1

COPPER = "--lumped" not in sys.argv
OUT = os.path.join(HERE, "out", "s4" + ("" if COPPER else "_lumped")); os.makedirs(OUT, exist_ok=True)
STIM = """Vb iburst 0 PULSE(0 0.35 10m 1u 1u {ton} {per} {n})
Vbus ibus 0 0
.tran 0.5u 15m 0 0.5u
.control
run
meas tran vmin MIN v(Pp3V3_U1_2) from=10m to=15m
meas tran vmax MAX v(Pp3V3_U1_2) from=10m to=15m
meas tran vminu9 MIN v(Pp3V3_U9_8) from=10m to=15m
quit
.endc"""


def one(key):
    f, sup, side = key
    per = 1 / f; n = max(1, int(4e-3 / per))
    p = {}; [p.update(d) for d in (s1.SUP[sup], s1.SET["lo" if side == "min" else "hi"], s1.CAP["clo"], s1.LOOP["slow"])]
    tag = f"f{f:g}_{sup}_{side}"
    m, _ = run(os.path.join(OUT, tag + ".cir"), netlist(p, STIM.format(ton=f"{per/2-1e-6:g}", per=f"{per:g}", n=n), COPPER, tag))
    return key, m


if __name__ == "__main__":
    keys = list(itertools.product((500, 1e3, 2e3, 5e3, 10e3, 20e3, 50e3), ("usb379", "v16"), ("min", "max")))
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, keys))
    lo, hi = 9, 0
    for (f, sup, side), m in res:
        if "vmin" not in m: print(f, sup, side, "FAILED"); continue
        print(f"  {f/1e3:5.1f} kHz {sup:7} {side}: min {min(m['vmin'], m['vminu9']):.3f}  max {m['vmax']:.3f}")
        lo = min(lo, m["vmin"], m["vminu9"]); hi = max(hi, m["vmax"])
    print(f"{'COPPER' if COPPER else 'LUMPED'}: burst trains: min {lo:.3f} V (3.0), max {hi:.3f} V (3.6)")

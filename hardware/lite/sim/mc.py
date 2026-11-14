# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 Monte Carlo: 200 runs x 8 corners, on copper and lumped (same seeds, so the pairs differ only by copper).
burst: s1's stimulus. Corners: supply (USB 3.79 V guaranteed-worst, USB 4.75 V on 0.2 ohm, 8 V, 16 V) x step
       (350 mA in 1 us; 382 mA in 0.2 us, the WROOM-1's full 802.11b peak). Drawn per run, uniform within:
       VFB 792-808 mV (guaranteed), R91/R92 +-1 %, C47 +-10 %, C4/C5 x0.72-1.2 (20 % tolerance, temperature), C11
       x0.6-1.2 (its DC bias is ASSUMED), 100 nF x0.8-1.2, loop gp 14-22 A/V and wi 1.5-3e5 (the span of the fits that
       bracket the datasheet's figure 17), rsw 0.17-0.30 ohm, L1 6.8 uH +-20 %, module base 30-60 mA.
plug:  s3a's terminal hot-plug. Corners: 16 V x cable 0.3 / 1 / 3 / 10 m x USB present or not. Drawn: F1 0.15-1.0
       ohm, C1/C2 and C6 x0.8-1.2, D2 VBR 20.0-22.1 V, cable L and R +-30 %.
    python3 mc.py burst|plug [--lumped] [--n 200]"""
import os, random, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import netlist, run, HERE
import s1_burst, s3_plug

KIND = sys.argv[1]
COPPER = "--lumped" not in sys.argv
N = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 200
OUT = os.path.join(HERE, "out", f"mc_{KIND}" + ("" if COPPER else "_lumped")); os.makedirs(OUT, exist_ok=True)
U = random.uniform


def draw_burst(rng):
    return dict(vref=rng.uniform(0.792, 0.808), r91=47e3 * rng.uniform(0.99, 1.01), r92=15e3 * rng.uniform(0.99, 1.01),
                c47=470e-12 * rng.uniform(0.9, 1.1), cok=rng.uniform(0.72, 1.2), c11k=rng.uniform(0.6, 1.2),
                cbk=rng.uniform(0.8, 1.2), gp=rng.uniform(14, 22), wi=rng.uniform(1.5e5, 3e5), rsw=rng.uniform(0.17, 0.30),
                lind=6.8e-6 * rng.uniform(0.8, 1.2), ibase=rng.uniform(0.03, 0.06))


def draw_plug(rng):
    return dict(rf1=rng.uniform(0.15, 1.0), c12k=rng.uniform(0.8, 1.2), c6k=rng.uniform(0.8, 1.2), d2bv=rng.uniform(20.0, 22.1),
                lk=rng.uniform(0.7, 1.3), rk=rng.uniform(0.7, 1.3))


BURST_CORNERS = [(s, st) for s in ("usb379", "usb475", "v8", "v16") for st in ("350_1u", "382_0.2u")]
PLUG_CORNERS = [(c, u) for c in ("0.3", "1", "3", "10") for u in ("none", "usb")]


def one(job):
    ci, i = job
    rng = random.Random(1000 * ci + i)          # same draw on copper and lumped
    if KIND == "burst":
        sup, st = BURST_CORNERS[ci]
        p = dict(s1_burst.SUP[sup]); p.update(draw_burst(rng))
        ib, tr = (0.35, 1e-6) if st == "350_1u" else (0.382, 0.2e-6)
        t0 = 10e-3
        stim = s1_burst.STIM.format(t0=f"{t0:g}", t1=f"{t0+tr:g}", t2=f"{t0+2e-3:g}", t3=f"{t0+2e-3+tr:g}", ib=ib,
                                    t0m=f"{t0-0.5e-3:g}", t0m2=f"{t0-1e-3:g}")
        net = netlist(p, stim, COPPER, f"mc {ci} {i}")
    else:
        cab, usb = PLUG_CORNERS[ci]
        d = draw_plug(rng); L = float(cab)
        p = dict(vterm=16.0, tstep=1e-6, lcab=0.7e-6 * L * d["lk"], rs=0.05 + 0.1 * L * d["rk"], rf1=d["rf1"],
                 c12k=d["c12k"], c6k=d["c6k"], d2bv=d["d2bv"])
        if usb == "usb": p.update(vusb=5.0, rusb=0.1, lusb=0.5e-6)
        net = netlist(p, s3_plug.STIM.format(tend="0.4m"), COPPER, f"mc {ci} {i}")
        if usb == "usb": net = net.replace(f"Vu vu 0 PWL(0 0 {1e-6:g} 5)", "Vu vu 0 5")
    path = os.path.join(OUT, f"c{ci}_{i:03d}.cir")
    m, log = run(path, net)
    if m: os.remove(path); os.remove(path[:-4] + ".log")       # keep only failures
    return ci, i, m


if __name__ == "__main__":
    corners = BURST_CORNERS if KIND == "burst" else PLUG_CORNERS
    jobs = [(ci, i) for ci in range(len(corners)) for i in range(N)]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, jobs))
    import json
    json.dump([[ci, i, m] for ci, i, m in res], open(OUT + ".json", "w"))
    fails = [(ci, i) for ci, i, m in res if not m]
    print(f"MC {KIND} {'COPPER' if COPPER else 'LUMPED'}: {len(res)} runs, {len(fails)} failed {fails[:5]}")
    keys = ("vmin", "vminu9", "vmax", "vset") if KIND == "burst" else ("vin_pk", "vinf_pk", "vc1_pk", "vbus_pk", "it_pk")
    for ci, c in enumerate(corners):
        ms = [m for cj, i, m in res if cj == ci and m]
        print(f"  {' '.join(c):16}" + "".join(f"  {k} {min(x[k] for x in ms) if k in ('vmin','vminu9') else max(x[k] for x in ms):7.3f}" for k in keys))
    ms = [m for _, _, m in res if m]
    if KIND == "burst":
        lo = min(min(m["vmin"], m["vminu9"]) for m in ms); hi = max(m["vmax"] for m in ms)
        print(f"  WORST: min {lo:.3f} V (limit 3.0, {lo-3:+.3f}); max {hi:.3f} V (limit 3.6, {3.6-hi:+.3f})")
    else:
        print(f"  WORST: VIN {max(m['vin_pk'] for m in ms):.2f} V (35 V abs, 32 V op); +VIN_F {max(m['vinf_pk'] for m in ms):.2f} V; "
              f"I {max(m['it_pk'] for m in ms):.1f} A")

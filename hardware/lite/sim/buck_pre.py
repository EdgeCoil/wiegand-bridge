# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Lite rev 3, pre-layout: the AP63200 stage (U2, R91/R92 divider) on the averaged AP63203 model of
edgecoil-pcb/blocks/models.inc (copied here; same die, so the same current-mode loop, with FB on the
divider and vref = VFB). What it can show: start-up (overshoot, monotonic), the DC set-point over
VFB and resistor tolerance, and the dip under a Wi-Fi burst. What it cannot: the 500 kHz ripple,
PFM, or the feed-forward C47's effect (the loop is ASSUMED, as in the block: the 'slow' gp 4 / wi 2e5,
since the AP63200's crossover sits lower than the 1.1 MHz part's).

Loads (ESP32-C6-WROOM-1 datasheet, TX 802.11b at 20.5 dBm, ~350 mA peak; ASSUMED 360 mA): 60 mA
base (module RX/idle 40 mA + LEDs 3 x ~3 mA + buffers, supervisor, THVD1420 idle), plus a 300 mA
step in 1 us for 2 ms (a TX burst), plus the THVD1420 driving a 120 ohm terminated bus (~25 mA).
Supply: 4.4 V (USB 4.75 V less the SS34 at 0.35 V; the buck's guaranteed UVLO rising is 3.7 V max),
8, 12, 16 V behind 0.2 ohm (cable + fuse F1 + D1).

Limits: 3V3 3.0-3.6 V (ESP32-C6 VDD); start-up overshoot < 3.6 V.
    python3 buck_pre.py            # writes out/ and prints the table
"""
import itertools
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

NET = """* lite rev 3 buck, pre-layout ({tag})
.include {models}
Vs src 0 {vin}
Rs src vin 0.2
XC1 vin 0 MLCC c0=10u v0=40 m=1.75 k={cink} esr=5m vop={vin}
XC2 vin 0 MLCC c0=10u v0=40 m=1.75 k={cink} esr=5m vop={vin}
XU2 vin 3v3 fb 0 AP63203 vref={vref} gp=4 wi=2e5 ilim=2.5 tss=2m
R91 3v3 fb {r91}
R92 fb 0 {r92}
XC4 3v3 0 MLCC c0=2.02e-05 v0=5.0 m=1.75 k={cok} esr=4.7m vop=3.3
XC5 3v3 0 MLCC c0=2.02e-05 v0=5.0 m=1.75 k={cok} esr=4.7m vop=3.3
XC11 3v3 0 MLCC c0=22u v0=3.3 m=1.75 k={cok} esr=5m vop=3.3
Rbase 3v3 0 {rbase}
Iburst 3v3 0 PWL(0 0 8m 0 8.001m 0.3 10m 0.3 10.001m 0)
Ibus 3v3 0 PWL(0 0 11m 0 11.001m 0.025 13m 0.025 13.001m 0)
.tran 1u 14m 0 1u
.control
run
meas tran vmax_start MAX v(3v3) from=0 to=7m
meas tran vset AVG v(3v3) from=6m to=7.9m
meas tran vmin_burst MIN v(3v3) from=8m to=10.5m
meas tran vmax_release MAX v(3v3) from=10m to=11m
meas tran vmin_bus MIN v(3v3) from=11m to=13.5m
quit
.endc
.end
"""


def run(tag, **p):
    cir = os.path.join(OUT, tag + ".cir")
    open(cir, "w").write(NET.format(tag=tag, models=os.path.join(HERE, "models.inc"), **p))
    r = subprocess.run(["ngspice", "-b", cir], capture_output=True, text=True, timeout=600)
    open(os.path.join(OUT, tag + ".log"), "w").write(r.stdout + r.stderr)
    m = dict((k, float(v)) for k, v in re.findall(r"^(\w+)\s+=\s+([-\d.e+]+)", r.stdout, re.M))
    return m


rows = []
for vin, (vref, r91, r92), cink, cok in itertools.product(
        (4.4, 8.0, 12.0, 16.0),
        ((0.792, 46.53e3, 15.15e3), (0.800, 47e3, 15e3), (0.808, 47.47e3, 14.85e3)),
        (0.8, 1.1), (0.72, 1.2)):
    tag = f"v{vin:g}_r{vref*1000:.0f}_ci{cink}_co{cok}"
    m = run(tag, vin=vin, vref=vref, r91=r91, r92=r92, cink=cink, cok=cok, rbase=3.3 / 0.060)
    rows.append((tag, m))
    print(f"{tag:28} set {m.get('vset', float('nan')):.3f}  start max {m.get('vmax_start', float('nan')):.3f}  "
          f"burst min {m.get('vmin_burst', float('nan')):.3f}  release max {m.get('vmax_release', float('nan')):.3f}  "
          f"bus min {m.get('vmin_bus', float('nan')):.3f}")
lo = min(min(m["vmin_burst"], m["vmin_bus"]) for _, m in rows)
hi = max(max(m["vmax_start"], m["vmax_release"], m["vset"]) for _, m in rows)
print(f"\nworst: min {lo:.3f} V (limit 3.0, margin {lo-3.0:+.3f}); max {hi:.3f} V (limit 3.6, margin {3.6-hi:+.3f})")
print("PASS" if lo >= 3.0 and hi <= 3.6 else "FAIL")

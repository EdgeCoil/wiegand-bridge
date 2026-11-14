# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 s2: power-up and power-down, at the module (U1 pin 2) and EN.
Power-up from each supply (the terminal at 8 / 12 / 16 V through 10 m of cable, USB at 4.40 / 5.25 V), the module
held at 2 mA until EN rises (the chip in reset), 45 mA after, and an RF calibration burst (350 mA, 1 ms) 50 ms
after EN. Limits: +3V3 peak < 3.6 V; +3V3 >= 3.0 V when EN crosses the ESP32-C6's VIH (0.75 x VDD; the WROOM-1's
power-up rule is that EN rises after 3V3 is stable); EN released no sooner than 12 ms (TPS3808 td min) after
+3V3 passes the threshold. The calibration burst here has ~0.7 ms edges (a zero-time step through the copper's nH
gave unphysical spikes); s1 and s4 cover fast bursts.
Corners: td 12 / 28 ms, VIT 2.755 / 2.825 V, soft start 2 / 6 ms (the datasheet gives only 4 ms typ), set-point lo / hi.
    python3 s2_start.py [--lumped]"""
import itertools, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import netlist, run, HERE

COPPER = "--lumped" not in sys.argv
OUT = os.path.join(HERE, "out", "s2" + ("" if COPPER else "_lumped")); os.makedirs(OUT, exist_ok=True)
STIM = """* module current: 2 mA in reset, 45 mA running, 350 mA calibration burst 50 ms after EN rises (via a delay chain)
Xens en ens 0 SCHMITT vr=2.4 vf=0.8 w=0.01
Rd ens ensd 1k
Cd ensd 0 50u
* smooth edges (~0.7 ms): a zero-time current step through the copper's nH gave unphysical spikes
Bb iburst 0 V = -{ibase} + 0.002 + V(ens)*({ibase} - 0.002) + 0.35*0.25*(1+tanh((V(ensd)-0.632)/0.005))*(1-tanh((V(ensd)-0.75)/0.005))
Vbus ibus 0 0
.tran 2u {tend} 0 2u
.control
run
meas tran vpk MAX v(Pp3V3_U1_2)
meas tran t30 WHEN v(Pp3V3_U1_2)=3.0 RISE=1
meas tran tvit WHEN v(Pp3V3_U3_5)={vit} RISE=1
meas tran ten WHEN v(en)=2.4 RISE=1
meas tran ven0 FIND v(en) AT=1m
meas tran v_at_en FIND v(Pp3V3_U1_2) WHEN v(en)=2.4 RISE=1
meas tran vmin_after MIN v(Pp3V3_U1_2) from={tmin} to={tend}
quit
.endc"""
SUP = {"t8": dict(vterm=8.0, rs=0.2, lcab=7e-6), "t12": dict(vterm=12.0, rs=0.2, lcab=7e-6), "t16": dict(vterm=16.0, rs=0.2, lcab=7e-6),
       "u440": dict(vusb=4.40, d3="DSS34M"), "u525": dict(vusb=5.25, rusb=0.1, lusb=1e-6)}
TD = {"td12": dict(td=12e-3), "td28": dict(td=28e-3)}
VIT = {"vlo": dict(vit=2.755), "vhi": dict(vit=2.825)}
SS = {"ss2": dict(tss=2e-3), "ss6": dict(tss=6e-3)}
SET = {"lo": dict(vref=0.792, r91=46.53e3, r92=15.15e3), "hi": dict(vref=0.808, r91=47.47e3, r92=14.85e3)}


def one(key):
    p = {}; [p.update(d[k]) for d, k in zip((SUP, TD, VIT, SS, SET), key)]
    p["tstep"] = 100e-6
    stim = STIM.format(ibase=0.045, tend="0.13", tmin="0.02", vit=p["vit"])
    tag = "_".join(key)
    m, log = run(os.path.join(OUT, tag + ".cir"), netlist(p, stim, COPPER, tag))
    return key, m


if __name__ == "__main__":
    keys = list(itertools.product(SUP, TD, VIT, SS, SET))
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, keys))
    print(f"{'corner':26} {'peak':>6} {'t3.0':>7} {'tVIT':>7} {'tEN':>7} {'EN-VIT':>7} {'V@EN':>6} {'min':>6}")
    worst = dict(pk=0, ven=9, gap=9, mn=9)
    for k, m in res:
        if "ten" not in m: print("_".join(k), "FAILED", m); continue
        gap = m["ten"] - m["tvit"]
        print(f"{'_'.join(k):26} {m['vpk']:6.3f} {m['t30']*1e3:7.2f} {m['tvit']*1e3:7.2f} {m['ten']*1e3:7.2f} {gap*1e3:7.2f} {m['v_at_en']:6.3f} {m['vmin_after']:6.3f}")
        worst["pk"] = max(worst["pk"], m["vpk"]); worst["ven"] = min(worst["ven"], m["v_at_en"])
        worst["gap"] = min(worst["gap"], gap); worst["mn"] = min(worst["mn"], m["vmin_after"])
    print(f"\n{'COPPER' if COPPER else 'LUMPED'}: peak {worst['pk']:.3f} V (limit 3.6); +3V3 at EN release >= {worst['ven']:.3f} V (limit 3.0); "
          f"EN after threshold >= {worst['gap']*1e3:.1f} ms; min after start (incl. calibration burst) {worst['mn']:.3f} V (limit 3.0)")

# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 s1: +3V3 under a Wi-Fi burst, at the module's pin (limits 3.0-3.6 V, ESP32-C6-WROOM-1 VDD; 3.6 V is also its
absolute maximum) and at U9 (THVD1420 3.0-5.5 V) and U3's sense pin. Settled at 60 mA, then a 350 mA step in 1 us
held 2 ms at U1 pin 2 (the WROOM-1's 382 mA 802.11b peak from a modem-sleep base), released; then the RS-485 driver's
25 mA for 2 ms at U9. Also the start-up peak (light load, before the burst).
Fixed corners: supply x VFB/divider extreme x output-cap tolerance x loop (slow / nominal fit, cal_ap63200.py).
    python3 s1_burst.py [--lumped] [--quick]"""
import itertools, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import netlist, run, HERE

COPPER = "--lumped" not in sys.argv
OUT = os.path.join(HERE, "out", "s1" + ("" if COPPER else "_lumped")); os.makedirs(OUT, exist_ok=True)

STIM = """Vb iburst 0 PWL(0 0 {t0} 0 {t1} {ib} {t2} {ib} {t3} 0)
Vbus ibus 0 PWL(0 0 16m 0 16.001m 0.025 18m 0.025 18.001m 0)
.tran 1u 20m 0 1u
.control
run
meas tran vstart MAX v(Pp3V3_U1_2) from=0 to={t0m}
meas tran vset AVG v(Pp3V3_U1_2) from={t0m2} to={t0}
meas tran vmin MIN v(Pp3V3_U1_2) from={t0} to=16m
meas tran vmax MAX v(Pp3V3_U1_2) from={t0} to=20m
meas tran vbuck MAX v(Pp3V3_L1_1) from={t0} to=20m
meas tran vminu9 MIN v(Pp3V3_U9_8) from={t0} to=20m
meas tran vminu3 MIN v(Pp3V3_U3_5) from={t0} to=20m
meas tran vinmin MIN v(PpVIN_U2_3) from={t0} to=20m
meas tran ven FIND v(en) AT={t0}
quit
.endc"""
SUP = {"usb379": dict(vusb=4.40, rusb=0.0, d3="DSS34M"),     # guaranteed worst: VBUS 4.40 V at J1, SS34 0.55 V
       "usb475": dict(vusb=4.75, rusb=0.2, d3="DSS34T"),
       "v8": dict(vterm=8.0, rs=0.2), "v12": dict(vterm=12.0, rs=0.2), "v16": dict(vterm=16.0, rs=0.2)}
SET = {"lo": dict(vref=0.792, r91=46.53e3, r92=15.15e3), "nom": {}, "hi": dict(vref=0.808, r91=47.47e3, r92=14.85e3)}
CAP = {"clo": dict(cok=0.72, c11k=0.72, cbk=0.8, c12k=0.8), "chi": dict(cok=1.2, c11k=1.2, cbk=1.2, c12k=1.2)}
LOOP = {"slow": dict(gp=14, wi=1.5e5, rsw=0.27), "nom": dict(gp=18, wi=1.5e5, rsw=0.2)}


def one(key, ib=0.35, t0=10e-3, dur=2e-3):
    s, v, c, l = key
    p = {}; [p.update(d) for d in (SUP[s], SET[v], CAP[c], LOOP[l])]
    stim = STIM.format(t0=f"{t0:g}", t1=f"{t0+1e-6:g}", t2=f"{t0+dur:g}", t3=f"{t0+dur+1e-6:g}", ib=ib,
                       t0m=f"{t0-0.5e-3:g}", t0m2=f"{t0-1e-3:g}")
    tag = "_".join(key)
    m, log = run(os.path.join(OUT, tag + ".cir"), netlist(p, stim, COPPER, tag))
    return key, m


if __name__ == "__main__":
    keys = list(itertools.product(SUP, SET, CAP, LOOP))
    if "--quick" in sys.argv: keys = [k for k in keys if k[1] != "nom" and k[3] == "slow"]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, keys))
    lo, hi = (9, None), (0, None)
    print(f"{'corner':28} {'set':>6} {'start':>6} {'min':>6} {'max':>6} {'buck':>6} {'U9min':>6} {'U3min':>6} {'VINmin':>6} {'EN':>5}")
    for k, m in res:
        if "vmin" not in m: print("_".join(k), "FAILED"); continue
        print(f"{'_'.join(k):28} {m['vset']:6.3f} {m['vstart']:6.3f} {m['vmin']:6.3f} {m['vmax']:6.3f} {m['vbuck']:6.3f} "
              f"{m['vminu9']:6.3f} {m['vminu3']:6.3f} {m['vinmin']:6.2f} {m['ven']:5.2f}")
        lo = min(lo, (min(m["vmin"], m["vminu9"]), k), key=lambda x: x[0])
        hi = max(hi, (max(m["vmax"], m["vstart"]), k), key=lambda x: x[0])
    print(f"\n{'COPPER' if COPPER else 'LUMPED'}: worst min {lo[0]:.3f} V at {'_'.join(lo[1])} (limit 3.0, margin {lo[0]-3.0:+.3f}); "
          f"worst max at the module {hi[0]:.3f} V at {'_'.join(hi[1])} (limit 3.6, margin {3.6-hi[0]:+.3f})")

# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""sim1 s3: hot-plug transients.
a) The terminal supply connected live (a 1 us contact) through 0.3 / 3 / 10 m of cable (loop L ~0.7 uH/m, loop R
   ~0.1 ohm/m for 0.5 mm2 pairs, plus 0.05 ohm of source), at 12 and 16 V (the board's top), with and without USB
   already present. The ringing peak at U2 VIN against the AP63200's 35 V absolute maximum (32 V operating; EN is
   tied to VIN and has no transient rating), at C1/C2 (50 V), and the TVS / source current.
b) USB plugged in (5.25 V, 1 / 2 m cable: 0.5 / 1.0 uH loop, 0.1 / 0.3 ohm), with and without the terminal supply:
   VBUS at C6 (25 V), +VIN.
Corners: F1 at Rmin 0.15 / R1max 1.0 ohm; C1/C2 x0.8 / x1.2; D2 VBR 20.0 / 22.1 V.
    python3 s3_plug.py [--lumped]"""
import itertools, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import netlist, run, HERE

COPPER = "--lumped" not in sys.argv
OUT = os.path.join(HERE, "out", "s3" + ("" if COPPER else "_lumped")); os.makedirs(OUT, exist_ok=True)
STIM = """Vb iburst 0 0
Vbus ibus 0 0
.tran 0.05u {tend} 0 0.05u
.control
run
meas tran vin_pk MAX v(PpVIN_U2_3)
meas tran vinf_pk MAX v(PpVIN_F_D2_1)
meas tran vc1_pk MAX v(PpVIN_C1_1)
meas tran vbus_pk MAX v(PVBUS_C6_1)
meas tran it_pk MAX i(Lt)
meas tran iu_pk MAX i(Lu)
meas tran v33_pk MAX v(Pp3V3_U1_2)
quit
.endc"""
CAB = {"c0.3m": dict(lcab=0.21e-6, rs=0.08), "c3m": dict(lcab=2.1e-6, rs=0.35), "c10m": dict(lcab=7e-6, rs=1.05)}
UC = {"u1m": dict(lusb=0.5e-6, rusb=0.1), "u2m": dict(lusb=1.0e-6, rusb=0.3)}
F1 = {"f015": dict(rf1=0.15), "f10": dict(rf1=1.0)}
CK = {"ck08": dict(c12k=0.8, c6k=0.8), "ck12": dict(c12k=1.2, c6k=1.2)}
BV = {"bv20": dict(d2bv=20.0), "bv221": dict(d2bv=22.1)}


def case(kind, key):
    p = {"tstep": 1e-6}
    if kind == "term":
        v, cab, usb, f, ck, bv = key
        p.update(vterm=v, **CAB[cab], **F1[f], **CK[ck], **BV[bv])
        if usb == "usb": p.update(vusb=5.0, rusb=0.1, lusb=0.5e-6)
        # the terminal steps at 1 ms (USB, if present, from t = 0)
        p["tstep"] = 1e-6
        stim = STIM.format(tend="0.4m")
        net = netlist(p, stim, COPPER, "_".join(map(str, key)))
        if usb == "usb":
            net = net.replace(f"Vu vu 0 PWL(0 0 {1e-6:g} 5)", "Vu vu 0 5")
    else:
        uc, term, ck = key
        p.update(vusb=5.25, **UC[uc], **CK[ck])
        if term == "12V": p.update(vterm=12.0, rs=0.2, lcab=2e-6)
        stim = STIM.format(tend="0.4m")
        net = netlist(p, stim, COPPER, "_".join(map(str, key)))
        if term == "12V":
            net = net.replace(f"Vt vt 0 PWL(0 0 {1e-6:g} 12)", "Vt vt 0 12")
    tag = kind + "_" + "_".join(map(str, key))
    m, log = run(os.path.join(OUT, tag + ".cir"), net)
    return kind, key, m


if __name__ == "__main__":
    jobs = [("term", k) for k in itertools.product((12.0, 16.0), CAB, ("none", "usb"), F1, CK, BV)]
    jobs += [("usb", k) for k in itertools.product(UC, ("none", "12V"), CK)]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda j: case(*j), jobs))
    w = {}
    print(f"{'case':40} {'VIN pk':>7} {'VIN_F':>6} {'C1':>6} {'VBUS':>6} {'I term':>7} {'I usb':>6} {'3V3 pk':>6}")
    for kind, key, m in res:
        if "vin_pk" not in m: print(kind, key, "FAILED"); continue
        print(f"{kind+' '+' '.join(map(str, key)):40} {m['vin_pk']:7.2f} {m['vinf_pk']:6.2f} {m['vc1_pk']:6.2f} {m['vbus_pk']:6.2f} "
              f"{m['it_pk']:7.2f} {m['iu_pk']:6.2f} {m['v33_pk']:6.3f}")
        for k in m: w[(kind, k)] = max(w.get((kind, k), -1e9), m[k])
    print(f"\n{'COPPER' if COPPER else 'LUMPED'}: terminal plug: VIN peak {w[('term','vin_pk')]:.2f} V (U2 35 V abs, 32 V operating), "
          f"+VIN_F {w[('term','vinf_pk')]:.2f} V, source current {w[('term','it_pk')]:.2f} A (D2 IPP 13.7 A); "
          f"USB plug: VBUS peak {w[('usb','vbus_pk')]:.2f} V (C6 25 V), VIN {w[('usb','vin_pk')]:.2f} V; 3V3 peak {max(w[('term','v33_pk')], w[('usb','v33_pk')]):.3f} V")

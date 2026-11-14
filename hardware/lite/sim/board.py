# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Lite rev 3, sim1: the power path as one netlist on routed copper (out/cu/cu.inc) or lumped (out/cu/lumped.inc).

Every part sits on its own pad nodes, named by extract.py (P<net>_<ref>_<pad>), so the same netlist runs with the
copper network or with each net's pads tied together. Parameters (dict p) set the corner; the stimulus is a string
of extra elements and a .tran/.meas block from the check script.

Parts and figures:
- Terminal supply: an ideal step behind rs (source + cable R) and lcab (cable loop L); J3.1 / J3.2.
- F1 JK-mSMD050-24: R 0.15 (Rmin) .. 1.0 ohm (R1max). D2 SMAJ18CA (TVSBI). D1 SS56.
- C1, C2 CL31A106KBHNNNE (10 uF 50 V X5R 1206): its DC bias curve is ASSUMED (no Samsung data to hand): c0 10u,
  v0 12, m 1.5 -> 5.1 uF at 12 V, 4.3 uF at 16 V; corners via k.
- USB: an ideal source behind rusb / lusb into J1's VBUS pads. C6 CL21A106KAYNNN (fitted, models.inc). R87 1k. D3 SS34.
- U2 AP63200 (fitted loop), R91 47k / R92 15k (1 %), C47 470 pF. L1 SWPA5040S6R8MT 6.8 uH +-20 %, DCR 56 mohm
  (JLC listing; folded into rsw with the HS switch's 125 mohm typ x 1.0-1.6).
- C4, C5 CL21A226MAQNNNE 22 uF 0805 (fitted, 13.7 uF at 3.3 V). C11 CL10A226MQ8NRNC 22 uF 0603 6.3 V: DC bias
  ASSUMED c0 22u v0 2.5 m 1.6 -> 8.6 uF at 3.3 V. 100 nF bypass caps 0.1 uF x k.
- Loads (constant current, the worst case for a dip): the module at U1 pin 2 (base + burst), U9 at pin 8 (1 mA idle,
  + bus drive), the LEDs at their supply pads (D7 2.8 mA at R3, D23 2.8 mA, D8 1.5 mA), R90 / R5 / R4 0.33 mA each,
  D26 0.65 mA (R95), U4 / U11 / U3 small.
- U3 TPS3808G30 on +3V3 (pins 5/6) with R86 1k into EN, R4 10k, C13 1 uF.
GND: every GND pad node; on copper they meet the In1 plane (node 0) through the extracted vias and pours.
"""
import os, re, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CU = os.path.join(HERE, "out", "cu")

DEFAULT = dict(
    vterm=0, rs=0.2, lcab=1e-6, tstep=1e-6, vusb=0, rusb=0.0, lusb=0.3e-6, rf1=0.15, d2bv=21.0, d3="DSS34T",
    c12k=1.0, c6k=1.0, cok=1.0, c11k=1.0, cbk=1.0,
    vref=0.8, r91=47e3, r92=15e3, c47=470e-12,
    gp=18, wi=1.5e5, rsw=0.2, lind=6.8e-6, tss=4e-3, vuv=3.5,
    ibase=0.045, vit=2.79, td=20e-3,
)


def netlist(p, stim, copper=True, title="lite sim1"):
    q = dict(DEFAULT); q.update(p)
    inc = os.path.join(CU, "cu.inc" if copper else "lumped.inc")
    s = f"""* {title} ({'copper' if copper else 'lumped'})
.include {os.path.join(HERE, 'models.inc')}
.include {inc}
.options method=gear reltol=1e-4 itl4=50 abstol=1e-9 vntol=1e-5
* --- terminal supply (12 V), cable, F1, D2, D1, input caps
Vt vt 0 PWL(0 0 {q['tstep']:g} {q['vterm']:g})
Rt vt vt1 {max(q['rs'], 1e-4):g}
Lt vt1 PpVIN_RAW_J3_1 {max(q['lcab'], 1e-12):g}
Rtg PGND_J3_2 0 1e-6
RF1 PpVIN_RAW_F1_1 PpVIN_F_F1_2 {q['rf1']:g}
XD2 PpVIN_F_D2_1 PGND_D2_2 TVSBI bv={q['d2bv']:g}
D1 PpVIN_F_D1_2 PpVIN_D1_1 DSS56
XC1 PpVIN_C1_1 PGND_C1_2 MLCC c0=10u v0=12 m=1.5 k={q['c12k']:g} esr=5m vop={max(q['vterm'], 4):g}
XC2 PpVIN_C2_1 PGND_C2_2 MLCC c0=10u v0=12 m=1.5 k={q['c12k']:g} esr=5m vop={max(q['vterm'], 4):g}
Rbleed PpVIN_C1_1 0 1e7
* --- USB
Vu vu 0 PWL(0 0 {q['tstep']:g} {q['vusb']:g})
Ru vu vu1 {max(q['rusb'], 1e-4):g}
Lu vu1 PVBUS_J1_A4B9 {max(q['lusb'], 1e-12):g}
XC6 PVBUS_C6_1 PGND_C6_2 MLCC c0=10.95u v0=5 m=1.75 k={q['c6k']:g} esr=5m vop=5
R87 PVBUS_R87_1 0 1k
D3 PVBUS_D3_2 PpVIN_D3_1 {q['d3']}
* --- buck
XU2 PpVIN_U2_3 Pp3V3_L1_1 PU2_FB_U2_1 PGND_U2_4 AP63200 vref={q['vref']:g} gp={q['gp']:g} wi={q['wi']:g} rsw={q['rsw']:g} lind={q['lind']:g} tss={q['tss']:g} vuv={q['vuv']:g}
* the SW net carries no averaged current (the model's output current enters at L1.1); held to it for a DC path
Rswdc PU2_SW_L1_2 Pp3V3_L1_1 1e6
R91 Pp3V3_R91_1 PU2_FB_R91_2 {q['r91']:g}
R92 PU2_FB_R92_1 PGND_R92_2 {q['r92']:g}
C47 Pp3V3_C47_1 PU2_FB_C47_2 {q['c47']:g}
XC4 Pp3V3_C4_1 PGND_C4_2 MLCC c0=20.2u v0=5 m=1.75 k={q['cok']:g} esr=4.7m vop=3.3
XC5 Pp3V3_C5_1 PGND_C5_2 MLCC c0=20.2u v0=5 m=1.75 k={q['cok']:g} esr=4.7m vop=3.3
XC11 Pp3V3_C11_1 PGND_C11_2 MLCC c0=22u v0=2.5 m=1.6 k={q['c11k']:g} esr=5m vop=3.3
"""
    for c in ("C12", "C16", "C41", "C44", "C37"):
        s += f"{c} Pp3V3_{c}_1 PGND_{c}_2 {0.1e-6*q['cbk']:g}\n"
    s += f"""* --- static loads (constant current; held off below 1 V so the rail can start)
.func ld(i, v) {{i*min(1, max(0, v - 1))}}
Bmod Pp3V3_U1_2 PGND_U1_1 I = ld({q['ibase']:g}, V(Pp3V3_U1_2)) + V(iburst)
BU9 Pp3V3_U9_8 PGND_U9_5 I = ld(1m, V(Pp3V3_U9_8)) + V(ibus)
BD7 Pp3V3_R3_1 0 I = ld(2.8m, V(Pp3V3_R3_1))
BD23 Pp3V3_D23_1 0 I = ld(2.8m, V(Pp3V3_D23_1))
BD8 Pp3V3_D8_2 0 I = ld(1.5m, V(Pp3V3_D8_2))
BR90 Pp3V3_R90_1 0 I = ld(0.33m, V(Pp3V3_R90_1))
BR5 Pp3V3_R5_1 0 I = ld(0.33m, V(Pp3V3_R5_1))
BD26 Pp3V3_D26_1 0 I = ld(0.65m, V(Pp3V3_D26_1))
BU4 Pp3V3_U4_5 PGND_U4_2 I = ld(0.05m, V(Pp3V3_U4_5))
BU11 Pp3V3_U11_5 PGND_U11_2 I = ld(0.05m, V(Pp3V3_U11_5))
* --- supervisor and EN
XU3 Pp3V3_U3_5 u3rst PGND_U3_2 TPS3808 vit={q['vit']:g} td={q['td']:g}
R86 u3rst en 1k
R4 Pp3V3_R4_1 en 10k
C13 en 0 1u
* --- stimulus currents (set by the check: V(iburst), V(ibus) in amps)
{stim}
.end
"""
    return s


def run(path, text, timeout=1800):
    open(path, "w").write(text)
    r = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, timeout=timeout)
    open(path[:-4] + ".log", "w").write(r.stdout + r.stderr)
    m = {}
    for k, v in re.findall(r"^(\w+)\s+=\s+([-\d.e+]+)", r.stdout, re.M):
        try: m[k] = float(v)
        except ValueError: pass
    return m, r.stdout + r.stderr

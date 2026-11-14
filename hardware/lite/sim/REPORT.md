# Lite rev 3: routed-copper simulation (sim1), board 23feb1d

ngspice 44.2, run 2026-11-15. Every check runs twice with the same parameters: on the routed copper
(`out/cu/cu.inc`, extracted from `wiegand-bridge-lite.kicad_pcb`) and lumped (each net's pads tied
together). The difference between the two is what the copper costs. **Every check passes, on both,
at every fixed corner and in every Monte Carlo run (6,400 runs, 0 failures).**

## Summary

| Check | What it tests | Worst, copper / lumped | Limit | Margin |
|---|---|---|---|---|
| s1 burst, 60 fixed corners | +3V3 at U1 pin 2 and U9 pin 8 under a 350 mA step, 2 ms | **3.148** / 3.160 V min; **3.455** / 3.457 V max | 3.0 / 3.6 V | **148 / 145 mV** |
| s1 burst, Monte Carlo 200 × 8 | the same, every tolerance drawn; 350 mA in 1 µs and 382 mA in 0.2 µs | 3.168 / 3.180 V; 3.442 / 3.444 V | 3.0 / 3.6 V | 168 / 158 mV |
| s4 burst trains, 0.5–50 kHz | a repetition rate that pumps the loop or the copper | 3.148 / 3.160 V; 3.455 / 3.457 V | 3.0 / 3.6 V | as s1: no resonance |
| s2 start-up, 80 corners | peak; +3V3 when EN rises; EN delay after the threshold | 3.399 / 3.400 V; ≥ 3.220 V at EN; ≥ 23.0 ms | 3.6 V; 3.0 V; ≥ 12 ms (TPS3808 td min) | 0.20 V; 0.22 V |
| s3 terminal hot-plug, 16 V, 0.3–10 m cable | U2 VIN peak | 18.21 / 18.52 V | 32 V operating, 35 V absolute | 13.8 V / 16.8 V |
| s3 hot-plug, Monte Carlo 200 × 8 | the same, F1, caps, TVS, cable drawn | 18.61 / 18.94 V | 32 / 35 V | 13.4 / 16.4 V |
| s3 USB plug-in, 1–2 m cable | VBUS at C6 | 8.36 / 8.39 V (with 12 V present; 5.9 V without) | C6 25 V | 16.6 V |
| Parity | every pad's net on the board against `netlist.py` | 261 pads, 0 mismatches | 0 | |

The pre-layout model (`buck_pre.py`) gave margins of 34 and 30 mV. Its loop was **assumed** (gp 4);
fitted to the datasheet it is about 4× faster (below), which is where the difference comes from. The
copper itself costs about 12 mV of dip.

## The regulator model (`cal_ap63200.py`, `models.inc` AP63200)

An averaged peak-current-mode model whose loop (gp, wi: FB error to inductor current) is **fitted to
the datasheet's Figure 17** (DS41326 Rev 3-2: AP63200, 12 V in, 5 V out with Table 1's parts, 1 A to
2 A). Read off the plot at 600 dpi: 0.23–0.26 V dip, the same overshoot on release, recovery in about
0.35 ms. The divider and C47 are board parts outside the model, so the fit carries over to this
board's 47k/15k/470 pF. It also has the inductor's slew limit ((VIN − VOUT − I·R)/L) and dropout (high-side
switch plus L1's 56 mΩ DCR, ×1.0–1.6), which matter at the 3.79 V USB corner.

- nom: gp 18, wi 1.5e5 (dip 0.246 V, matching the plot). slow: gp 14 (dip 0.296 V, 20 % worse than
  the plot). The Monte Carlo spans gp 14–22, wi 1.5–3e5.
- **Not modelled:** the 500 kHz ripple and PFM at light load (the datasheet guarantees VFB in CCM only;
  at 60 mA the part is likely in PFM), spread spectrum. The bench scope step covers them.

## Copper (`copper/extract.py`)

Every segment, via (per layer pair) and pad of +VIN_RAW, +VIN_F, +VIN, VBUS, U2_SW, +3V3 and U2_FB:
R at 20 °C (outer 35 µm, inner 17.5 µm), partial L as microstrip over the nearest plane (mutuals
ignored). Series chains are summed and parallel branches merged, exactly for R; the reduced network
gives the same answer as the full one (3.2411 V against 3.2410 V in the corner tried) in 1 s rather than
4 minutes. GND is written ideal: pad-to-pad ≤ 1.0 mΩ over the In1 plane (`extract.txt`). Key paths:

| Path | R | L (shortest) |
|---|---|---|
| L1 → U1 pin 2 (module) | 35.4 mΩ | 10.7 nH |
| L1 → U9 pin 8 / U3 pin 5 / D26 | 185 / 186 / 162 mΩ | 40 / 40 / 37 nH |
| J1 → D3 → U2 VIN (USB) | 30 + 112 mΩ | 9 + 28 nH |
| D1 → C1 → C2 → U2 VIN | 9 + 10 + 3.6 mΩ | 6 nH |

## Corners and Monte Carlo

- Supplies: USB at its guaranteed worst (VBUS 4.40 V at J1, the SS34 at its guaranteed 0.55 V already at
  0.45 A: 3.83 V at U2), USB 4.75 V on 0.2 Ω, the terminal at 8 / 12 / 16 V on 0.2 Ω.
- Set-point: VFB 792 / 808 mV (guaranteed), R91/R92 at their 1 % extremes (3.22–3.39 V).
- Capacitors: C4/C5 ×0.72–1.2 of their fitted 3.3 V value; C11's DC bias is ASSUMED (no Samsung curve to
  hand) and spans ×0.6–1.2; C1/C2's bias curve is ASSUMED (5.1 µF at 12 V each) ×0.8–1.2.
- Input parts from their datasheets (sim1 ds folder): F1 JK-mSMD050-24 0.15–1.0 Ω; D2 SMAJ18CA VBR
  20.0–22.1 V; D1 SS56; D3 SS34; TPS3808G30 VIT 2.755–2.825 V, td 12–28 ms; soft start 2 / 6 ms (the
  datasheet gives only 4 ms typ).
- Monte Carlo: 200 runs × 8 corners, each tolerance drawn uniformly inside its limits; seeds fixed so
  each copper run has a lumped twin.

## Observations (not limits)

- **Hot-plug inrush.** A short cable from a stiff 16 V supply peaks at 37–40 A for a few µs, limited by
  F1's 0.15 Ω minimum and the cable. D1 (SS56) is rated 120 A for 8.3 ms; F1 sees µs. The ringing never
  reaches D2's breakdown (worst +VIN_F 19.3 V against 20.0 V min), so the TVS does not conduct on a plug-in.
- **U3's threshold (2.755–2.825 V) sits below the module's 3.0 V minimum.** Between them the module is out
  of its rating without being held in reset; this was chosen in rev 2 so a burst cannot reset the board,
  and the simulated rail never goes below 3.148 V. Recorded, not a finding of this run.
- In the USB-plug case with 12 V already present, VIN shows a 1.5 V bump in the first 4 µs: the run's
  initialisation, not a plug event (12 V is applied from t = 0).
- **The bench step stands.** Scope +3V3 at U1 pin 2 during continuous 802.11b transmission, at 4.4 V (USB)
  and 16 V: PFM ripple and the real loop are what the model cannot show.

## Re-running

    python3 copper/extract.py ../wiegand-bridge-lite.kicad_pcb out/cu
    python3 pcb_vs_gen.py ../wiegand-bridge-lite.kicad_pcb
    python3 cal_ap63200.py
    python3 s1_burst.py; python3 s1_burst.py --lumped      # and s2_start, s3_plug, s4_train
    python3 mc.py burst; python3 mc.py burst --lumped        # and mc.py plug

`out/` is not committed. On a 4-core host the whole set takes about 30 minutes (three ngspice workers).

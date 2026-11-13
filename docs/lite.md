# Wiegand bridge LITE — design notes, revision 3

**Status: under development.** Revision 1 was designed, routed and checked on 2026-10-21; revision 2
(2026-10-27, below) takes its review's three open items, a passive-to-IC audit and that audit's own
review, and grows the board to 42 × 47 mm to fit them. Revision 3 (2026-11-13, below) moves to the
ESP32-C6-WROOM-1 and the AP63200 so the board can be assembled on JLCPCB's Economic service, and grows
it to 46 × 51 mm. The firmware validates for the C6; **no board has been made.** Nothing here is verified on hardware. Files: [`hardware/lite/`](../hardware/lite/),
[`firmware/wiegand-bridge-lite.yaml`](../firmware/wiegand-bridge-lite.yaml).

![Size comparison](../hardware/lite/fab/size-comparison.png)

## What it is

The smallest board that puts an ESP32 on a Wiegand reader. It assumes the reader has its own supply,
runs from **12 V ± 4 V (8–16 V)**, keeps **USB-C** for programming (and bench power), and has
**two lines for the reader's LED and buzzer**. No battery, screen, relay or switch inputs.

| | Full board (rev 12) | Lite (rev 3) |
|---|---|---|
| Size, layers | 90 × 95 mm, 4 | **46 × 51 mm**, 4 (rev 1: 42 × 44; rev 2: 42 × 47) |
| Module | ESP32-S3-WROOM-1-N8R2 | **ESP32-C6-WROOM-1-N8** (18 × 25.5 mm; RISC-V, Wi-Fi 6; rev 1–2: ESP32-S3-MINI-1-N4R2) |
| Input | 6–36 V, two regulators, battery, 12 V boost for the reader | **8–16 V → AP63200 → 3.3 V**, one stage; the reader has its own supply |
| USB-C | programming and power | programming, **and bench power through one Schottky diode** |
| Reader lines | D0/D1 inputs, LED/BEEP outputs | **D0, D1, LED, BEEP all bidirectional** |
| RS-485 / OSDP | THVD1420, termination and bias jumpers, node-power terminal | THVD1420 (full fail-safe), termination jumper only |
| Connectors | 11 screw terminals, OLED socket, headers | **one 8-way 3.5 mm pluggable block**: `12V GND D0 D1 LED BEEP A B` |
| Status LEDs | PWR, FAULT, OK, CHG | PWR, FAULT (ESPHome status), OK (API connected) |
| Reset | RC on EN | **TPS3808 supervisor on EN**; RESET button on its MR input |
| Parts | 200 | **82** (37 part numbers) |

The security model is the full board's ([design.md](design.md), *Security*): the board reports
credentials to Home Assistant as events and has no output toward a lock.

## Revision 3

| Change | Why |
|---|---|
| **U1 ESP32-C6-WROOM-1-N8** (C5366877) replaces the ESP32-S3-MINI-1-N4R2 | JLCPCB's quote (2026-11-13) marks the S3-MINI-1 **Standard Only**: Economic PCBA refuses it, as it refused the full board's S3-WROOM-1. The C6-WROOM-1 placed on the same Economic quote. It has GPIO to spare (13 used of about 22), so nothing shares a strapping pin's job |
| **U2 AP63200** (C2071868) with **R91 47k / R92 15k** and **C47 470 pF** replaces the AP63203 | The AP63203 sold out at JLCPCB on the day of the quote. The AP63200 is the same die, pinout and land with an adjustable output and 500 kHz switching. The divider is from Basic values: 0.8 V × (1 + 47/15) = 3.307 V; on VFB 792–808 mV and 1 % resistors, 3.22–3.39 V. C47 is the datasheet's feed-forward capacitor (Table 1: 100 pF with 196k), scaled to keep its zero |
| **L1 6.8 µH** (SWPA5040S6R8MT, C36411) replaces 4.7 µH | Table 1's value for 3.3 V at 500 kHz; the same SWPA5040 series and land |
| **RS-485 on UART1** (IO18 RO, IO19 DI, IO20 DE) | The C6 routes any UART to any pin, so the ROM's boot log on UART0 never reaches the bus. R65 still holds DE low while IO20 floats through reset |
| **R90** 10k pull-up on IO8 | IO8 must read 1 for download boot. The red FAULT LED sinks into it (`ignore_strapping_warning` in the YAML, with the reason) |
| Board 46 × 51 mm (+4 mm each way) | The module is 2.6 mm wider and 5 mm taller than the MINI-1; the USB-C moved down to clear its body, and everything below the line-cell buffers moved down with it |
| `verify.py` section 12 fails on any part JLCPCB lists with `componentProductType` 2, and on stock under five boards' worth | The S3-MINI-1 passed every stock and class check and still blocked the order. JLCPCB doesn't document the field: it is 2 on both refused S3 modules and 0 on the two accepted modules (C3-WROOM-02, C6-WROOM-1), as of 2026-11-13 |

**Pre-layout simulation of the AP63200 stage** (`hardware/lite/sim/buck_pre.py`; the averaged AP63203 model
of the toolkit with FB on the divider, so the loop is ASSUMED and there is no 500 kHz ripple or PFM): 48 corners
(input 4.4 / 8 / 12 / 16 V, VFB 792 / 800 / 808 mV with the divider at its 1 % extremes, input and output
capacitance at their tolerance extremes), a 300 mA Wi-Fi burst on a 60 mA base and a 25 mA RS-485 load.
Set-point 3.224-3.391 V; worst dip 3.074 V (low corner, burst; limit 3.0 V, +74 mV); worst peak 3.545 V
(high corner, burst release; limit 3.6 V, +55 mV). It passes, with thin margins on an assumed loop: the
routed-copper simulation and the bench are where they get settled.

**How the C6 was chosen.** The ESP32 modules JLCPCB stocks split on that field: `2` (Standard only) for
every S3-WROOM-1/-1U, S3-MINI-1, WROOM-32E, WROVER-E, C3-MINI-1 and C6-MINI-1; `0` for the C3-WROOM-02,
C6-WROOM-1, C61-MINI-1 and C5-WROOM-1. The C3-WROOM-02 (the cec-bridge's module) has 15 GPIOs, which this
board's 13 signals plus USB and BOOT would have used to the last pin, with the BEEP sense on the BOOT pin.
The C6-WROOM-1 has room.

## Revision 2

| Change | Why |
|---|---|
| **U9 THVD1420** (C3235215) replaces the SP3485; the 20k bias pair R66/R67 is gone | Its receiver has full fail-safe: an idle, open or shorted bus reads as a 1. Rev 1's weak bias gave ~10 mV with the termination fitted, so an idle terminated bus was undefined |
| **U3 TPS3808G30** (C189211) on EN; SW2 moves to its MR input | Open-drain, holds EN low until +3V3 passes 2.79 V, then 20 ms more (CT open). A start from a slow or pre-biased rail is defined, and the button is debounced |
| **Q1–Q4 AO3400A** (C20917, Basic) replace the 2N7002s | Fully on at a 3.3 V gate: the 2N7002's 2.5 V worst-case threshold left ~15–20 mA, marginal for a controller's 1k pull-up to 12 V |
| **D26 BAT54** (C22466368, Preferred) feeds the four line pull-ups (`+3V3_PU`) | A reader powered while the board is not no longer back-feeds the dead 3.3 V rail through each line's 1k + pull-up (10k then) |
| **C1/C2 1206 50 V** (C13585) replace the 0805 25 V parts | The 0805s held 40–55 % of 10 µF at 12–16 V bias |
| **R86** 1 kΩ between U3's RESET and EN | U3 discharged C13 (1 µF) unlimited: ~35 mA against its 5 mA absolute maximum. EN low is now ≤ 0.71 V on guaranteed figures (U3's 0.4 V VOL plus R86's share), against the ESP32's 0.81 V |
| **C45** 10 nF on MR | about 34 mm of route (28 mm on In2 in round 1) beside other signals, into an input that reacts to ~1 ns pulses |
| **R95** 4.7 kΩ from `+3V3_PU` to GND (in round 1's C46 land; C46 removed), and the four line pull-ups 22 kΩ (were 10 kΩ) | D26 can't sink, so a reader's own 5 V pull-ups lifted the rail to ~4.9 V and the line's low level with it (audit round 2; the pull-ups went to 22 kΩ in round 3) |
| **R87** 1 kΩ on VBUS | D3's reverse leakage charged an unplugged VBUS toward +VIN; a Type-C source waits for VBUS under 0.8 V (100 kΩ in round 1 held it only below ~45 °C) |
| **D1 SS56** (60 V, C18199169, Preferred) replaces the SS34 | In a negative surge D2 holds +VIN_F at −29 V while the input capacitors hold +VIN at up to 16 V: 45 V across D1 |
| **R88/R89** 10 Ω, pulse-proof (C844519) between the SM712 and U9's A/B | The SM712 clamps above the THVD1420's ±16 V (TI's surge reference circuit). They cost drive: about 1.24 V on a doubly terminated bus at 3.3 V, under TIA-485's 1.5 V; receivers need 0.2 V, so a bus of fail-safe nodes is fine |
| **D2 SMAJ18CA** (C19077539, bidirectional) on +VIN_F, ahead of D1 | A negative surge meets the TVS rather than D1 (60 V since round 2, see below); a reversed 12 V supply is still blocked by D1 |
| **R3/R81** 470 Ω | The green LEDs' Vf (up to 3.1 V) left 0.3–0.7 mA through 1 kΩ |
| Two GND vias and an F.Cu link from U2's GND pin to C2's | The buck's input loop closed through single vias |
| A top-layer track keep-out under J1's shell | RS485_RO had run 9.5 mm there; `verify.py` now checks it |

The board grew 3 mm in a band below the line cells, which holds R86, C45, R95 and R88/R89. U3 sits
at the bottom right, between D19 and U9, because the column beside the module's EN parts holds the
status LEDs' labels. EN and the button line are slow signals, routed in from there.

## The bidirectional line cell

Each of the four reader wires carries the full board's input cell **and** its output cell:

```
wire ──┬── SM712 (one per pair) ── GND
       ├── AO3400A drain     gate ← 100 Ω ← GPIO (drive)      100k gate → GND
       └── 1k ──┬── 5.1 V zener ── GND
                ├── 100 pF ── GND
                ├── 22k ── +3V3_PU (BAT54 from 3V3)
                └── 74LVC2G17 Schmitt buffer ── GPIO (sense)
```

- **Reader mode:** the reader drives D0/D1 low; the board senses them on IO4/IO5 (the same pins and
  the same `wiegand:` block as the full board) and drives LED/BEEP low (IO8/IO9).
- **Emulation mode** (the board stands in for a reader at an access controller's terminals): the
  board pulses D0/D1 low (IO6/IO7); the controller drives LED/BEEP, sensed on IO10/IO11.
- The drive FET sits on the raw wire, before the 1k, so it sinks whatever pull-up the far end has.
  The SM712 stands off 12 V on the wire and breaks down from ~13 V (clamp 19 V at 1 A): a surge
  part, not a limiter for a wire held high. The 22k pull-up to 3.3 V keeps a disconnected line
  idle-high, so `wiegand:` stays quiet.
- The board hears its own pulses: a frame sent in emulation mode also arrives as a tag on IO4/IO5
  and reaches HA as a fob event — which is why emulation is a bench-only package (below).
- The drive FET is an AO3400A since rev 2 (rev 1's 2N7002 was specified at a 5 V gate, and at
  3.3 V with its worst-case 2.5 V threshold sank only ~15–20 mA).
- The 22k pull-ups hang off `+3V3_PU`, fed from 3.3 V through D26 (BAT54), so the idle-high node
  sits a diode drop below 3.3 V (about 2.85–3.0 V over temperature), above the buffer's high
  threshold of at most about 2.2–2.3 V (VT+ scaled to its supply: 2.18 V at 3.24 V, 2.26 V at 3.36 V,
  where the node sits correspondingly higher; see below). D26
  can't sink current, so R95 (4.7 kΩ) holds the rail down when the far end has pull-ups of its own.
- **The reader's output must pull a line to 0.65 V or lower at the terminal** (at about 0.14 mA), and
  so must a controller's LED/BEEP outputs in emulation mode: they drive the same cell.
  The buffer node sits at the line's low level plus 1/23 of the difference to the rail, and the
  74LVC2G17's low threshold can be as low as 0.8 V. With the rail at its highest (+3V3 at 3.36 V and
  no drop across D26 at all) the bound is (0.8 × 23 − 3.36) / 22 = 0.684 V, whatever else is on the
  line, so 0.65 V needs no assumption about D26 (audit round 4). Open-collector and open-drain readers
  meet this; a reader with series resistance in its outputs must still reach 0.65 V at the terminal.
  (Round 2 quoted 0.53 V from the most favourable corner, with 10 kΩ pull-ups.)
- **Idle-high against leakage.** The datasheet maxima on each node add to about 12 µA at 25 °C (LVC
  input 5 µA, MMSZ5231B 5 µA at 2 V, AO3400A 1 µA, SM712 1 µA; 16 µA with the AO3400A's 55 °C
  figure; nothing hot is given for the zener or the SM712, and the zener's 5 µA is specified at 2 V
  while the node idles at 2.5–3.0 V, which the room below still covers about twice over). The buffer's high threshold scales with
  its supply: about 2.18 V at 3.24 V. The 22k pull-up leaves room for about 31–38 µA per node
  (simulated, audit round 4: 2.49 V at −40 °C with 16 µA); the old 10k left about 85 µA.
- **Cable length.** A reader without pull-ups of its own lets the line rise through 23 kΩ: about
  15 µs on the board alone. The cable's capacitance must let it reach the buffer's threshold within
  the high time between pulses. Limits (audit rounds 6-10), each with the datasheet-maximum 16 µA of
  leakage on the node and, in brackets, with none:

  | High time between pulses | Max cable capacitance | At 130 pF/m | At ~180 pF/m (shielded pair to its shield) |
  |---|---|---|---|
  | 1 ms (the usual Wiegand timing) | about 20 nF (30 nF) | about 150 m (230 m) | about 110 m (165 m) |
  | 200 µs (SIA's shortest interval, counted as the gap between pulses) | about 4 nF (6 nF) | about 30 m (45 m) | about 22 m (33 m) |
  | 100 µs (SIA's 200 µs interval counted start to start, with 100 µs pulses) | about 2 nF (2.9 nF) | about 15 m (22 m) | about 11 m (16 m) |

  Check your cable's conductor-to-shield figure. A reader with its own pull-ups (most open-collector
  readers have 1k–10k to 5 V) is not limited by this.

ESPHome has no Wiegand transmitter, so `wiegand_tx` bit-bangs one in a lambda: 50 µs low per bit,
2 ms between bits, a 1 on D1 and a 0 on D0. `wiegand_send_26` builds the standard 26-bit frame
(even parity over the first 12 bits, odd over the last 12) from a facility code and a card number;
parity and bit order were traced by hand and against ESPHome's receiver. **Both live in
`firmware/wiegand-bridge-lite-emulation.yaml`, a package that a door build must not include.** They
are HA → device actions: HA registers them as services whenever the device is connected, and the
ESPHome integration's "allow the device to perform actions" switch does not gate them (it gates
device → HA calls). Any HA automation or any client holding the API key could replay a known card
number through the board, and the board's own echo would deliver it to HA as a presented fob. An
earlier version of this page said the switch covered it; it does not. `value` is an int32, so
frames are at most 31 bits.

## Power

- **8–16 V in**, terminal pins 1–2: 0.5 A hold / 1 A trip 24 V PTC, then D2, an SMAJ18CA
  (bidirectional, 18 V standoff each way; clamp 29 V at 13.7 A, under the AP63200's 35 V absolute
  maximum). Then the SS56 (60 V) in series for reverse polarity: a reversed 12 V supply sits under D2's
  standoff and is blocked by D1, and a negative surge clamped at −29 V puts at most 45 V across it. Then 10 µF (1206, 50 V).
- **Do not wire it to a 24 V supply** (common in access control). D2 conducts from about 20 V, and
  the PTC is rated 24 V, so a 24 V supply heats D2 until the PTC trips and can then exceed the PTC's
  rating.
- **AP63200** (adjustable, 3.8–32 V in, 2 A, 500 kHz, TSOT-26; since rev 3) per its datasheet's
  Table 1 for 3.3 V: 10 µF in, 2 × 22 µF out, 100 nF bootstrap, **6.8 µH** (SWPA5040S6R8MT: 2.5 A rated,
  2.9 A saturation, 56 mΩ; ripple 0.78 A p-p at 16 V in), EN tied to VIN (EN's absolute maximum is
  35 V). Feedback: **R91 47k / R92 15k** (Basic) for 3.307 V nominal, 3.22–3.39 V worst case (VFB
  792–808 mV in CCM, 1 % resistors), and **C47 470 pF** across R91: Table 1's feed-forward (100 pF with
  196k) scaled to the same zero. Rev 1–2 used the fixed AP63203 (1.1 MHz, 4.7 µH), which JLCPCB sold
  out of on 2026-11-13. The input capacitors are the full board's 1206 50 V part (C13585) since rev 2;
  rev 1's 0805 25 V parts held only 40–55 % of 10 µF at 12–16 V.
- **USB-C VBUS → SS34 → the buck input.** With 12 V present the diode is reverse-biased; from USB
  alone the buck sees 4.6 V (minimum 3.8). No ESD part on D+/D− (the port is inside the enclosure).
  R87 (1 kΩ) bleeds D3's reverse leakage off VBUS when no cable is attached: at the SS34's 0.5 mA
  maximum (25 °C, 40 V) that is 0.5 V, under the 0.8 V a Type-C source waits for before it attaches.
  MDD also guarantees ≤ 5 mA at 125 °C (40 V): interpolated, about 2 mA at 85 °C, so VBUS could sit
  near 2 V on a hot board with 12 V present (less at the real 12–16 V reverse bias; the typical
  curve stays under 0.5 mA to about 90 °C). If a host won't attach to a warm board with 12 V present,
  remove the 12 V first. R87 draws 5 mA on USB. On USB alone the host
  sees C6 plus the buck's input capacitors (about 26 µF effective), more than USB 2.0's 10 µF:
  that's fine for bench use from a PC or a USB charger, but don't hot-plug it into a hub port that
  enforces inrush limits.
- Load: the C6 module (~0.35 A peaks on Wi-Fi TX), THVD1420, two buffers, three LEDs: ~0.15 A at 12 V.
- **Back-feed when the reader is powered and the board is not** (the full board never had this
  case, because it powered the reader): in rev 1 the reader's 5 V pull-ups reached the dead 3.3 V
  rail through each cell's 1k + pull-up (10k then), and the module could start from a pre-biased rail. Rev 2
  blocks that path with D26 and, separately, holds EN low until the rail passes U3's
  threshold (U3).
- **Reset:** U3 TPS3808G30 drives EN through R86 1 kΩ (open drain, R4 10k pull-up, C13 1 µF kept):
  EN is released 12–28 ms after +3V3 rises past 2.755–2.90 V (VIT 2.79 V ±1.25 %, plus up to 2.5 %
  hysteresis), and pulled low again when it falls below 2.755–2.825 V. That is below the module's
  3.0 V minimum: in normal running the rail is 3.22–3.39 V (rev 3: the AP63200's divider worst case; at light
  load it runs in PFM), but on a slowly collapsing input the buck runs down to about
  2.9 V in, and +3V3 can sit at 2.755–3.0 V with EN released, where only the ESP32's own brown-out
  detector acts. The G33 version (3.07 V nominal, releasing at up to about 3.19 V and falling at up to
  3.11 V) would sit too close to the buck's 3.22 V minimum.
  SW2 (RESET) pulls U3's MR input, which has its own pull-up (≥ 70 kΩ, 90 kΩ typical) and C45 10 nF
  against noise.

## Pin map

ESP32-C6-WROOM-1 since rev 3 (rev 1–2's S3 map is in git history).

| GPIO | Function | | GPIO | Function |
|---|---|---|---|---|
| IO4 / IO5 | D0 / D1 sense (buffered) | | IO20 | RS-485 DE (held in receive by R65; claimed by the firmware as an output driven low) |
| IO6 / IO7 | D0 / D1 drive (open drain) | | IO19 / IO18 | RS-485 TX / RX (UART1) |
| IO0 / IO1 | LED / BEEP drive | | IO8 | red FAULT (ESPHome status LED, sink; pulled up by R90 for boot) |
| IO10 / IO11 | LED / BEEP sense (buffered) | | IO2 | green OK (sink) |
| IO9 | BOOT (the chip's own pull-up plus R5) | | IO12 / IO13 | USB D− / D+ |

Strapping on the C6 (datasheet section 3.3): IO9 selects the boot mode and IO8 must be 1 for download
boot; IO15 selects JTAG only once an eFuse is burnt; IO4/IO5 (MTMS/MTDI) set SDIO-slave timing, which
nothing here uses, and the buffers drive them. Not connected: IO3, IO15, IO21–IO23 and UART0
(IO16/IO17; the console is USB). The module's pad numbers → GPIOs come from its EasyEDA symbol and are
recorded in `netlist.py`.

**Terminal, left to right:** `12V GND D0 D1 LED BEEP A B` — KF2EDGR-3.5-8P header (C441177);
mating plug KF2EDGK-3.5-8P, not on the BOM. The header's mouth is placed at the bottom edge. By its
drawing the body stands about 0.1 mm past the edge, and its courtyard 0.23 mm.

## Layout

- Rev 3: the C6-WROOM-1's antenna is the top ~6 mm of the module; the board edge sits 0.95 mm above
  its first row of pads, so the whole antenna overhangs except that strip. Rev 1–2 (MINI-1): the
  module's top edge sat ~4 mm above the board edge and its antenna is the top 5.05 mm, so the last
  ~1 mm of the antenna area lay over the board. A rule area (`antenna_keepout`, all four copper layers) keeps pours, tracks and vias
  out of the strip between the edge and the module's GND pads 46–60. The first routed board did
  not have it (the pours ran to the edge under the antenna); the 2026-10-21 review found it, and
  it was added without a re-route since nothing but pour lay in the strip.
- The module's EN / UART / IO38 column faces the right edge, its IO0–IO11 column faces inboard,
  where the line cells are.
- The four line cells stand in columns above their terminal pins with the surge parts at the
  terminal; the buck and input chain run down the left edge from the top-left hole; the USB-C is
  on the right edge below the module.
- Silkscreen text is ≥ 1.0 mm, JLCPCB's minimum (the back-side title and URL are 1.2 mm); the
  only part on the back is the termination jumper.
- **Parts are spaced by pad extents, not courtyards.** The EasyEDA footprints' courtyards stop
  short of their pad ends (SMA, SOT-23 and TSOT pads run up to 0.9 mm past them), so three routing
  attempts failed on pads that overlapped while the courtyard check passed. `padgap.py` measures
  pad-to-pad gaps on the unrouted board (≥ 0.25 mm between different nets) and is part of the
  pre-route checks. The `courtyards_overlap` DRC warnings between neighbouring passives (12 in rev 2)
  remain and are accepted; `verify.py` checks each such pair's pads are ≥ 0.25 mm apart.
- `route.py` lays some copper itself before Freerouting:
  - the USB-C's VBUS pad pair;
  - (rev 2 only) USB D+/D− as routed in rev 2's first reviewed layout; rev 3 moved U1 and J1, so
    Freerouting routes them;
  - U2/C2's ground link and vias;
  - the 0.5 mm stub from R87 to D3's VBUS pad.
- A rule area keeps top-layer tracks out from under J1's shell (stitching vias stay allowed).

## Results, revision 2

- Freerouting after the hand routes above: **0 unconnected** on the fourth attempt. `route.py` exits
  non-zero on anything unconnected; the first three attempts each left one VBUS connection open.
  The routing is frozen in `routing.json`.
- `verify.py`: ALL CHECKS PASSED. No foreign track under J1; all 85 GND pads on the plane; no orphan
  pour islands; the antenna keep-out empty; 0 pad pairs closer than 0.25 mm. DRC shows only the
  accepted classes: 4 hole_clearance at J1's pegs, 12 courtyard overlaps, and silk.
- JLCPCB classes: rev 2 adds three fee-bearing Extended types (THVD1420, TPS3808G30 and the
  pulse-proof 10 Ω), so ten in all. That is about US$9 more per order than the rev 1 costing below.
  The BAT54 and SMAJ18CA are Preferred, and the AO3400A, 470 Ω and 10 nF are Basic.

## Results, revision 1

- Freerouting (60 passes) after a hand route of the USB-C's VBUS pad pair, which it never joins:
  **0 unconnected**, no clearance, short or starved-thermal items. 0 vias in pads, every ground
  pad on the plane, no orphan pour islands.
- Track widths: 0.5 mm on the raw input and switch nets (0.12–0.22 mm needed), 0.38 mm minimum
  on the buck input, 0.18 mm minimum on 3.3 V (0.15 needed), 0.4 mm on VBUS; signals 0.2 mm /
  0.15 mm clearance (JLCPCB 4-layer allows 0.09).
- Cross-checks from the files (`verify.py`, 12 sections): every GPIO the board wires is claimed by
  the firmware and lands on the intended net, on through each cell to its terminal pin; every
  diode's cathode/anode matches its symbol; the module's open pads are exactly the planned set;
  BOM = CPL (72 placements, top side); gerbers, drills and CPL in one frame on both axes; the
  antenna keep-out present and empty; USB D+/D− on IO20/IO19; strapping pins open, IO0 pulled up;
  all 29 part numbers in JLCPCB's library and the fee-bearing set unchanged.
- **Independent review (2026-10-21):** three fresh readers checked the circuit against the
  datasheets, the firmware against the netlist and ESPHome's source, and the documents against
  the files. No blocker in the circuit. Fixed: the emulation actions' security claim, IO38
  unclaimed by the firmware, the missing antenna keep-out, stale numbers here, and weaknesses in
  `verify.py`. Open (the owner's call, one re-route covers all three): the AO3400A swap, the BAT54
  against back-feed, 1206 input capacitors. Also noted: the RS-485 weak bias (20k pair) gives only
  ~10 mV with the termination on, so an idle terminated bus is undefined unless the master biases
  it — bring the full board's 390 Ω strong-bias jumpers back if the port is ever used without an ACU.
- JLCPCB classes (2026-10-21): fee-bearing Extended = the module, AP63203, the LVC2G17s, the PTC,
  the inductor, the USB-C and the terminal (7 types; no Basic or Preferred equivalents exist in
  JLCPCB's library for any of them); Preferred (no loading fee) = the zeners and the SMAJ18A; Basic =
  everything else, including the SM712s. Rev 2 adds three fee-bearing Extended types (THVD1420,
  TPS3808G30 and the pulse-proof 10 Ω), about US$9 more per order (see Results, revision 2); the
  BAT54 is Preferred and the AO3400A Basic.
- Cost, JLCPCB Economic assembly, parts at the lowest tier: about US$9.45 of parts per board (the
  module is US$5), US$21 of Extended fees and US$9.50 set-up and stencil per order, plus the PCB,
  252 SMT joints per board and shipping (assumed ~US$20): roughly **US$125 for five boards,
  US$190 for ten**, before local tax.

## Before ordering

1. Upload the gerbers alone and read JLCPCB's DFM result.
2. In the assembly previewer, check every polarised part: D7/D8/D23 (two LED footprints with
   opposite pin-1 ends), D1 (SS56) and D3 (SS34), pad 1 = cathode, D2 (SMAJ18CA, bidirectional, so either way
   round), D5/D6/D24/D25, D26 (BAT54), U1, U2, U3, U4/U11, U9, J1.
3. J3 is through-hole: THT assembly, or drop it from the BOM/CPL and hand-fit it.
4. Print `fab/wiegand-bridge-lite-1to1.pdf` at 100 % and lay the plug and cables on it.


Before the board is adopted into HA: remove the emulation package from the build, keep "allow
device actions" off, add a device check to the HA automation that consumes the events, and
unexpose the ESPHome status light from Assist (HA auto-exposes new lights).

## Bench tests (none run yet)

In order: power first with nothing attached (3.3 V, input current); flash over USB alone; then the
reader (reads, keypad, LED and BEEP); then emulation against another controller, or against the
full board acting as the controller, with `wiegand_send_26`; then RS-485 loopback at 9600 baud.

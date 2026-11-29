# Next revision: design findings

Found on 2026-11-29 by the toolkit's design checks, edgecoil-pcb e17fafc:
- `layoutrules`: each datasheet's layout guidance, quoted and checked on its page;
- `gndvia`: a ground via at every switching regulator's hot-loop pads;
- `pourmesh`: the hot loop's ground-return R and L, with the pours meshed;
- `bringup`: rail windows from the board's own parts.

Distances are measured pad edge to pad edge (or to the via edge). The limits are EdgeCoil's (2.0 mm
for a capacitor across two pins, 1.0 mm for a ground via, 3.0 mm for a support part), because the
datasheets only say "as close as possible".

None of these stops a board working on its own. Each is margin the layout gives away: regulator
stability, ripple, EMI.

**Fix each item in the next layout revision, or accept it in `layout-accept.json` at its measured
value with a reason.** Rerun:

    python3 -m edgecoil_pcb.layoutrules <board>.kicad_pcb

## Requested for the next revision: an on-board speaker and LED

Requested 2026-11-29. Not designed yet.

- [ ] **A speaker on the board**, so the board can give audible feedback of its own instead of only
  driving the reader's `BEEP` line (J11).
- [ ] **An LED on the board** for feedback of its own, instead of only driving the reader's `LED`
  line (J11).

To settle before the design:
- **The LED and the rev 11 status pair.** Rev 11 already has red `FAULT` (D8) and green `OK` (D23).
  Say what the new LED adds: granted/denied feedback, colour (RGB?), and whether it has to show
  through the enclosure.
- **What drives the speaker.** A magnetic buzzer or piezo on a GPIO plus a transistor can only do
  tones. A speaker needs an I²S amplifier (MAX98357A class) and a free I²S pin set.
- **Pins and power.** Check free GPIO and expander (U8) pins. On battery, budget the amplifier's
  peak current against the cell path (Q5 → `VSYS`).
- **The LITE.** Say whether it gets these too, or only the full board.

## wiegand-bridge (full board), rev 12 (branch `ic-audit`; rev 11 on main reads the same)

Rev 10 is built and working, so these are margin for the next build.

- [ ] **U2 VIN-GND cap_at_pins: nearest capacitor across VIN/GND at 6.56 mm, over 2.00 mm**
  - datasheet: LMR16020PDDAR TI LMR16020, p24: "The input bypass capacitor CIN must be placed as close as possible to the VIN pin and grou"
- [ ] **U2.8->L1 parts_near_pin: L1 on U2_SW at 4.49 mm, over 3.00 mm**
  - datasheet: LMR16020PDDAR TI LMR16020, p24: "The inductor L should be placed close to the SW pin"
- [ ] **U2.5->R56 parts_near_pin: R56 on U2_FB at 3.02 mm, over 3.00 mm**
  - datasheet: LMR16020PDDAR TI LMR16020, p24: "should be kept close to the FB pin."
- [ ] **U6 VIN-GND cap_at_pins: nearest capacitor across VIN/GND at 8.92 mm, over 2.00 mm**
  - datasheet: MT3608 Aerosemi MT3608 Rev1.1 (LCSC C84817), p6: "Input and Output capacitors should be placed"
- [ ] **U6.1->L3 parts_near_pin: L3 on BOOST_SW at 4.32 mm, over 3.00 mm**
  - datasheet: MT3608 Aerosemi MT3608 Rev1.1 (LCSC C84817), p6: "SW node of DC-DC converter is with high"
- [ ] **U6.3->R30 parts_near_pin: R30 on BOOST_FB at 5.07 mm, over 3.00 mm**
  - datasheet: MT3608 Aerosemi MT3608 Rev1.1 (LCSC C84817), p6: "Place the feedback components as close as"
- [ ] **U5.2->R50 parts_near_pin: R50 on ISET at 4.41 mm, over 3.00 mm**
  - datasheet: CN3058E Consonance CN3058E REV 1.2 (Chinese; LCSC C112011), p10: "第 2 管脚 ISET 的充电电流编程电阻要尽可能靠近 CN3058E"
- [ ] **U5 VIN-GND cap_at_pins: nearest capacitor across VIN/GND at 5.48 mm, over 2.00 mm**
  - datasheet: CN3058E Consonance CN3058E REV 1.2 (Chinese; LCSC C112011), p10: "第 4 管脚 VIN 的旁路电容，第 5 管脚 BAT 的输出电容要尽可能靠近 CN3058E。"
- [ ] **U5 BAT-GND cap_at_pins: nearest capacitor across BAT/GND at 5.59 mm, over 2.00 mm**
  - datasheet: CN3058E Consonance CN3058E REV 1.2 (Chinese; LCSC C112011), p10: "第 4 管脚 VIN 的旁路电容，第 5 管脚 BAT 的输出电容要尽可能靠近 CN3058E。"
- [ ] **U3 VIN-PGND cap_at_pins: nearest capacitor across VIN/PGND at 3.01 mm, over 2.00 mm**
  - datasheet: TPS63001DRCR TI SLVS520C, p16: "The input capacitor, output capacitor, and the inductor should be placed as close as possi"
- [ ] **U3 VOUT-PGND cap_at_pins: nearest capacitor across VOUT/PGND at 2.78 mm, over 2.00 mm**
  - datasheet: TPS63001DRCR TI SLVS520C, p16: "The input capacitor, output capacitor, and the inductor should be placed as close as possi"

Assessment:
- **U2 (LMR16020, the 12-24 V input buck):** the input cap is 6.56 mm from VIN/GND and the inductor
  4.49 mm from SW. These are the most important on this board: it is the switching hot loop.
- **U6 (MT3608 boost) loop:** the input cap is 8.92 mm away, L3 4.32 mm and R30 5.07 mm. The same
  class of problem.
- **U5 (CN3058E charger) caps and ISET resistor:** about 5 mm away. Move them in.
- **U3 (TPS63001):** about 3 mm. Small.
- **R56:** 3.02 mm against a 3.0 mm limit. No action.

## wiegand-bridge-lite rev 3 (branch `lite-c6`)

No findings. The AP63200's hot loop is via'd (pourmesh 0.13-0.31 nH), and its 3V3 window is
3.224-3.391 V.

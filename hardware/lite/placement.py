# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: CERN-OHL-S-2.0
"""Placement for build_pcb.py: ref -> (x mm, y mm, rotation deg, side).

Revision 3: board 46 x 53 mm at (100, 100), the ESP32-C6-WROOM-1 top right (18.0 mm wide, antenna
over the top edge). Rev 3 audit round 1 moved the buck's feedback parts under U2's FB pin (C1 into
their old row), turned C5 so its +3V3 pad meets C4's at L1, and moved D3 up (R87 beside it) so no
exposed copper lies within 4 mm of H2's centre. Round 2 put every IC's bypass capacitor on its
supply pin's side (C37 at U9 pin 8, C44 under U3, U4 and U11 turned so pin 5 faces C16 / C41) and
the RS-485 surge resistors R88/R89 beside D19, so the bus runs terminal -> D19 -> R88/R89 -> U9.
The text below is revision 2's.

Board 42 x 47 mm at (100, 100) -- lite rev 2 (42 x 44 in rev 1; the extra 3 mm is a band at
y 128.5-131.5 for rev 2's audit additions, everything below it moved down 3 mm) -- lite rev 1 was (the full board is 90 x 95). Top right: the ESP32-S3-MINI-1
with its antenna over the top edge (its EN / UART / IO38 column faces the right edge, the IO0-IO11
column faces inboard). Right edge below it: USB-C. Top left: M3 hole, the 3.3 V buck under it, then
the BOOT / RESET switches and the status LEDs. Left edge: the 12 V input chain, top to bottom.
Middle: the four reader-line cells in columns above their terminal pins, the two Schmitt buffers
above them. Bottom right: the RS-485 transceiver by terminal pins 7-8, M3 hole in the corner.
Bottom edge: the 8-way pluggable terminal, its mouth 0.2 mm over the edge so the pin legend fits
above the body (silkscreen text is 1.0 mm high, JLCPCB's minimum).

Spacing is set from the courtyards KiCad draws (0603: 3.0 x 1.5 mm, 0805: 3.45 x 2.0, SOT-23:
2.95 x 1.35, SOD-123: 2.85 x 1.65): vertical 0603s on a 3.0 mm pitch, side by side at 2.4 mm.
"""
BOARD = (100.0, 100.0, 46.0, 53.0)   # rev 3: 46 x 51 placed, +2 mm routing band at y ~132.5
DY = 3.0                         # rev 2: the band below the line cells
HOLES = []
TERM_Y = 136.2 + 3.0 + 4.0 + 2.0   # rev 3: +4, then +2 (the routing band)

P = {}


def at(ref, x, y, rot=0, side="F"):
    P[ref] = (x, y, rot, side)


# --- MCU (antenna overhangs y = 100), its decoupling in the column inboard of its left pads ---------
at("U1", 135.8, 109.7)
at("C11", 124.3, 103.2, 90)
at("C12", 124.3, 106.2, 90)
at("R5", 124.3, 109.2, 90)
at("R4", 124.3, 112.2, 90)
at("C13", 124.3, 115.2, 90)
at("R90", 124.3, 118.2, 90)       # rev 3: IO8 pull-up (strapping), the column's new bottom slot


# --- buttons and status LEDs (top, between the buck and the module) ---------------------------------
at("SW1", 113.3, 105.1)          # BOOT, label above
at("SW2", 113.3, 110.6)          # RESET, label below
at("D7", 118.8, 102.5, 180)      # PWR      (labels run vertically to the right of the LEDs)
at("R3", 118.8, 104.8, 90)
at("D8", 118.8, 107.3, 180)      # FAULT
at("R8", 118.8, 109.6, 90)
at("D23", 118.8, 112.1, 180)     # OK
at("R81", 118.8, 114.4, 90)

# --- USB-C (right edge, below the module) -----------------------------------------------------------
at("J1", 137.4 + 4, 121.0 + 4, 90)
at("C6", 136.4, 128.8, 270)      # rev 3: swapped with R2: next to J1's A4B9 VBUS pad (y 127.4)
at("R1", 136.4, 126.35, 180)      # rev 3: horizontal, so USB D+ passes between C6 and R1 on F.Cu at y 124.25
at("R2", 136.4, 122.0, 90)       # rev 3: swapped with C6: CC2 next to its pin B5 (y 123.25), above the USB pair
at("D3", 144.3, 141.8, 90)       # VBUS -> +VIN. Round 1 (G7): up 1.5 mm, so its +VIN pad is 4.6 mm from H2's centre

# --- buck (top left, under the hole's keep-out), then the 12 V input chain down the left edge --------
at("L1", 104.6, 110.5, 0)
at("C4", 108.8, 108.0, 90)       # +3V3 pad (1) down ...
at("C5", 108.8, 111.5, 270)      # ... and up (rev 3 round 1, G3): both +3V3 pads meet at L1's +3V3 pad
at("U2", 104.0, 114.9, 0)
at("C3", 101.6, 114.9, 90)      # BST, beside pin 6
at("C2", 106.9, 117.45, 90)     # input cap beside pin 3 (rev 2: 1206, down clear of U2 and the RESET legend)
at("C1", 103.6, 121.9, 0)       # rev 2: 1206; rev 3 round 1: down into the feedback parts' old row; round 2: 0.3 lower, room for the sense vias
at("D2", 107.2, 123.3 + 4, 90)      # TVS in its own column: the SMA pads run 3 mm past the courtyard
at("D1", 103.5, 124.5 + 4, 90)
at("F1", 103.6, 130.2 + DY + 4 + 2, 0)
# rev 3: the AP63200's feedback divider and feed-forward cap. Round 1 (G2): in a row right under U2's
# FB (pin 1, x 103.05), every FB pad on top at y ~117.9 (0.4 mm lower than first tried, for U2's pin-1 dot), so the FB node is ~4 mm, not 17 mm
at("R91", 101.6, 118.7, 90)      # pad 2 (FB) up, +3V3 down
at("R92", 103.05, 118.7, 270)    # pad 1 (FB) up, under pin 1; GND down
at("C47", 104.5, 118.7, 90)      # pad 2 (FB) up, +3V3 down

# --- reader lines: one column per terminal pin (D0, D1, LED, BEEP), buffers above -------------------
at("U4", 114.6, 114.8, 0)       # pads clear of Q3's (the SOT-23 pads run 0.5 mm past its courtyard)       # D0 / D1 buffer
at("C16", 112.45, 115.0, 270)   # round 2 (S1): left of U4 and clear of SW2's body (y <= 113.6), joined to pin 5 over pin 6 (~4.5 mm; was 15). Turning
                                 # U4/U11 180 instead put their inputs on the far side and 18 reroutes failed
at("U11", 121.0, 115.2, 0)      # left of C13, so the EN cap has room      # LED / BEEP buffer
at("C41", 122.95, 113.9, 270)   # round 2 (S1): right of U11, joined to pin 5 over pin 4 (~2.5 mm; was 33)
for cx, (q, rg, rgd, rs, z, c, rp) in zip((111.6, 117.5, 123.4, 129.3),
                                          (("Q3", "R24", "R25", "R9", "D5", "C14", "R11"),
                                           ("Q4", "R26", "R27", "R10", "D6", "C15", "R12"),
                                           ("Q1", "R6", "R13", "R20", "D24", "C42", "R22"),
                                           ("Q2", "R7", "R14", "R21", "D25", "C43", "R23"))):
    at(q, cx, 118.1 + 4.0, 0)                  # rows spaced by pad extents (0.25 mm between pads)
    at(rg, cx - 1.2, 121.1 + 4.0, 90)
    at(rgd, cx + 1.2, 121.1 + 4.0, 90)
    at(z, cx, 123.35 + 4.0, 0)
    at(rs, cx, 124.95 + 4.0, 0)
    at(c, cx - 1.2, 127.25 + 4.0, 90)
    at(rp, cx + 1.2, 127.25 + 4.0, 90)
at("D15", 111.65, 130.3 + DY + 4 + 2, 0)     # D0/D1 surge, between pins 3-4 (upright: pads 1-2 stacked at the right)
at("D16", 118.65, 130.3 + DY + 4 + 2, 0)     # LED/BEEP, between pins 5-6
at("D19", 125.65, 130.3 + DY + 4 + 2, 0)     # A/B, between pins 7-8

# --- RS-485 (bottom right) --------------------------------------------------------------------------
at("U9", 134.5 + 4, 131.9 + DY + 4 + 2, 180)     # A/B pads toward the terminal
at("R65", 134.0 + 4, 127.0 + 4, 0)
at("R75", 137.2 + 4, 127.0 + 4, 0)
at("C37", 142.0, 142.725, 90)   # round 2 (S1): beside U9 pin 8 (+3V3 pad level with it), between U9 and D3; was 44 mm of track away
at("D26", 139.0 + 4, 129.4 + 4 + 2, 0)      # rev 2: BAT54 feeding the line pull-ups, where the bias pair was
# --- rev 2 audit round 1: the new band (y 128.5-131.5) ---------------------------------------------
at("R95", 136.4 + 4, 129.6 + 4 + 2, 90)     # rev 2 round 2: +3V3_PU bleed, in C46's land (C46 removed)
at("R87", 142.0, 139.7, 90)      # VBUS bleed; round 1: left of D3 (between U9 and D3), its VBUS pad (1, lower) beside D3's
# round 2 (G4): the RS-485 surge resistors beside D19's A/B pads, level with them, so route.py lays the
# bus J3 -> D19 -> R88/R89 in that order (they were above U9, fed from J3 past D19 on branches)
at("R88", 129.0, 140.25, 0)      # A
at("R89", 129.0, 138.35, 0)      # B
at("R86", 128.0 + 4, 130.0 + 4 + 2, 90)     # EN series, above U3
at("C45", 126.4 + 4, 130.0 + 4 + 2, 90)     # MR filter
at("U3", 130.0 + 4, 132.5 + DY + 4 + 2, 90)      # rev 2: reset supervisor, between D19 and U9 (the LED labels fill the
at("C44", 134.175, 144.65, 180)   # round 2 (S1): under U3's VCC pins 5/6 (+3V3 pad under pin 6); was above U3      # column beside EN); EN and RST_MR are slow signals, routed in from here
at("R68", 133.6 + 4, 137.3 + DY + 4 + 2, 0)
at("JP2", 131.0 + 4, 140.0 + DY + 4 + 2, 0, "B")   # hand-bridged: on the back, under the terminal

# --- terminal, holes ---------------------------------------------------------------------------------
at("J3", 115.15, TERM_Y, 0)
at("H1", 103.5, 103.5)
at("H2", 138.5 + 4, 140.5 + DY + 4 + 2)

PLACE = P

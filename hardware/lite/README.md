# Wiegand bridge LITE — board files

The small board for `docs/lite.md` (design, reasoning, what was dropped from the
full board and why). A sibling of `../` (the full board): same code-generated flow, its own
`netlist.py` and `placement.py`, and the pipeline scripts **copied and trimmed** rather than shared —
every script in the full board's tree hard-codes its board name and part references, and the live
rev 11 tree was not worth refactoring for this.

| File | What it is |
|---|---|
| `netlist.py` | **Source of truth**: every part, its JLCPCB part number and which net each pad joins |
| `placement.py` | Where each part sits (board 46 × 53 mm since rev 3; rev 2: 42 × 47) |
| `build_pcb.py` | Makes `wiegand-bridge-lite.kicad_pcb`, unrouted, from the two files above |
| `route.py` | Thermal vias under the module, the USB-C VBUS pad-pair hand route, GND fan-out, Freerouting, ground pours; fails on anything unconnected |
| `freeze.py`, `routing.json` | The frozen routing: `save` records the finished board's tracks and vias, `replay` lays them back after `build_pcb.py` |
| `padgap.py` | Pre-route: pads of different nets closer than 0.25 mm (new for this board) |
| `verify.py` | **Every file-based check in one run** (DRC, audit, pad gaps, joint spacing, silk sizes, firmware↔netlist, polarity, open pads, BOM/CPL/gerbers, JLCPCB classes and stock); `--offline` skips the library query |
| `stitch.py`, `via_fix.py`, `gndcheck.py`, `dfm_post.py`, `audit.py` | Post-route, as the full board; `audit.py` has no screen/battery sections |
| `schematic.py`, `fab.py`, `finish_net.py`, `widen.py`, `plane_connect.py` | As the full board, names changed |
| `wiegand-bridge-lite.kicad_pro` | **Carries the netclasses** (signals 0.2 mm / 0.15 mm, power 0.5 mm): without it `kicad-cli pcb drc` falls back to 0.2 mm clearance and reports ~90 false clearance errors (seen 2026-10-21 when the project file was left out of a copy) |
| `lib/`, `art/` | **Symlinks** into `../` (the full board) — one footprint library (the new parts were fetched into it) and one mark |

Differences from the full board's scripts, so a diff is not a surprise: 2 mounting holes; the
module's nine centre GND pads take the thermal vias (rev 3: the C6-WROOM-1; rev 1–2: the S3-MINI-1) (no exposed pads anywhere else, so `dfm_post`
has no paste windows); `route.py` pre-routes the USB-C VBUS pair, USB D+/D-, U2/C2's ground link, the buck's +3V3, switch and FB nodes, and R87's stub (see docs/lite.md, Layout); `vendor/edgecoil_pcb/` holds the toolkit's `silk.py` (`trim_silk`, vendored at 9baf226); `fab.py` has no rotation or body-centre
fixes (every footprint is EasyEDA-sourced except the 0603/0805 passives, the solder jumper and the
holes).

## Rebuild

The routing is **frozen** (since rev 2): `routing.json` holds every track and via of the reviewed
board, and a rebuild replays it, so a fix is a small edit to that file rather than a new layout.

```bash
python3 build_pcb.py                 # system python3: KiCad 9's pcbnew module
python3 freeze.py replay             # lay routing.json's copper back, rebuild the GND pours
python3 dfm_post.py                  # copper round D1/D3
python3 gndcheck.py && python3 audit.py && python3 fab.py && python3 schematic.py   # fab.py also writes the 1:1 PDF
python3 verify.py                    # must end ALL CHECKS PASSED
```

Routing afresh, only when placement changes (the next review then covers all copper):

```bash
python3 build_pcb.py                 # system python3: KiCad 9's pcbnew module
python3 audit.py --silk              # labels vs pads/outlines/bodies/edge: iterate before routing
python3 padgap.py 0.25               # pads of different nets closer than 0.25 mm: MUST be 0 before routing
ROUTE_WORK=/tmp/wbl python3 route.py 60             # 30 passes was not enough here; exits non-zero if anything is unconnected
python3 widen.py                     # power tracks to 0.5 mm where DRC allows
python3 stitch.py && python3 stitch.py --islands
python3 via_fix.py --apply && python3 via_fix.py   # vias of EVERY net vs pad mask openings (since rev 3 round 3); must report 0. --apply moves GND vias only
python3 gndcheck.py                  # run from this directory
python3 dfm_post.py                  # copper round D1/D3
python3 audit.py
python3 fab.py                       # clears fab/ (keeping size-comparison.png) and writes the 1:1 PDF; regenerate the schematic after
python3 schematic.py
kicad-cli pcb drc wiegand-bridge-lite.kicad_pcb
python3 verify.py                    # everything above plus the cross-checks; must end ALL CHECKS PASSED
python3 freeze.py save               # record the copper in routing.json
```

`route.py` keeps rule areas (the antenna keep-out) through routing and exits non-zero if anything is
left unconnected; re-run it from `build_pcb.py` until it exits 0.

**Space parts by pad extents, not courtyards.** KiCad's 0603 courtyard is 3.0 × 1.5 mm (generous)
while the EasyEDA footprints' courtyards stop short of their pad ends (the SMA, SOT-23 and TSOT pads
run up to 0.9 mm past them), so a courtyard check passed three placements whose pads overlapped and
whose routes failed on exactly those pads. `padgap.py` is the check; the remaining
`courtyards_overlap` DRC warnings are accepted (pads ≥ 0.25 mm apart; `verify.py` checks each pair):
count them from DRC, not from here.
`route.py` also pre-routes the USB-C's VBUS pad pair, which Freerouting never joins.

## Ordering at JLCPCB

Upload `fab/wiegand-bridge-lite-gerbers.zip`, choose PCB Assembly (top side), then upload the BOM
and CPL. **Check every polarised part's rotation in the CPL previewer** — the three LEDs, the
diodes (pad 1 = cathode on every SMA and SOD-123 part, except D2, which is bidirectional), the ICs, the module, the
USB-C. The terminal J3 is through-hole: either add JLCPCB's THT assembly or leave it off the BOM
and solder it by hand. The mating plug (KF2EDGK-3.5-8P) is not on the BOM; buy it separately.

# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Mechanical and current-capacity audit of the routed board -- the checks KiCad DRC does not make.

1. Body clashes: every pair of footprints whose body outlines (F.Fab, else courtyard, else silkscreen)
   come within 0.3 mm, so a malformed courtyard (K1's) cannot hide a clash.
2. Narrowest track on every net that carries real current, against the width it needs.
3. Parts (bodies) and top-side pads inside an M3 screw-head keep-out (4.0 mm radius from each hole centre).
4. (the full board's OLED-cover check; no screen here)
5. Tracks within 3 mm of the ESP32 antenna's board edge (the copper-free strip under the antenna
   itself is a rule area, checked by verify.py section 11).
6. Silkscreen legibility (the rev 10 full boards' labels were "blocked or overcrowded"): every silk
   text against other texts, pads (the mask opening clips it), other parts' silk outlines, fitted
   parts' bodies (hidden once assembled) and the board edge. KiCad's DRC checks none of the last
   three, and its silk_overlap is flooded by connector outlines.

    python3 audit.py            # all sections (on the routed board)
    python3 audit.py --silk     # section 6 only; works on the unrouted board straight from build_pcb.py
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import PARTS  # noqa: E402

ToMM = pcbnew.ToMM
board = pcbnew.LoadBoard(os.path.join(HERE, "wiegand-bridge-lite.kicad_pcb"))
fitted = {ref for ref, _, _, lcsc, _ in PARTS if lcsc}

# nominal heights (mm) of the tall or bulky parts; everything else is <= ~2.5 mm
TALL = {"J3": 8.5, "L1": 4.0, "U1": 2.4, "SW1": 4.3, "SW2": 4.3, "J1": 3.3, "F1": 2.5}


def _bb(item):
    bb = item.GetBoundingBox()
    return (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))


def _union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def body(fp):
    """Bounding box of the body: fab outline if present, else courtyard, else silkscreen.
    Solder jumpers (JP) and test pads are judged by their pads (their graphics are not a body).
    Boxes are combined as plain numbers: BOX2I.Merge on SWIG temporaries corrupted the heap."""
    if fp.GetReference().startswith("JP"):
        return _union([_bb(p) for p in fp.Pads()])
    for layer in (pcbnew.F_Fab, pcbnew.F_CrtYd, pcbnew.F_SilkS):
        boxes = [_bb(g) for g in fp.GraphicalItems() if g.GetLayer() == layer and g.GetClass() == "PCB_SHAPE"]
        if boxes:
            u = _union(boxes)
            if u[2] > u[0] and u[3] > u[1]:
                return u
    bb = fp.GetBoundingBox(False)
    return (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))


def gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    overlap = (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
    return -1.0 if overlap else (dx ** 2 + dy ** 2) ** 0.5


fps = [f for f in board.GetFootprints() if not f.GetReference().startswith(("H", "TP"))]
bodies = {f.GetReference(): body(f) for f in fps}
oled = (0, 0, 0, 0)                  # no screen on the lite board
STATUS_LEDS = ()
STATUS_LABELS = ()


def silk_audit():
    """Section 6. Returns the number of problems."""
    print("\n== 6. silkscreen text: clear of texts (0.25), pads (0.2), outlines (0.15), fitted bodies, edge (0.5)")
    F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
    cu = {F: pcbnew.F_Cu, B: pcbnew.B_Cu}
    texts = [(t.GetText(), t.GetLayer(), _bb(t)) for t in board.GetDrawings()
             if t.GetClass() == "PCB_TEXT" and t.GetLayer() in (F, B)]
    outlines = {F: [], B: []}           # (ref, box) per silk primitive; rectangles split into edges
    for f in board.GetFootprints():
        for g in f.GraphicalItems():
            if g.GetClass() != "PCB_SHAPE" or g.GetLayer() not in (F, B):
                continue
            if g.GetShape() in (pcbnew.SHAPE_T_RECT, pcbnew.SHAPE_T_POLY):
                c = [(ToMM(p.x), ToMM(p.y)) for p in g.GetCorners()]
                for a, b in zip(c, c[1:] + c[:1]):
                    outlines[g.GetLayer()].append((f.GetReference(), (min(a[0], b[0]), min(a[1], b[1]),
                                                                       max(a[0], b[0]), max(a[1], b[1]))))
            else:
                outlines[g.GetLayer()].append((f.GetReference(), _bb(g)))
    x0, y0, x1, y1 = _bb(next(d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts))
    for d in board.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            e = _bb(d)
            x0, y0, x1, y1 = min(x0, e[0]), min(y0, e[1]), max(x1, e[2]), max(y1, e[3])
    probs = 0
    for i, (s, L, bx) in enumerate(texts):
        out = set()
        for j, (s2, L2, b2) in enumerate(texts):
            if j != i and L2 == L and gap(bx, b2) < 0.25:
                out.add(f"text '{s2}'")
        for f in board.GetFootprints():
            ref = f.GetReference()
            for p in f.Pads():
                if p.IsOnLayer(cu[L]) and gap(bx, _bb(p)) < 0.2:
                    out.add(f"pad {ref}.{p.GetNumber()}")
            if ref in fitted and f.GetLayer() == cu[L] and not ref.startswith(("JP", "TP")) \
                    and gap(bx, bodies.get(ref, body(f))) < 0:
                out.add(f"under {ref}")
        for ref, ob in outlines[L]:
            if gap(bx, ob) < 0.15:
                out.add(f"outline {ref}")
        if bx[0] < x0 + 0.5 or bx[1] < y0 + 0.5 or bx[2] > x1 - 0.5 or bx[3] > y1 - 0.5:
            out.add("board edge")
        if s in STATUS_LABELS and L == F and gap(bx, oled) < 0:
            out.add("under the OLED")
        if out:
            probs += 1
            print(f"   {'F' if L == F else 'B'} {chr(39) + s + chr(39):26s} {', '.join(sorted(out))}")
    for ref in STATUS_LEDS:
        if ref in bodies and gap(bodies[ref], oled) < 0:
            probs += 1
            print(f"   {ref}: status LED under a plugged-in OLED {tuple(round(v, 1) for v in oled)}")
    print(f"   {probs} problems in {len(texts)} texts")
    return probs


if "--silk" in sys.argv:
    sys.exit(1 if silk_audit() else 0)

print("== 1. body clashes (gap < 0.3 mm; 'overlap' = bodies intersect)")
n = 0
refs = sorted(bodies)
for i, a in enumerate(refs):
    for b in refs[i + 1:]:
        g = gap(bodies[a], bodies[b])
        if g < 0.3 and (a in TALL or b in TALL):
            n += 1
            print(f"   {a:4s} / {b:4s}  {'OVERLAP' if g < 0 else f'{g:.2f} mm'}"
                  f"   ({'fitted' if a in fitted else 'not fitted'} / {'fitted' if b in fitted else 'not fitted'})")
print(f"   {n} near or overlapping pairs involving tall parts")

print("\n== 2. narrowest track per current-carrying net")
NEED = {  # amps worst case -> width needed at 1 oz, ~10 C rise, outer layer (IPC-2221 approx)
    "+VIN_RAW": 0.5, "+VIN_F": 0.5, "+VIN": 0.5, "U2_SW": 0.8, "VBUS": 0.6, "+3V3": 0.6}


def width_for(amps):            # IPC-2221 external, 10 C rise, 35 um copper
    area_mil2 = (amps / (0.048 * 10 ** 0.44)) ** (1 / 0.725)
    return area_mil2 / 1.378 * 0.0254   # mils wide -> mm


widths = {}
for t in board.GetTracks():
    if t.GetClass() == "PCB_VIA":
        continue
    w = ToMM(t.GetWidth())
    widths.setdefault(t.GetNetname(), []).append((w, ToMM(t.GetLength())))
for net, amps in NEED.items():
    tr = widths.get(net, [])
    if not tr:
        print(f"   {net:10s} no tracks (pour/pads only)")
        continue
    wmin = min(w for w, _ in tr)
    narrow = sum(L for w, L in tr if w < width_for(amps))
    flag = "OK" if wmin >= width_for(amps) else f"NARROW: {narrow:.1f} mm below {width_for(amps):.2f}"
    print(f"   {net:10s} {amps:4.1f} A  min {wmin:.2f} mm  needs {width_for(amps):.2f} mm  {flag}")

print("\n== 3. M3 screw-head keep-out (4.0 mm radius)")
holes = [f for f in board.GetFootprints() if f.GetReference().startswith("H")]
for h in holes:
    hc = (ToMM(h.GetPosition().x), ToMM(h.GetPosition().y))
    for ref, bx in bodies.items():
        cx = min(max(hc[0], bx[0]), bx[2])
        cy = min(max(hc[1], bx[1]), bx[3])
        d = ((cx - hc[0]) ** 2 + (cy - hc[1]) ** 2) ** 0.5
        if d < 4.0:
            print(f"   {h.GetReference()} @ {hc}: {ref} body {d:.1f} mm from centre")
    # rev 3 audit round 1 (G7): exposed copper too, not only bodies. An M3 washer (3.5 mm radius) on
    # H2 would have sat on D3's +VIN joint (3.1 mm), with D3's body 4.08 mm away and this check passing.
    # Every pad on the screw's side (the top: the head and washer sit there) within 4.0 mm of the centre.
    for fp in board.GetFootprints():
        if fp.GetReference() == h.GetReference():
            continue
        for p in fp.Pads():
            if not p.IsOnLayer(pcbnew.F_Cu):
                continue
            poly = p.GetEffectivePolygon(pcbnew.F_Cu)
            d = ToMM(int(poly.SquaredDistance(h.GetPosition()) ** 0.5))
            if d < 4.0:
                print(f"   {h.GetReference()} @ {hc}: {fp.GetReference()} pad {p.GetNumber()} ({p.GetNetname()}) "
                      f"{d:.2f} mm from centre")
    # rev 3 audit round 2 (G2): and every non-GND track and zone fill on F.Cu: D3's +VIN pour reached
    # 2.51 mm from H2 while the pad check passed. (GND under a washer is harmless.)
    for t in board.GetTracks():
        if t.GetLayer() != pcbnew.F_Cu or t.GetNetname() == "GND" or t.GetClass() == "PCB_VIA":
            continue
        ps = pcbnew.SHAPE_POLY_SET()
        t.TransformShapeToPolygon(ps, pcbnew.F_Cu, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
        d = ToMM(int(ps.SquaredDistance(h.GetPosition()) ** 0.5))
        if d < 4.0:
            print(f"   {h.GetReference()} @ {hc}: track {t.GetNetname()} {d:.2f} mm from centre")
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() == "GND" or not z.IsOnLayer(pcbnew.F_Cu):
            continue
        fill = z.GetFilledPolysList(pcbnew.F_Cu)
        if fill.OutlineCount():
            d = ToMM(int(fill.SquaredDistance(h.GetPosition()) ** 0.5))
            if d < 4.0:
                print(f"   {h.GetReference()} @ {hc}: zone {z.GetZoneName() or z.GetNetname()} fill {d:.2f} mm from centre")

print("\n== 4. (no screen on the lite board)")

print("\n== 5. copper within 3 mm of the ESP32 antenna's board edge")
u1 = board.FindFootprintByReference("U1")
ux = ToMM(u1.GetPosition().x)
ant = (ux - 9.0 - 3.0, 100.0, ux + 9.0 + 3.0, 103.0)   # rev 3: the C6-WROOM-1 is 18.0 wide
hits = set()
zone = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(ant[0]), pcbnew.FromMM(ant[1])),
                    pcbnew.VECTOR2L(pcbnew.FromMM(ant[2] - ant[0]), pcbnew.FromMM(ant[3] - ant[1])))
for t in board.GetTracks():          # the track itself, not its bounding box (rev 11: a diagonal's box
    if t.HitTest(zone, False, 0):    # reached into the zone while the track passed 1.4 mm outside it)
        hits.add(t.GetNetname())
print(f"   tracks in {ant}: {sorted(hits) or 'none'}  (the strip under the antenna is a keep-out: verify.py 11)")

silk_audit()

# Lite rev 2 (from the full board's audit round 3, where a re-route ran a GPIO 0.205 mm past six
# field-terminal pins). Every through-hole pin JLC solders (a part with an LCSC number)
# must have other-net tracks, vias and other parts' pads >= THT_GAP away (scope: see UNFITTED); the pour is held off by the
# .kicad_dru rule. Polygon test, not SHAPE.GetClearance (which reports a gap for overlapping shapes).
THT_GAP = 0.4
# Rev 2 held J1.14 to a 0.30 mm floor against the S3-MINI-1's bottom pads. Rev 3 audit round 6 (G2): on
# the C6-WROOM-1 J1.14's nearest U1 pad is 1.68 mm away, so the exception only weakened the check. Gone.
THT_ALLOW = {}
print(f"\n== 7. other-net copper within {THT_GAP} mm of a soldered through-hole pin, or of a hand-bridged SMD pad (pour too)")
tht_bad = 0
others = [t for t in board.GetTracks()] + [p for p in board.GetPads()]
# Every plated through-hole pin someone solders: JLC's and the hand-fitted ones (J14, J8 on the full
# board; round 4 found the LCSC-field test skipped them). Only the documented not-fitted parts are out.
UNFITTED = set()
for fp in board.GetFootprints():
    if fp.GetReference() in UNFITTED:
        continue
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            grown = pcbnew.SHAPE_POLY_SET()
            pad.TransformShapeToPolygon(grown, L, pcbnew.FromMM(THT_GAP - 0.01), pcbnew.FromMM(0.005),   # 10 um: polygon error
                                       pcbnew.ERROR_OUTSIDE)
            floors = {o: pcbnew.SHAPE_POLY_SET() for (r, n, o), g in THT_ALLOW.items() if (r, n) == (fp.GetReference(), pad.GetNumber())}
            for (r, n, o), g in THT_ALLOW.items():
                if o in floors:
                    pad.TransformShapeToPolygon(floors[o], L, pcbnew.FromMM(g), pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
            box = pad.GetBoundingBox().GetInflated(pcbnew.FromMM(THT_GAP + 1))
            for o in others:
                if (o.GetNetCode() == pad.GetNetCode() and pad.GetNetCode() > 0) or not o.IsOnLayer(L):
                    continue
                if isinstance(o, pcbnew.PAD) and o.GetParentFootprint() == fp:
                    continue
                if not o.GetBoundingBox().Intersects(box):
                    continue
                poly = pcbnew.SHAPE_POLY_SET()
                o.TransformShapeToPolygon(poly, L, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                oref = o.GetParentFootprint().GetReference() if isinstance(o, pcbnew.PAD) else None
                poly.BooleanIntersection(floors.get(oref, grown))
                if poly.Area() > 0:
                    tht_bad += 1
                    what = (f"{o.GetParentFootprint().GetReference()}.{o.GetNumber()}" if isinstance(o, pcbnew.PAD)
                            else "via" if o.GetClass() == "PCB_VIA" else "track")
                    print(f"   THT CLEARANCE {fp.GetReference()}.{pad.GetNumber()} ({pad.GetNetname()}) "
                          f"{board.GetLayerName(L)}: {what} [{o.GetNetname()}]")
# rev 3 audit round 4 (G1): the hand-bridged SMD jumper too, pour included. The .kicad_dru rule held pour
# off through-hole pins only, and JP2 sat 0.25 mm from the back GND pour. Nets of the jumper's own pads
# don't count: bridging joins them anyway.
# Round 6 (G2, optional): every SMD part fitted by hand (no LCSC number in netlist.py), not a fixed list
sys.path.insert(0, HERE)
from netlist import PARTS  # noqa: E402
HAND_SMD = tuple(ref for ref, _fp, _v, lcsc, _pads in PARTS if lcsc is None and not ref.startswith("H")
                 and all(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in board.FindFootprintByReference(ref).Pads()))
print(f"   hand-fitted SMD parts checked: {', '.join(HAND_SMD) or 'none'}")
for ref in HAND_SMD:
    fp = board.FindFootprintByReference(ref)
    own = {p.GetNetCode() for p in fp.Pads()}
    for pad in fp.Pads():
        L = pcbnew.B_Cu if pad.IsOnLayer(pcbnew.B_Cu) else pcbnew.F_Cu
        # round 5 (G1): the pad grown by THT_GAP, intersected with each object, as the THT check above does;
        # measuring from the pad's vertices missed copper 0.34-0.40 mm from the middle of an edge
        grown = pcbnew.SHAPE_POLY_SET()
        pad.TransformShapeToPolygon(grown, L, pcbnew.FromMM(THT_GAP - 0.01), pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
        near = []
        for o in others:
            if o.GetNetCode() in own or not o.IsOnLayer(L) or (isinstance(o, pcbnew.PAD) and o.GetParentFootprint() == fp):
                continue
            poly = pcbnew.SHAPE_POLY_SET()
            o.TransformShapeToPolygon(poly, L, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
            near.append((poly, o.GetNetname()))
        for z in board.Zones():
            if not z.GetIsRuleArea() and z.IsOnLayer(L) and z.GetNetCode() not in own:
                near.append((pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(L)), z.GetNetname() + " pour"))
        for poly, what in near:
            if not poly.OutlineCount():
                continue
            hit = pcbnew.SHAPE_POLY_SET(poly)
            hit.BooleanIntersection(grown)
            if hit.Area() > 0:
                tht_bad += 1
                print(f"   HAND-SOLDER CLEARANCE {ref}.{pad.GetNumber()} ({pad.GetNetname()}) {board.GetLayerName(L)}: "
                      f"{what} within {THT_GAP} mm")
print(f"   {tht_bad} problems")

# rev 3 audit round 2 (S1): every IC's bypass capacitor within BYPASS_MAX mm of track of its supply pin.
# C37 sat 44 mm of track from U9 pin 8 (12.9 mm away, on the far side), and C41/C44/C16 15-33 mm, with
# every other check passing. Shortest path over the net's tracks and vias (pads join what lies on them).
BYPASS_MAX = 5.0
BYPASS = (("U1", "2", "C11"), ("U2", "3", "C2"), ("U9", "8", "C37"), ("U11", "5", "C41"),
          ("U4", "5", "C16"), ("U3", "6", "C44"))
print(f"\n== 8. IC supply pin to its bypass capacitor, track length (<= {BYPASS_MAX} mm)")
import heapq
from collections import defaultdict
bp_bad = 0
for ic, pin, cap in BYPASS:
    src = [p for p in board.FindFootprintByReference(ic).Pads() if p.GetNumber() == pin][0]
    dst = [p for p in board.FindFootprintByReference(cap).Pads() if p.GetNetname() == src.GetNetname()][0]
    net = src.GetNetname()
    G = defaultdict(list)
    pts = set()
    for t in board.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            k = (q.x, q.y, "via")
            for L in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
                G[k].append(((q.x, q.y, L), 0.0)); G[(q.x, q.y, L)].append((k, 0.0))
            pts |= {(q.x, q.y, L) for L in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")}
        else:
            L = board.GetLayerName(t.GetLayer())
            a_, b_ = (t.GetStart().x, t.GetStart().y, L), (t.GetEnd().x, t.GetEnd().y, L)
            G[a_].append((b_, ToMM(t.GetLength()))); G[b_].append((a_, ToMM(t.GetLength())))
            pts |= {a_, b_}

    def on(pad):
        return [n for n in pts if pad.IsOnLayer(board.GetLayerID(n[2])) and pad.HitTest(pcbnew.VECTOR2I(n[0], n[1]))]
    S, D = on(src), set(on(dst))
    dist = {n: 0.0 for n in S}
    q = [(0.0, n) for n in S]
    while q:
        dd, n = heapq.heappop(q)
        if dd > dist.get(n, 1e9) or n in D:
            continue
        for m, w in G[n]:
            if dd + w < dist.get(m, 1e9):
                dist[m] = dd + w
                heapq.heappush(q, (dd + w, m))
    L_ = min((dist[n] for n in D if n in dist), default=float("inf"))
    flag = "OK" if L_ <= BYPASS_MAX else "BYPASS FAR"
    bp_bad += flag != "OK"
    print(f"   {ic}.{pin} -> {cap}: {L_:.1f} mm  {flag}")
print(f"   {bp_bad} problems")
sys.exit(1 if tht_bad or bp_bad else 0)

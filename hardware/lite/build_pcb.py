# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Build wiegand-bridge-lite.kicad_pcb from netlist.py + placement.py (unrouted).

Run with the system python3 (KiCad 9's pcbnew module). Routing is a separate step (route.py).
A trimmed copy of ../build_pcb.py (same stack, netclasses and outline code; its
labels() rewritten for this board's parts).
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import FP, PARTS, STD  # noqa: E402
from placement import BOARD, PLACE, HOLES  # noqa: E402
from vendor.edgecoil_pcb.silk import trim_silk  # noqa: E402  (rev 3 audit round 1, G10)

OUT = os.path.join(HERE, "wiegand-bridge-lite.kicad_pcb")
mm = pcbnew.FromMM

POWER = {"VBUS"}
# Input and switch-node nets. The full board routes these at 1.0 mm on the outer layers only, for
# 2 A at 36 V; this board draws ~0.15 A at 12 V (0.5 A from USB), so 0.5 mm on any layer is plenty
# (IPC-2221: 0.5 A needs ~0.2 mm outer, ~0.4 mm inner at 0.5 oz). At 1.0 mm outer-only the first
# route left 21 connections unrouted in the left-edge input column (2026-10-21).
HICUR = {"+VIN_RAW", "+VIN_F", "+VIN", "U2_SW"}
RELAY = set()
MID = {"+3V3", "GND"}


def lib_path(lib):
    return os.path.join(HERE, "lib", "wb.pretty") if lib == "wb" else os.path.join(STD, lib + ".pretty")


def text(board, s, x, y, size=0.8, rot=0, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    size = max(size, 1.0)                 # JLCPCB minimum legible silkscreen height (DFM review)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(rot)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)
    return t


def text_from(board, s, x, edge, side, size=0.8, rot=90, layer=pcbnew.F_SilkS):
    """A label whose top (side="top") or bottom (side="bottom") edge sits at y = `edge`."""
    t = text(board, s, x, edge, size, rot, layer)
    bb = t.GetBoundingBox()
    dy = mm(edge) - (bb.GetTop() if side == "top" else bb.GetBottom())
    t.Move(pcbnew.VECTOR2I(0, dy))
    return t


def silk_top(board, ref):
    fp = board.FindFootprintByReference(ref)
    return min(pcbnew.ToMM(g.GetBoundingBox().GetTop()) for g in fp.GraphicalItems()
               if g.GetClass() == "PCB_SHAPE" and g.GetLayer() == pcbnew.F_SilkS)


def pad_xy(board, ref, num):
    for p in board.FindFootprintByReference(ref).Pads():
        if p.GetNumber() == num:
            return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
    raise KeyError((ref, num))


TERMINAL = ("12V", "GND", "D0", "D1", "LED", "BEEP", "A", "B")


def logo(board, cx, cy, width, layer=pcbnew.B_SilkS, src="edgecoil-mark.geojson"):
    """The edgecoil mark (art/ is ../wiegand-bridge/art): one polygon per feature, scaled to `width`
    mm, centred at (cx, cy), mirrored on the back so it reads correctly."""
    import json
    feats = [f["geometry"]["coordinates"] for f in json.load(open(os.path.join(HERE, "art", src)))["features"]]
    xs = [p[0] for g in feats for p in g[0]]
    ys = [p[1] for g in feats for p in g[0]]
    k = width / (max(xs) - min(xs))
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    flip = -1 if layer == pcbnew.B_SilkS else 1

    def pt(p):                         # potrace y is up; board y is down
        return mm(cx + flip * (p[0] - mx) * k), mm(cy - (p[1] - my) * k)
    for g in feats:
        ps = pcbnew.SHAPE_POLY_SET()
        ps.NewOutline()
        for p in g[0]:
            ps.Append(*pt(p))
        for ring in g[1:]:
            ps.NewHole()
            for p in ring:
                ps.Append(*pt(p), 0, ps.HoleCount(0) - 1)
        ps.Fracture()
        sh = pcbnew.PCB_SHAPE(board)
        sh.SetShape(pcbnew.SHAPE_T_POLY)
        sh.SetPolyShape(ps)
        sh.SetFilled(True)
        sh.SetLayer(layer)
        sh.SetWidth(0)
        board.Add(sh)
    return (max(ys) - min(ys)) * k


def labels(board):
    """Silkscreen a wiring legend: terminal pins, buttons, LEDs, the termination jumper, title.
    Every label is held clear of pads, outlines, fitted parts and other text -- `audit.py --silk`."""
    x0, y0, w, h = BOARD
    top = silk_top(board, "J3")
    # "LED" and "BEEP" at 1.0 mm would touch on a 3.5 mm pitch: nudged apart
    DX = {"LED": -0.35, "BEEP": 0.35}
    for num, name in enumerate(TERMINAL, 1):      # one row above the terminal body
        px, py = pad_xy(board, "J3", str(num))
        text_from(board, name, px + DX.get(name, 0), top - 0.2, "bottom", 1.0, 0)
    f = board.FindFootprintByReference("SW1").GetPosition()
    text_from(board, "BOOT", pcbnew.ToMM(f.x), silk_top(board, "SW1") - 0.2, "bottom", 1.0, 0)
    f = board.FindFootprintByReference("SW2").GetPosition()
    text(board, "RESET", pcbnew.ToMM(f.x) - 4.5, pcbnew.ToMM(f.y) + 3.75, 1.0, 0)   # below, between C2 and C16 (rev 3 r2: 1.5 mm left)
    for ref, name in (("D7", "PWR"), ("D8", "FAULT"), ("D23", "OK")):   # vertical, right of each LED
        f = board.FindFootprintByReference(ref).GetPosition()
        dy = -1.0 if name == "OK" else 0.0     # rev 3 r2: clear of C41 (beside U11's VCC)
        text(board, name, pcbnew.ToMM(f.x) + 3.4, pcbnew.ToMM(f.y) + dy, 1.0, 90)
    f = board.FindFootprintByReference("JP2").GetPosition()
    text(board, "TERM", pcbnew.ToMM(f.x), pcbnew.ToMM(f.y) - 2.6, 1.0, 0, pcbnew.B_SilkS)
    f = board.FindFootprintByReference("J1").GetPosition()
    text(board, "USB", pcbnew.ToMM(f.x) - 0.5, pcbnew.ToMM(f.y), 1.0, 90, pcbnew.B_SilkS)
    # rev 3 audit round 1 (G8): back silk is via-free, so the art moved off the board's main routing
    # channel. Rev 2's 18 mm mark and three-line title sat behind the buttons, buffers and line cells,
    # and with no vias allowed there four of four reroutes left 1-3 connections open. Now the mark is
    # 9 mm behind the module (only its pad escapes route there, at its edges) and the title is two
    # lines in the strip behind the terminal block, below the pins, where nothing needs a via.
    logo(board, 136.0, 113.0, 9.0)
    ty = pad_xy(board, "J3", "1")[1]
    text(board, "WIEGAND BRIDGE LITE  rev 3", 117.5, ty + 3.1, 1.0, 0, pcbnew.B_SilkS)
    text(board, "2026-11  wiegand.edgecoil.dev", 117.5, ty + 5.2, 1.0, 0, pcbnew.B_SilkS)
    for num, name in enumerate(TERMINAL, 1):      # the legend again on the back, under each pin
        px, py = pad_xy(board, "J3", str(num))
        text(board, name, px + DX.get(name, 0), py - 2.3, 1.0, 0, pcbnew.B_SilkS)


def main():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)           # as the full board: SIG / GND plane / SIG+power / SIG
    board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)   # plane layer: the router keeps signals off it
    ds = board.GetDesignSettings()
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_ViasMinSize = mm(0.5)
    ds.m_MinThroughDrill = mm(0.3)
    ds.m_CopperEdgeClearance = mm(0.5)
    ds.m_HoleClearance = mm(0.25)
    ns = ds.m_NetSettings
    default = ns.GetDefaultNetclass()
    # Signals: 0.2 mm / 0.15 mm (JLCPCB 4-layer allows 0.09 / 0.09). The full board's 0.25 / 0.2 left
    # 23 connections unrouted here: the SOT-23 and SM712 pad gaps in the cell columns are 0.42 mm.
    default.SetClearance(mm(0.15))
    default.SetTrackWidth(mm(0.2))
    default.SetViaDiameter(mm(0.6))
    default.SetViaDrill(mm(0.3))
    for name, width, via, drill, clr in (("Power", 0.5, 0.6, 0.3, 0.2), ("Mid", 0.3, 0.6, 0.3, 0.2),
                                         ("HiCur", 0.5, 0.6, 0.3, 0.2)):
        nc = pcbnew.NETCLASS(name)
        nc.SetClearance(mm(clr))
        nc.SetTrackWidth(mm(width))
        nc.SetViaDiameter(mm(via))
        nc.SetViaDrill(mm(drill))
        ns.SetNetclass(name, nc)

    nets = {}

    def net(name):
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            nets[name] = ni
        return nets[name]

    for ref, fpkey, value, lcsc, pads in PARTS:
        lib, name = FP[fpkey]
        fp = pcbnew.FootprintLoad(lib_path(lib), name)
        assert fp is not None, (ref, lib, name)
        fp.SetReference(ref)
        fp.SetValue(value)
        for f in fp.GetFields():
            if not f.IsReference():
                f.SetVisible(False)
        fp.Reference().SetLayer(pcbnew.F_Fab)
        fp.Reference().SetPosition(fp.GetPosition())
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
        fp.Reference().SetTextThickness(mm(0.09))
        for f in list(fp.GetFields()):
            if f.GetName() == "LCSC Part":
                fp.RemoveField(f.GetName())
        if lcsc:
            fp.SetField("LCSC", lcsc)
            fp.GetFieldByName("LCSC").SetVisible(False)
        else:
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        padnums = {p.GetNumber() for p in fp.Pads()}
        missing = set(pads) - padnums
        assert not missing, (ref, missing, padnums)
        for p in fp.Pads():
            n = pads.get(p.GetNumber())
            if n:
                p.SetNet(net(n))
        x, y, rot, side = PLACE.get(ref, (BOARD[0] + 20, BOARD[1] + 5, 0, "F"))
        board.Add(fp)
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.SetOrientationDegrees(rot)
        fp.Reference().SetPosition(fp.GetPosition())
        for g in fp.GraphicalItems():         # EasyEDA silk lines down to 0.06 mm: JLCPCB minimum is 0.15
            if g.GetClass() == "PCB_SHAPE" and g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) \
                    and 0 < g.GetWidth() < mm(0.15):
                g.SetWidth(mm(0.15))

    for name in nets:
        if name in HICUR:
            ns.SetNetclassPatternAssignment(name, "HiCur")
        elif name in POWER:
            ns.SetNetclassPatternAssignment(name, "Power")
        elif name in MID:
            ns.SetNetclassPatternAssignment(name, "Mid")

    # outline, rounded corners. rev 3: the top-right corner is 1 mm, not 3: the C6-WROOM-1's corner
    # GND pad (28) sits 0.7 mm from the right edge and 0.95 mm from the top, inside a 3 mm arc.
    x0, y0, w, h = BOARD
    rtl, rtr, rbr, rbl = 3.0, 1.0, 3.0, 3.0
    pts = [((x0 + rtl, y0), (x0 + w - rtr, y0)), ((x0 + w, y0 + rtr), (x0 + w, y0 + h - rbr)),
           ((x0 + w - rbr, y0 + h), (x0 + rbl, y0 + h)), ((x0, y0 + h - rbl), (x0, y0 + rtl))]
    for (a, b) in pts:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
        s.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)
    for r, cx, cy, sx, sy in ((rtl, x0 + rtl, y0 + rtl, -1, -1), (rtr, x0 + w - rtr, y0 + rtr, 1, -1),
                              (rbr, x0 + w - rbr, y0 + h - rbr, 1, 1), (rbl, x0 + rbl, y0 + h - rbl, -1, 1)):
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetCenter(pcbnew.VECTOR2I(mm(cx), mm(cy)))
        a.SetStart(pcbnew.VECTOR2I(mm(cx + sx * r), mm(cy)))
        a.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90 if sx * sy > 0 else -90, pcbnew.DEGREES_T), True)
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(mm(0.1))
        board.Add(a)

    # rev 3 audit round 1 (G10): footprint silk cut back 0.2 mm from every pad and 0.25 mm inside the
    # edge (the EasyEDA outlines ran onto D7/D8/D23/SW2/J1's pads; JLC's DFM flags under 0.18 mm).
    # Marks are kept whole and nudged, never cut. LOOK at the silk plot after any change here.
    # Parts with no orientation to mark: J1 (USB-C, symmetric, no pad "1") and the tact switches
    # (either way round). Their short strokes would be read as marks and get a pin-1 dot, or fail
    # for want of a spot, so they go to User.Comments first (not F.Fab: audit.py takes a part's Fab
    # drawing as its body, and the strokes alone made SW1/SW2 look 0.15 mm apart).
    for ref in ("J1", "SW1", "SW2"):
        for g in list(board.FindFootprintByReference(ref).GraphicalItems()):
            bb = g.GetBoundingBox()
            if g.GetLayer() == pcbnew.F_SilkS and max(bb.GetWidth(), bb.GetHeight()) < mm(1.5):
                g.SetLayer(pcbnew.Cmts_User)
    trim_silk(board, BOARD[2], BOARD[3], order_free=True)
    # rev 3 audit round 2 (G3): EasyEDA's circle on D7/D23 (C2297, pad 1 = ANODE) contradicted every
    # other diode mark on the board (cathode); their chamfered outlines already mark the cathode end.
    # L1 is non-polar: trim_silk's pin-1 dot there meant nothing.
    for ref in ("D7", "D23", "L1"):
        for g in board.FindFootprintByReference(ref).GraphicalItems():
            if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_CIRCLE:
                g.SetLayer(pcbnew.Cmts_User)
    # D8's pin-1 circle (EasyEDA's, beyond pad 1) sat in the FAULT label once trim_silk nudged it off pad 1: re-centred at x + 2.15 (0.15 clear of the label).
    for g in board.FindFootprintByReference("D8").GraphicalItems():
        if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_CIRCLE:
            c = g.GetCenter()
            g.Move(pcbnew.VECTOR2I(mm(PLACE["D8"][0] + 2.15) - c.x, 0))
    labels(board)
    back_silk_via_free(board)
    antenna_keepout(board)
    j1_shell_keepout(board)
    pcbnew.SaveBoard(OUT, board)
    write_dru()
    print("saved", OUT, len(PARTS), "footprints", len(nets), "nets")


# rev 3: the C6-WROOM-1 overhangs the top edge with its antenna; the module's top-row GND pads start
# 0.97 mm below the edge, so the strip between them and the edge lies OVER the board. (Rev 2 had the
# S3-MINI-1, whose antenna area and pads 46-60 this comment used to describe.) Espressif wants no copper there on any
# layer: this rule area keeps the pours, tracks and vias out of the strip between the edge and those
# pads (their tops are at y = 100.97), the module's full width plus 1 mm each side. Found missing
# in the 2026-10-21 audit -- the plan called for it and the ground pours ran to the edge.
ANTENNA_KEEPOUT_DEPTH = 0.95     # mm below the top edge; the module's top-row pads start at 0.97


def write_dru():
    """rev 2 (audit round 2): pour held 0.4 mm off through-hole pads (J3's surge-exposed pins were at
    0.255 mm), as on the full board. The zone filler and kicad-cli DRC both honour it."""
    open(os.path.join(os.path.dirname(OUT), "wiegand-bridge-lite.kicad_dru"), "w").write(
        '(version 1)\n(rule "tht_pin_pour"\n  (condition "A.Type == \'Pad\' && A.Pad_Type == \'Through-hole\' && B.Type == \'Zone\'")\n'
        '  (constraint clearance (min 0.4mm)))\n'
        # rev 3 audit round 4 (G1): and off the hand-bridged jumper's SMD pads; the back GND pour sat 0.25 mm
        # from both pads of JP2, where an overreaching blob shorts RS485_A/B to GND
        '(rule "hand_smd_pad_pour"\n  (condition "A.Type == \'Pad\' && A.memberOfFootprint(\'JP2\') && B.Type == \'Zone\'")\n'
        '  (constraint clearance (min 0.4mm)))\n')


def j1_shell_keepout(board):
    """rev 2 (audit round 1): no F.Cu track under the USB-C's metal shell, beyond its pad row and the D+/D-
    vias; RS485_RO ran 9.5 mm there with only mask between it and the shell. Vias (GND stitching) stay
    allowed; verify.py 11b checks that no foreign net's track is under J1 at all."""
    j1 = board.FindFootprintByReference("J1")
    sig = [p for p in j1.Pads() if p.GetNetname() in ("USB_DP", "USB_DN", "CC1", "CC2")]
    x1 = pcbnew.ToMM(max(p.GetBoundingBox().GetRight() for p in sig)) + 0.93
    bb = j1.GetBoundingBox(False, False)
    x2, y1, y2 = BOARD[0] + BOARD[2], pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowCopperPour(False)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetZoneName("j1_shell")
    z.SetLayer(pcbnew.F_Cu)
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        z.AppendCorner(pcbnew.VECTOR2I(mm(x), mm(y)), -1)
    board.Add(z)


def back_silk_via_free(board, margin=0.25):
    """rev 3 audit round 1 (G8): no via under the back legend, title or mark. A tented via prints a dot
    in the silk; 31 did on rev 3 as first routed (most were stitch.py's 4 mm GND grid). One via-only
    rule area per text (its box) and per feature of the mark (its own outline), `margin` mm out, on
    every copper layer: tracks and pours stay allowed. Freerouting and stitch.py both honour them,
    and DRC flags any via a hand edit puts there."""
    for d in list(board.Drawings()):
        if d.GetLayer() != pcbnew.B_SilkS:
            continue
        ps = pcbnew.SHAPE_POLY_SET()
        if d.GetClass() == "PCB_TEXT":
            b = d.GetBoundingBox()
            ps.NewOutline()
            for x, y in ((b.GetLeft(), b.GetTop()), (b.GetRight(), b.GetTop()),
                         (b.GetRight(), b.GetBottom()), (b.GetLeft(), b.GetBottom())):
                ps.Append(x, y)
        else:
            d.TransformShapeToPolygon(ps, pcbnew.B_SilkS, 0, mm(0.01), pcbnew.ERROR_OUTSIDE)
            ps.Simplify()
        ps.Inflate(mm(margin), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.02))
        ps.Simplify()
        for k in range(ps.OutlineCount()):
            z = pcbnew.ZONE(board)
            z.SetIsRuleArea(True)
            z.SetDoNotAllowCopperPour(False)
            z.SetDoNotAllowTracks(False)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
            z.SetZoneName("silk_via_free")
            z.SetLayerSet(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()))
            o = ps.Outline(k)
            for i in range(o.PointCount()):
                z.AppendCorner(o.CPoint(i), -1)
            board.Add(z)


def antenna_keepout(board):
    u1 = board.FindFootprintByReference("U1")
    ux = pcbnew.ToMM(u1.GetPosition().x)
    x0, y0, w, h = BOARD
    x1, x2 = ux - 9.0 - 1.0, ux + 9.0 + 1.0     # rev 3: the C6-WROOM-1 body is 18.0 mm wide
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowCopperPour(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetZoneName("antenna_keepout")
    z.SetLayerSet(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()))
    pts = ((x1, y0 - 1.0), (x2, y0 - 1.0), (x2, y0 + ANTENNA_KEEPOUT_DEPTH), (x1, y0 + ANTENNA_KEEPOUT_DEPTH))
    z.AppendCorner(pcbnew.VECTOR2I(mm(pts[0][0]), mm(pts[0][1])), -1)
    for x, y in pts[1:]:
        z.AppendCorner(pcbnew.VECTOR2I(mm(x), mm(y)), -1)
    board.Add(z)
    return z


if __name__ == "__main__":
    main()

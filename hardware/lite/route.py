# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Route wiegand-bridge-lite.kicad_pcb: thermal vias, Freerouting, ground pours, fill.

Run after build_pcb.py, with the system python3 (KiCad 9 pcbnew). Needs Java 25 for Freerouting 2.4.1.
"""
import os
import subprocess
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "wiegand-bridge-lite.kicad_pcb")
WORK = os.environ.get("ROUTE_WORK", "/tmp")
os.makedirs(WORK, exist_ok=True)
JAVA = "/usr/lib/jvm/java-25-openjdk-amd64/bin/java"
FR = os.path.expanduser("~/.local/share/freerouting/freerouting-2.4.1.jar")
mm = pcbnew.FromMM


def via(board, x, y, net, d=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetLocked(True)
    v.SetPosition(pcbnew.VECTOR2I(x, y))
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetNet(net)
    board.Add(v)


EP_PADS = {str(n) for n in range(29, 38)}   # rev 3: U1 centre pads (the MINI-1 named all of them "GND")


def thermal_vias(board):
    gnd = board.FindNet("GND")
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref == "U1":
            # ESP32 EP is 9 pads on a 1.4 mm grid; put vias where four pads meet.
            ps = sorted({(p.GetPosition().x, p.GetPosition().y) for p in fp.Pads()
                         if p.GetNumber() in EP_PADS})   # rev 3, C6-WROOM-1: nine 0.8 mm centre pads, 1.25 mm grid
            xs = sorted({p[0] for p in ps})
            ys = sorted({p[1] for p in ps})
            for i in range(2):
                for j in range(2):
                    via(board, (xs[i] + xs[i + 1]) // 2, (ys[j] + ys[j + 1]) // 2, gnd)
            for p in fp.Pads():            # the centre pads (and their vias) join the pours solidly
                if p.GetNetname() == "GND" and p.GetNumber() in EP_PADS:
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        if ref in ():                       # no other exposed pads on the lite board
            ep = [p for p in fp.Pads() if p.GetNumber() in ("11", "9") and p.GetSize().x > mm(1)]
            for p in ep:
                c = p.GetPosition()
                sx, sy = p.GetSize().x, p.GetSize().y
                if fp.GetOrientationDegrees() % 180:
                    sx, sy = sy, sx
                nx = 2 if sx > mm(2.0) else 1     # U3 (1.65 mm): one column, so paste fits beside it
                ny = 3 if sy > mm(2.2) else 2
                for i in range(nx):
                    for j in range(ny):
                        ox = (i - (nx - 1) / 2) * sx / nx
                        oy = (j - (ny - 1) / 2) * sy / ny
                        via(board, int(c.x + ox), int(c.y + oy), gnd)


def track(board, pts, net, w, layer=pcbnew.F_Cu):
    n = board.FindNet(net)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
        t.SetWidth(mm(w))
        t.SetLayer(layer)
        t.SetNet(n)
        t.SetLocked(True)
        board.Add(t)


def preroute_usb(board):
    """The USB-C's two VBUS pads (A4B9, B4A9) sit 4.8 mm apart on the pad row with D+/D-/CC between
    them; Freerouting never joins them (rev 10 had the same hand route). J1 is rotated 90 with its
    mouth at the right edge, so the pads run along y at one x: a stub inboard (-x) from each pad,
    a via, and a B.Cu track between the vias."""
    j1 = {p.GetNumber(): p.GetPosition() for p in board.FindFootprintByReference("J1").Pads()}
    vbus = board.FindNet("VBUS")
    pts = []
    for num in ("A4B9", "B4A9"):
        px, py = pcbnew.ToMM(j1[num].x), pcbnew.ToMM(j1[num].y)
        track(board, [(px, py), (px - 1.12, py)], "VBUS", 0.4)
        via(board, mm(px - 1.12), mm(py), vbus)
        pts.append((px - 1.12, py))
    track(board, pts, "VBUS", 0.5, pcbnew.B_Cu)
    preroute_usb_data(board)
    buck_ground(board)
    buck_nodes(board)
    rs485_a(board)
    rs485_bus(board)
    bypass(board)
    fb_sense(board)
    rail_3v3(board)
    # rev 2: R87 (VBUS bleed) sits just above D3's VBUS pad; join them here, as Freerouting left R87
    # open in eight of eight attempts once the J1 shell keep-out was in
    r87 = {p.GetNumber(): p.GetPosition() for p in board.FindFootprintByReference("R87").Pads()}
    d3 = {p.GetNumber(): p.GetPosition() for p in board.FindFootprintByReference("D3").Pads()}
    track(board, [(pcbnew.ToMM(r87["1"].x), pcbnew.ToMM(r87["1"].y)),
                  (pcbnew.ToMM(d3["2"].x), pcbnew.ToMM(d3["2"].y))], "VBUS", 0.4)


def buck_ground(board):
    """rev 2 (audit round 1, S3): the AP63203's input loop closed through single vias and the In1 plane.
    Join U2's GND pin to C2's GND pad on F.Cu and give the pair two more vias, in the free strip between
    L1's switch pad, U2 and C2 (the datasheet asks for input capacitors close and well-viaed)."""
    gnd = board.FindNet("GND")
    u2 = {p.GetNumber(): p.GetPosition() for p in board.FindFootprintByReference("U2").Pads()}
    c2 = {p.GetNumber(): p.GetPosition() for p in board.FindFootprintByReference("C2").Pads()}
    T = pcbnew.ToMM
    px, py = T(u2["4"].x), T(u2["4"].y)
    cx, cy = T(c2["2"].x), T(c2["2"].y)
    track(board, [(px, py), (px + 2.25, py)], "GND", 0.4)
    track(board, [(cx, py), (cx, cy)], "GND", 0.4)
    for dx in (1.15, 2.25):
        via(board, mm(px + dx), mm(py), gnd)


def _pads(board, ref):
    T = pcbnew.ToMM
    return {p.GetNumber(): (T(p.GetPosition().x), T(p.GetPosition().y)) for p in board.FindFootprintByReference(ref).Pads()}


def rs485_bus(board):
    """rev 3 audit round 2 (G4): the bus through D19's pads before the surge resistors (THVD1420 10.1
    item 3: protection in the path, not on a branch). A: J3.7 diagonally up to D19.1, then on to R88.1.
    B: J3.8 on B.Cu up past D19 to a via above D19.2 (its A pad is in the way on F.Cu), down into
    D19.2, then on to R89.1."""
    j3, d19, r88, r89 = (_pads(board, r) for r in ("J3", "D19", "R88", "R89"))
    (x7, y7), (ax, ay), (bx, by) = j3["7"], d19["1"], d19["2"]
    track(board, [(x7, y7), (ax, y7 - (ax - x7)), (ax, ay), r88["1"]], "RS485_A", 0.25)
    vx, vy = bx, by - 1.35
    track(board, [j3["8"], (vx, vy)], "RS485_B", 0.25, pcbnew.B_Cu)
    via(board, mm(vx), mm(vy), board.FindNet("RS485_B"))
    track(board, [(vx, vy), (bx, by), r89["1"]], "RS485_B", 0.25)


def bypass(board):
    """rev 3 audit round 2 (S1): each IC's VCC pin straight to its bypass capacitor, which placement.py
    now puts on that pin's side (C37 was 44 mm of track from U9.8, C41 33 mm, C44 23-25, C16 15).
    audit.py section 8 checks the track distance on the finished board."""
    for ic, pins, cap in (("U9", ("8",), "C37"), ("U3", ("5", "6"), "C44")):
        u, c = _pads(board, ic), _pads(board, cap)
        track(board, [u[pins[-1]], c["1"]], "+3V3", 0.3)
        if len(pins) > 1:
            track(board, [u[pins[0]], u[pins[1]]], "+3V3", 0.3)
    # U4 and U11 (74LVC2G17, VCC = pin 5, top middle): the cap beside the part, the link up and over the
    # neighbouring pin (6 on U4, under SW2's body; 4 on U11). C41 also joins R4's +3V3 pad in the column.
    for ic, cap, dy in (("U4", "C16", 0.9), ("U11", "C41", 1.0)):
        u5, c1 = _pads(board, ic)["5"], _pads(board, cap)["1"]
        y = u5[1] - dy
        track(board, [u5, (u5[0], y), (c1[0], y), c1], "+3V3", 0.3)
    track(board, [_pads(board, "C41")["1"], _pads(board, "R4")["1"]], "+3V3", 0.3)


def rail_3v3(board):
    """rev 3 audit round 2 reroute: with C37 moved from beside R75 to U9 pin 8 (S1) and R88/R89 beside
    D19 (G4), the +3V3 group at the bottom right (U9, C37, U3, C44, D26, R75) never joined the rest:
    6 of 6 attempts stuck at the same connection. One link laid here: a via under R90's +3V3 pad (the
    nearest of the main group), In2 straight down to the routing band at y 133, along it to a via under
    R75's +3V3 pad. 0.3 mm (these parts draw a few mA; U9 up to ~60 mA driving a terminated bus)."""
    r90, r75 = _pads(board, "R90")["1"], _pads(board, "R75")["2"]
    net = board.FindNet("+3V3")
    ya, yb, yband = r90[1] + 1.1, r75[1] + 1.25, 133.0
    for (x, y), p in (((r90[0], ya), r90), ((r75[0], yb), r75)):
        via(board, mm(x), mm(y), net)
        track(board, [p, (x, y)], "+3V3", 0.3)
    # The next six attempts failed on other +3V3 joins (D26 -> U9; U4/U11 -> the module's group): the
    # net is a tree with no plane, so the rest of its distribution is laid here as well.
    xb = 137.65                                # the branch down to U9/U3, clear of the TERM legend's via-free box
    track(board, [(r90[0], ya), (r90[0], yband), (xb, yband), (r75[0], yband), (r75[0], yb)], "+3V3", 0.3,
          pcbnew.In2_Cu)
    # D26 (the line pull-ups' feed) round its NC pad to the via under R75
    d26 = _pads(board, "D26")["1"]
    track(board, [d26, (145.1, d26[1]), (145.1, yb), (r75[0], yb)], "+3V3", 0.3)
    # U3/C44 and U9/C37: C44 -> along y 145.4 below U9 -> U9 pin 8; a via on it to the In2 branch
    c44, u98 = _pads(board, "C44")["1"], _pads(board, "U9")["8"]
    yc = 145.4
    track(board, [c44, (c44[0] + (yc - c44[1]), yc), (xb, yc), (u98[0], yc), u98], "+3V3", 0.3)
    via(board, mm(xb), mm(yc), net)
    track(board, [(xb, yband), (xb, yc)], "+3V3", 0.3, pcbnew.In2_Cu)
    # Then six more attempts left the regulator and the module's column unjoined to this tree, so:
    # - the module's feed: from fb_sense's via at C4/C5 (the hub; the sense branch leaves the same via,
    #   so it still reads the output caps, ~1 mV of shared stub), In2 0.6 mm diagonally up and along
    #   y 104.5 to a via beside C11 at the module's supply pin (~19 mm, ~30 mOhm on 0.5 oz);
    # - the tree: a via beside R4's +3V3 pad, In2 down to the via under R90.
    c4, c5, c11 = _pads(board, "C4")["1"], _pads(board, "C5")["1"], _pads(board, "C11")["1"]
    hx, hy = c4[0] + 1.4, (c4[1] + c5[1]) / 2          # fb_sense's via
    ty = 104.5
    tx = c11[0] - 1.25
    track(board, [(hx, hy), (hx + (hy - ty), ty), (tx, ty)], "+3V3", 0.6, pcbnew.In2_Cu)
    via(board, mm(tx), mm(ty), net)
    track(board, [(tx, ty), c11], "+3V3", 0.5)
    # The column's +3V3 pads (C11, C12, R5, R4) alternate with other nets, so R5's was boxed in (5 of 6
    # attempts): a spine down the column's left side from that via into C41's +3V3 pad, stubs to C12, R5.
    c12, r5, c41 = _pads(board, "C12")["1"], _pads(board, "R5")["1"], _pads(board, "C41")["1"]
    track(board, [(tx, ty), (tx, 111.9), (tx, c41[1] - 0.3), c41], "+3V3", 0.3)   # split at the In2 drop
    for p in (c12, r5):
        track(board, [p, (tx, p[1])], "+3V3", 0.3)
    # The tree's drop to In2 sits on the spine between R5.1 and C41.1 (round 3, S1: it was beside R4.1 at
    # (123.1, 113.1), which round 2 had made the middle of C41's pad: a via in a paste pad). R4.1 is fed
    # through C41.1 (bypass()).
    qx, qy = tx, 111.9
    via(board, mm(qx), mm(qy), net)
    track(board, [(qx, qy), (qx, ya - 1.2), (r90[0], ya)], "+3V3", 0.3, pcbnew.In2_Cu)


def fb_sense(board):
    """rev 3 audit round 2 (G1): the divider's top (R91.1, C47.1) senses +3V3 at the output caps, not
    downstream. A via on the L1 -> C5 -> C4 run between C4 and C5 (beside SW2's pad 1), In2 down
    and diagonally to a via under C47.1 and one under R91.1. In2 lies under the In1 ground plane, away
    from the switch node; the sense carries only the divider's ~70 uA."""
    c4, c5, c47, r91 = (_pads(board, r)["1"] for r in ("C4", "C5", "C47", "R91"))
    mx, my = c4[0], (c4[1] + c5[1]) / 2
    vx = mx + 1.4
    net = board.FindNet("+3V3")
    track(board, [(mx, my), (vx, my)], "+3V3", 0.5)     # 0.5: since the round-2 reroute also the power hub
    via(board, mm(vx), mm(my), net)
    vy = c47[1] + 0.975                     # 0.22 mm below the FB parts' +3V3 pads, 0.25 above C1's
    y1 = vy - (vx - c47[0])                 # 45 degrees down to the via under C47
    track(board, [(vx, my), (vx, y1), (c47[0], vy), (r91[0], vy)], "+3V3", 0.25, pcbnew.In2_Cu)
    for p in (c47, r91):
        via(board, mm(p[0]), mm(vy), net)
        track(board, [p, (p[0], vy)], "+3V3", 0.25)


def rs485_a(board):
    """rev 3 audit round 1 reroute: R68 (the termination) sits right of J3, so RS485_A from pin 7 must pass
    pin 8 (RS485_B). Freerouting ran it 0.18 mm under pin 8's ring in both first attempts (rev 3's first
    route needed the same hand edit). Laid here instead: from pin 7 down and along y + 2.0, 0.8 mm clear
    of pin 8's pad, up into R68's A pad. Under J3's plastic body on F.Cu, where nothing else runs."""
    T = pcbnew.ToMM
    j3 = {p.GetNumber(): (T(p.GetPosition().x), T(p.GetPosition().y)) for p in board.FindFootprintByReference("J3").Pads()}
    r68 = {p.GetNumber(): (T(p.GetPosition().x), T(p.GetPosition().y)) for p in board.FindFootprintByReference("R68").Pads()}
    (x7, y7), (rx, ry) = j3["7"], r68["1"]
    y = y7 + 2.0
    track(board, [(x7, y7), (x7 + 2.0, y), (rx - (y - ry), y), (rx, ry)], "RS485_A", 0.25)


def buck_nodes(board):
    """rev 3 audit round 1 (G2, G3): lay the buck's three small nodes before Freerouting sees them.
    - +3V3 out: L1's +3V3 pad (1, right) straight across to C5's +3V3 pad, and up between the caps to
      C4's, 0.5 mm: the two output caps now meet at the inductor (it was ~19 mm of 0.3 mm to C5).
    - Switch node: U2's SW pin (5) up through the gap between L1's pads and into its SW pad (2), 0.5 mm.
    - FB: U2's pin 1 straight down to R92, and one 0.25 mm run along the row of FB pads (R91, R92, C47),
      ~4 mm in all; it was 17 mm, routed past C1's +VIN pad.
    - C5's GND pad joined to buck_ground's GND run, so the output loop closes on F.Cu too."""
    T = pcbnew.ToMM
    pad = lambda ref, n: next((T(p.GetPosition().x), T(p.GetPosition().y))
                              for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == n)
    l1, c4, c5 = pad("L1", "1"), pad("C4", "1"), pad("C5", "1")
    track(board, [l1, c5, c4], "+3V3", 0.5)          # no corner: the pad centres differ by 0.05 mm (G9)
    sw, l2 = pad("U2", "5"), pad("L1", "2")
    track(board, [sw, (sw[0], 112.3), (l2[0] + 0.4, 112.3)], "U2_SW", 0.5)
    fb = pad("U2", "1")
    r91, r92, c47 = pad("R91", "2"), pad("R92", "1"), pad("C47", "2")
    track(board, [fb, r92], "U2_FB", 0.25)
    track(board, [r91, r92], "U2_FB", 0.25)
    track(board, [r92, c47], "U2_FB", 0.25)
    g4 = pad("U2", "4")
    track(board, [(g4[0] + 2.25, g4[1]), pad("C5", "2")], "GND", 0.4)


# rev 2: USB D+/D- as laid by the rev 2 route that passed review (41b4b54). The corridor between C6 and
# J1's pad row holds a GND via and a VBUS via, so each line escapes on In2 through a via; Freerouting
# found that for D+ but left D- open in five of five attempts after rev 2's audit additions. Absolute
# coordinates: U1, J1, C6, R1 and R2 have not moved since. (net, layer or "via", start, end, width)
# rev 3: U1 and J1 moved. Freerouting routed D- but left D+ open (attempt 2, 2026-11-13), so D+ is laid
# here, locked, through the free channels of the UNROUTED board, and Freerouting routes D- and the rest
# around it: from J1's B6 pad left on F.Cu between C6 and R1 (clear of the VBUS link, which is on B.Cu at
# x 137.9), down to In2 at x 134.8, diagonally to below U1, and up beside pad 14 (IO13).
# (net, layer or "via", start, end, width)
USB_DATA = (
    # D-: attempt 2's route (2026-11-13), which Freerouting completed: F.Cu from pad 13 (IO12) diagonally
    # down to x 134.7, then along y 125.49 to J1, where it joins A7 and B7 on the pad-side loop at x 138.2.
    ("USB_DN", "F.Cu", (127.050, 116.690), (128.052, 116.690), 0.20),
    ("USB_DN", "F.Cu", (128.052, 116.690), (134.718, 123.356), 0.20),
    ("USB_DN", "F.Cu", (134.718, 123.356), (134.718, 125.121), 0.20),
    ("USB_DN", "F.Cu", (134.718, 125.121), (135.090, 125.492), 0.20),
    ("USB_DN", "F.Cu", (135.090, 125.492), (138.218, 125.492), 0.20),
    ("USB_DN", "F.Cu", (138.218, 125.492), (138.218, 124.750), 0.20),
    ("USB_DN", "F.Cu", (138.218, 124.750), (139.020, 124.750), 0.20),
    ("USB_DN", "F.Cu", (138.218, 125.492), (138.218, 125.750), 0.15),
    ("USB_DN", "F.Cu", (138.218, 125.750), (139.020, 125.750), 0.15),
    # D+: A6 and B6 joined on the shell side as in attempt 2; then from B6 left on F.Cu at y 124.25,
    # between C6 and D-, to an In2 via right of D-'s vertical run, diagonally under to below U1, and
    # up beside pad 14 (IO13). Freerouting left D+ open in attempt 2 and shorted nothing else.
    ("USB_DP", "F.Cu", (139.020, 125.250), (139.797, 125.250), 0.20),
    ("USB_DP", "F.Cu", (139.797, 125.250), (139.797, 124.250), 0.15),
    ("USB_DP", "F.Cu", (139.797, 124.250), (139.020, 124.250), 0.15),
    ("USB_DP", "F.Cu", (139.020, 124.250), (135.600, 124.250), 0.20),
    ("USB_DP", "via", (135.600, 124.250), None, 0.6),
    ("USB_DP", "In2.Cu", (135.600, 124.250), (131.250, 119.900), 0.20),
    ("USB_DP", "In2.Cu", (131.250, 119.900), (127.800, 119.900), 0.20),
    ("USB_DP", "via", (127.800, 119.900), None, 0.6),
    ("USB_DP", "F.Cu", (127.800, 119.900), (127.800, 118.700), 0.20),
    ("USB_DP", "F.Cu", (127.800, 118.700), (127.050, 117.950), 0.20),
)



def preroute_usb_data(board):
    for net, layer, a, b, w in USB_DATA:
        if layer == "via":
            via(board, mm(a[0]), mm(a[1]), board.FindNet(net), d=w)
        else:
            track(board, [a, b], net, w, board.GetLayerID(layer))


def fanout_gnd(board):
    """Before routing: a short stub and a via into the In1 plane beside every GND SMD pad on F.Cu
    (unless a GND via or through-hole GND pad is already within 1.2 mm). Without this the router
    walls some GND pads in with other nets and they end up orphaned (rev 10, U8 pin 21 / RN1)."""
    import math
    gnd = board.FindNet("GND")
    taken = [(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)) for t in board.GetTracks()
             if t.GetClass() == "PCB_VIA"]
    holes = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), p) for f in board.GetFootprints()
             for p in f.Pads()]
    # rev 3 audit round 1 (G8): never in a via-only rule area (the back silk); the first reroute put
    # 11 fan-out vias there, since this ran before Freerouting and knew nothing of them
    viafree = [pcbnew.SHAPE_POLY_SET(z.Outline()) for z in board.Zones()
               if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
    n = 0
    for f in board.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() != "GND" or p.GetDrillSize().x > 0 or not p.IsOnLayer(pcbnew.F_Cu):
                continue
            px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
            if any(math.hypot(px - x, py - y) < 1.2 for x, y in taken):
                continue
            own = p.GetBoundingBox()
            own.Inflate(mm(0.3 + 0.15))          # via ring 0.1 mm clear of the pad's mask opening
            ext = max(pcbnew.ToMM(own.GetWidth()), pcbnew.ToMM(own.GetHeight())) / 2 - 0.45
            ok = None
            for rad in [ext + d for d in (0.45, 0.6, 0.8, 1.0, 1.3, 1.7)]:
                ok = None
                for k in range(16):
                    a = 2 * math.pi * k / 16
                    x, y = px + rad * math.cos(a), py + rad * math.sin(a)
                    pt = pcbnew.VECTOR2I(mm(x), mm(y))
                    clash = own.Contains(pt)   # rev 10 put vias 0.9 mm from the CENTRE: inside big pads
                    if any(z.Collide(pt, mm(0.3 + 0.02)) for z in viafree):
                        clash = True
                    from placement import BOARD
                    bx0, by0, bw, bh = BOARD
                    if not (bx0 + 0.9 < x < bx0 + bw - 0.9 and by0 + 0.9 < y < by0 + bh - 0.9):
                        clash = True           # 0.5 mm copper-to-edge + via radius
                    for cx_, cy_ in ((bx0 + 3, by0 + 3), (bx0 + bw - 3, by0 + 3), (bx0 + 3, by0 + bh - 3), (bx0 + bw - 3, by0 + bh - 3)):
                        if abs(x - cx_) < 3 and abs(y - cy_) < 3 and (x - cx_) * (cx_ - bx0 - bw / 2) > 0 \
                                and (y - cy_) * (cy_ - by0 - bh / 2) > 0 and math.hypot(x - cx_, y - cy_) > 3 - 0.9:
                            clash = True       # the 3 mm rounded corners (lite: a via landed outside the arc)
                    pid = p.m_Uuid.AsString()    # SWIG proxies differ: compare pads by UUID, not identity
                    for hx, hy, q in holes:      # keep the via off every other pad (any net) by 0.45 mm
                        if q.m_Uuid.AsString() == pid:
                            continue
                        bb = q.GetBoundingBox()
                        bb.Inflate(mm(0.3 + 0.2))
                        if bb.Contains(pt):
                            clash = True
                            break
                    if not clash:                # the stub must not cross another pad either
                        for k2 in range(1, 10):
                            sp = pcbnew.VECTOR2I(mm(px + (x - px) * k2 / 10), mm(py + (y - py) * k2 / 10))
                            for hx, hy, q in holes:
                                if q.m_Uuid.AsString() == pid or not q.IsOnLayer(pcbnew.F_Cu):
                                    continue
                                bb = q.GetBoundingBox()
                                bb.Inflate(mm(0.2 + 0.15))
                                if bb.Contains(sp):
                                    clash = True
                                    break
                            if clash:
                                break
                    if not clash:                # the stub must not cross a pre-routed track (rev 10: U3 VSYS)
                        for t in board.GetTracks():
                            if t.GetNetname() == "GND" or t.GetClass() == "PCB_VIA" or t.GetLayer() != pcbnew.F_Cu:
                                continue
                            ax, ay = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
                            bx, by = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
                            for k2 in range(11):
                                sx, sy = px + (x - px) * k2 / 10, py + (y - py) * k2 / 10
                                L2 = (bx - ax) ** 2 + (by - ay) ** 2
                                u = 0 if L2 == 0 else max(0, min(1, ((sx - ax) * (bx - ax) + (sy - ay) * (by - ay)) / L2))
                                if math.hypot(sx - ax - u * (bx - ax), sy - ay - u * (by - ay)) < pcbnew.ToMM(t.GetWidth()) / 2 + 0.15 + 0.2:
                                    clash = True
                                    break
                            if clash:
                                break
                    if not clash:                # nor sit on an existing (pre-routed) track
                        for t in board.GetTracks():
                            if t.GetNetname() == "GND":
                                continue
                            if t.GetClass() == "PCB_VIA":
                                q = t.GetPosition()
                                d = math.hypot(x - pcbnew.ToMM(q.x), y - pcbnew.ToMM(q.y)) - 0.3 - 0.3
                            else:
                                ax, ay = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
                                bx, by = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
                                L2 = (bx - ax) ** 2 + (by - ay) ** 2
                                u = 0 if L2 == 0 else max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L2))
                                d = math.hypot(x - ax - u * (bx - ax), y - ay - u * (by - ay)) - 0.3 - pcbnew.ToMM(t.GetWidth()) / 2
                            if d < 0.25:
                                clash = True
                                break
                    if not clash and not any(math.hypot(x - tx, y - ty) < 1.0 for tx, ty in taken):
                        ok = (x, y)
                        break
                if ok:
                    break
            if not ok:
                continue
            track(board, [(px, py), ok], "GND", 0.3)
            via(board, mm(ok[0]), mm(ok[1]), gnd)
            taken.append(ok)
            n += 1
    print("GND fan-out vias:", n)


def gnd_plane(board):
    """In1 = solid GND plane, present before export so the router treats GND as a plane net."""
    from placement import BOARD
    x0, y0, w, h = BOARD
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.In1_Cu)
    z.SetNet(board.FindNet("GND"))
    z.SetLocalClearance(mm(0.25))   # 0.3 cut every web between 2.54 mm header pads (layout review S8)
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    ol = z.Outline()
    ol.NewOutline()
    for px, py in ((x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)):
        ol.Append(mm(px), mm(py))
    board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def zones(board):
    gnd = board.FindNet("GND")
    from placement import BOARD
    x0, y0, w, h = BOARD
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):   # In1 = solid ground plane
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(gnd)
        z.SetLocalClearance(mm(0.25))
        z.SetMinThickness(mm(0.25))
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.5))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        ol = z.Outline()
        ol.NewOutline()
        for px, py in ((x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)):
            ol.Append(mm(px), mm(py))
        board.Add(z)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


def outer_only(dsn):
    """Restrict the HiCur and Relay classes to F.Cu/B.Cu: Freerouting honours (circuit (use_layer ...))."""
    import re
    s = open(dsn).read()
    n = 0
    for cls in ("HiCur", "Relay"):
        m = re.search(r"\(class \"?" + cls + r"\"?\b", s)
        if not m:
            continue
        i = s.index("(circuit", m.end())
        s = s[:i + len("(circuit")] + "\n        (use_layer F.Cu B.Cu)" + s[i + len("(circuit"):]
        n += 1
    open(dsn, "w").write(s)
    print("outer-only classes:", n)


def main():
    passes = sys.argv[1] if len(sys.argv) > 1 else "60"
    finish = "--finish" in sys.argv      # keep the existing routing; only complete what is left
    board = pcbnew.LoadBoard(PCB)
    for z in list(board.Zones()):
        if not z.GetIsRuleArea():        # keep rule areas (the antenna keep-out): Freerouting honours them
            board.Remove(z)
    if not finish:
        for t in list(board.GetTracks()):
            board.Remove(t)
        thermal_vias(board)
        preroute_usb(board)
    if board.GetCopperLayerCount() >= 4:
        if not finish:
            fanout_gnd(board)
        gnd_plane(board)
    dsn = os.path.join(WORK, "wb.dsn")
    ses = os.path.join(WORK, "wb.ses")
    assert pcbnew.ExportSpecctraDSN(board, dsn)
    # outer_only(dsn): not on the lite board -- its HiCur nets carry 0.5 A, fine on the 0.5 oz inners
    if os.path.exists(ses):
        os.remove(ses)
    r = subprocess.run([JAVA, "-Djava.awt.headless=true", "-jar", FR, "--gui.enabled=false",
                        "-de", dsn, "-do", ses, "-mp", passes],
                       capture_output=True, text=True, timeout=int(os.environ.get("ROUTE_TIMEOUT", "5400")))
    open(os.path.join(WORK, "freerouting.log"), "w").write(r.stdout + r.stderr)
    assert os.path.exists(ses), r.stdout[-2000:] + r.stderr[-2000:]
    assert pcbnew.ImportSpecctraSES(board, ses)
    for z in list(board.Zones()):          # zones() below rebuilds every plane and pour
        if not z.GetIsRuleArea():
            board.Remove(z)
    for v in board.GetTracks():   # Freerouting occasionally emits a degenerate via
        if v.GetClass() == "PCB_VIA" and v.GetWidth(pcbnew.F_Cu) < mm(0.6):
            v.SetWidth(mm(0.6))
    zones(board)
    pcbnew.SaveBoard(PCB, board)
    print("routed; tracks:", len(board.GetTracks()))
    # Freerouting can stop with connections left open and still write a SES; count them, so an
    # incomplete attempt is never mistaken for a result (rev 2's first attempt left +VIN and USB_DN).
    import json
    rpt = os.path.join(WORK, "route-drc.json")
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", rpt, PCB], capture_output=True)
    n = len(json.load(open(rpt)).get("unconnected_items", []))
    print("unconnected after routing:", n)
    if n:
        sys.exit(2)


if __name__ == "__main__":
    main()

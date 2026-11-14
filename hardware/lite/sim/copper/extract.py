# SPDX-FileCopyrightText: 2026 edgecoil
# SPDX-License-Identifier: MIT
"""Lite rev 3, routed-copper extraction (sim1). From the room-sensor / cec-bridge extractor, for four layers.

For each power net, a network of every track segment (R and partial L), every via (one node per copper layer, the
barrel split by layer spacing), every pad (joined to each track end whose round cap touches it, and to every pour
island its shape touches), and each filled pour island as an ideal node. Copper at 20 C: outer 35 um (1 oz), inner
17.5 um (0.5 oz, JLC's 4-layer default). Stack (JLC04161H-7628): F / 0.21 / In1 / 1.065 / In2 / 0.21 / B. Partial
inductance per segment as microstrip over the nearest plane: F over In1 (solid GND) h 0.21 mm; In2 h 0.6 mm (In1
1.065 mm above, B's GND pour 0.21 mm below but broken by tracks); B h 1.28 mm (In1; ASSUMED: In2's fill is partial).
Mutual inductance between segments is ignored. GND's In1 island (the plane) is the SPICE ground.

Writes, for the board given:
  <out>/cu.inc      the networks, one element per segment: pads are nodes P<net>_<ref>_<pad>
  <out>/lumped.inc  the same pad nodes, each net's pads tied by 1 uohm (the no-copper control)
  <out>/extract.txt the effective resistance and shortest-path L between key pads, and the network sizes
Usage: python3 extract.py board.kicad_pcb outdir"""
import sys, math, heapq, os, re, subprocess, tempfile
from collections import defaultdict
import pcbnew

RHO = 1.72e-8
b = pcbnew.LoadBoard(sys.argv[1]); OUTD = sys.argv[2]; os.makedirs(OUTD, exist_ok=True)
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
T = {F: 35e-6, I1: 17.5e-6, I2: 17.5e-6, B: 35e-6}
HL = {F: 0.21e-3, I1: 0.21e-3, I2: 0.6e-3, B: 1.28e-3}
STACK = [(F, I1, 0.21e-3 + 26e-6), (I1, I2, 1.065e-3 + 17.5e-6), (I2, B, 0.21e-3 + 26e-6)]
VIA_PLATE = 25e-6
ER = 4.4
LNAME = {F: "F", I1: "I1", I2: "I2", B: "B"}
NETS = ["+VIN_RAW", "+VIN_F", "+VIN", "VBUS", "U2_SW", "+3V3", "U2_FB", "GND"]


def lprime(w, h):
    """nH per m, microstrip of width w over a plane at h (Hammerstad)."""
    u = w / h
    ee = (ER + 1) / 2 + (ER - 1) / 2 / math.sqrt(1 + 12 / u)
    z0 = 60 / math.sqrt(ee) * math.log(8 / u + u / 4) if u < 1 else 120 * math.pi / math.sqrt(ee) / (u + 1.393 + 0.667 * math.log(u + 1.444))
    return z0 * math.sqrt(ee) / 3e8 * 1e9


def safe(s):
    return re.sub(r"[^A-Za-z0-9]", "_", s.replace("+", "p"))


def build(net):
    nodes = {}; edges = []          # (a, b, R, L nH, length mm, kind)
    def nid(k):
        if k not in nodes: nodes[k] = len(nodes)
        return nodes[k]
    segs = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == net]
    pads = [(fp.GetReference(), p) for fp in b.Footprints() for p in fp.Pads() if p.GetNetname() == net]
    Q = lambda x: int(round(x / 1000.0)) * 1000
    rep = {}
    ends = [(t.GetLayer(), (Q(p.x), Q(p.y)), t.GetWidth()) for t in segs for p in (t.GetStart(), t.GetEnd())]
    for i, (L1, p1, w1) in enumerate(ends):
        for L2, p2, w2 in ends[:i]:
            if L1 == L2 and p1 != p2 and math.hypot(p1[0] - p2[0], p1[1] - p2[1]) < min(w1, w2) / 2:
                rep[(L1, p1)] = rep.get((L2, p2), p2)
    Q2 = lambda L, x, y: rep.get((L, (Q(x), Q(y))), (Q(x), Q(y)))
    ENDW = {}
    for t in segs:
        for pp in (t.GetStart(), t.GetEnd()):
            k = (t.GetLayer(), Q2(t.GetLayer(), pp.x, pp.y)); ENDW[k] = max(ENDW.get(k, 0), t.GetWidth())
    pts = defaultdict(set)
    for t in segs:
        for pp in (t.GetStart(), t.GetEnd()): pts[t.GetLayer()].add(Q2(t.GetLayer(), pp.x, pp.y))
    for v in vias:
        for L in (F, I1, I2, B): pts[L].add((Q(v.GetPosition().x), Q(v.GetPosition().y)))
    for t in segs:
        L = t.GetLayer(); a = Q2(L, t.GetStart().x, t.GetStart().y); c = Q2(L, t.GetEnd().x, t.GetEnd().y)
        dx, dy = c[0] - a[0], c[1] - a[1]; ll = math.hypot(dx, dy)
        if ll == 0: continue
        on = [a, c]
        for p in pts[L]:
            if p in (a, c): continue
            s = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ll ** 2
            d = abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / ll
            if 0 < s < 1 and d < t.GetWidth() / 2: on.append(p)
        on.sort(key=lambda p: (p[0] - a[0]) * dx + (p[1] - a[1]) * dy)
        w = t.GetWidth() * 1e-9
        for p, q in zip(on, on[1:]):
            lm = math.hypot(q[0] - p[0], q[1] - p[1]) * 1e-9
            if lm == 0: continue
            edges.append((nid((L,) + p), nid((L,) + q), RHO * lm / (w * T[L]), lprime(w, HL[L]) * lm, lm * 1e3, "trk"))
    for v in vias:
        p = (Q(v.GetPosition().x), Q(v.GetPosition().y)); dr = v.GetDrillValue() * 1e-9
        area = math.pi * ((dr + VIA_PLATE) ** 2 - (dr - VIA_PLATE) ** 2) / 4
        for La, Lb, h in STACK:
            edges.append((nid((La,) + p), nid((Lb,) + p), RHO * h / area, 0.75 * h * 1e3, h * 1e3, "via"))
    zone_isl = []
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != net: continue
        for L in z.GetLayerSet().Seq():
            ps = z.GetFilledPolysList(L)
            for i in range(ps.OutlineCount()):
                zone_isl.append((L, ps, i, nid(("zone", L, i, z.m_Uuid.AsString())), abs(ps.Outline(i).Area()) / 1e12))
    def in_zone(L, p):
        return [n for (zl, ps, i, n, _) in zone_isl if zl == L and ps.Contains(pcbnew.VECTOR2I(int(p[0]), int(p[1])), i)]
    for k, n in list(nodes.items()):
        if k[0] == "zone": continue
        for zn in in_zone(k[0], k[1:]): edges.append((n, zn, 1e-4, 0.0, 0.0, "zone"))
    padnode = {}
    for ref, p in pads:
        pn = nid(("pad", ref, p.GetNumber(), p.GetPosition().x, p.GetPosition().y))
        padnode.setdefault((ref, p.GetNumber()), []).append(pn)
        for L in (F, I1, I2, B):
            if not p.IsOnLayer(L): continue
            for k, n in list(nodes.items()):
                if k[0] != L: continue
                q = k[1:]
                if p.HitTest(pcbnew.VECTOR2I(int(q[0]), int(q[1])), ENDW.get((L, q), 0) // 2): edges.append((pn, n, 1e-5, 0.0, 0.0, "pad"))
            hit = set(in_zone(L, (p.GetPosition().x, p.GetPosition().y)))
            sh = p.GetEffectiveShape(L)
            for (zl, ps, i, n, _) in zone_isl:
                if zl != L or n in hit: continue
                sub = pcbnew.SHAPE_POLY_SET(); sub.AddOutline(ps.Outline(i))
                for h in range(ps.HoleCount(i)): sub.AddHole(ps.Hole(i, h))
                if sub.Collide(sh, 0): hit.add(n)
            for zn in hit: edges.append((pn, zn, 1e-3, 0.3, 0.0, "spoke"))
    return nodes, edges, padnode, segs, vias, zone_isl


def reff(nn, edges, A, Bn):
    L = ["* reff"] + [f"R{i} n{a} n{c} {max(r,1e-7):.6g}" for i, (a, c, r, *_) in enumerate(edges)]
    L += [f"RA{i} nA n{x} 1e-9" for i, x in enumerate(A)] + [f"RB{i} 0 n{x} 1e-9" for i, x in enumerate(Bn)]
    L += [f"Rlk{i} n{i} 0 1e9" for i in range(nn)]
    L += ["I1 0 nA 1", ".control", "op", "print v(nA)", ".endc", ".end"]
    with tempfile.NamedTemporaryFile("w", suffix=".cir", delete=False) as f:
        f.write("\n".join(L) + "\n"); p = f.name
    out = subprocess.run(["ngspice", "-b", p], capture_output=True, text=True).stdout
    os.unlink(p)
    return float(re.search(r"v\(na\) = ([-0-9.e+]+)", out).group(1))


def shortest(edges, A, Bn):
    adj = defaultdict(list)
    for a, c, r, l, lm, k in edges:
        adj[a].append((c, r, l, lm)); adj[c].append((a, r, l, lm))
    dist = {a: (0.0, 0.0, 0.0) for a in A}; pq = [(0.0, a) for a in A]; done = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in done: continue
        done.add(u)
        if u in Bn: return dist[u]
        for v, r, l, lm in adj[u]:
            nd = (dist[u][0] + l, dist[u][1] + lm, dist[u][2] + r)
            if v not in dist or nd[0] < dist[v][0] - 1e-12:
                dist[v] = nd; heapq.heappush(pq, (nd[0], v))
    return None


DATA = {n: build(n) for n in NETS}
rep = open(os.path.join(OUTD, "extract.txt"), "w")
def say(s=""):
    print(s); rep.write(s + "\n")

# --- SPICE: copper networks and the lumped control
cu = ["* lite rev 3 routed copper (extract.py); pad nodes P<net>_<ref>_<pad>; GND's In1 plane is node 0"]
lump = ["* lite rev 3, no copper: each net's pad nodes tied by 1 uohm"]
PADNODES = {}
for net in NETS:
    nodes, edges, padnode, segs, vias, zis = DATA[net]
    sn = safe(net)
    inv = {v: k for k, v in nodes.items()}
    # the GND plane: the largest In1 island
    gnd0 = None
    if net == "GND":
        gnd0 = max((z for z in zis if z[0] == I1), key=lambda z: z[4])[3]
    def nn(i):
        if i == gnd0: return "0"
        k = inv[i]
        if k[0] == "pad": return f"P{sn}_{safe(k[1])}_{safe(k[2])}" + ("" if len(padnode[(k[1], k[2])]) == 1 else f"_{padnode[(k[1], k[2])].index(i)}")
        return f"c{sn}_{i}"
    # reduce: series chains through non-pad nodes are summed (exact for R and for the partial L along them),
    # dangling non-pad copper is dropped, parallel edges are merged (R exactly; L as parallel inductors). The GND net
    # is written ideal (every GND pad on node 0): its pad-to-pad R is <= ~1 mohm (extract.txt) and its pours carry
    # no inductance in this extraction, while its 800 tiny elements made each run take minutes.
    if net == "GND":
        names = sorted({nn(i) for k, i in nodes.items() if k[0] == "pad"})
        for x in names:
            if x != "0": cu.append(f"Rg_{x} {x} 0 1e-6"); lump.append(f"Rl_{x} {x} 0 1e-6")
        PADNODES[net] = names
        continue
    keep = {i for k, i in nodes.items() if k[0] == "pad"}
    adj = defaultdict(dict)                 # adj[a][b] = [R, L]
    def add(a, c, r, l):
        if a == c: return
        if c in adj[a]:
            r0, l0 = adj[a][c]
            rn = r0 * r / (r0 + r) if r0 + r > 0 else 0.0
            ln = (l0 * l / (l0 + l)) if (l0 > 0 and l > 0) else 0.0
            adj[a][c] = adj[c][a] = [rn, ln]
        else:
            adj[a][c] = [r, l]; adj[c][a] = adj[a][c]
    for a, c, r, l, lm, kind in edges: add(a, c, r, l)
    changed = True
    while changed:
        changed = False
        for n in list(adj):
            if n in keep or n not in adj: continue
            nb = list(adj[n].items())
            if len(nb) == 0:
                del adj[n]; changed = True
            elif len(nb) == 1:
                (m_, _), = nb; del adj[m_][n]; del adj[n]; changed = True
            elif len(nb) == 2:
                (a, (r1, l1)), (c, (r2, l2)) = nb
                del adj[a][n]; del adj[c][n]; del adj[n]
                add(a, c, r1 + r2, l1 + l2); changed = True
    done = set(); cnt = 0
    for a in adj:
        for c, (r, l) in adj[a].items():
            if (c, a) in done: continue
            done.add((a, c)); cnt += 1
            na, nc = nn(a), nn(c)
            if l > 0.02:
                cu.append(f"R{sn}_{cnt} {na} m{sn}_{cnt} {max(r,1e-7):.5g}"); cu.append(f"L{sn}_{cnt} m{sn}_{cnt} {nc} {l:.4g}n")
                # damping above ~1.6 GHz only (L/R = 0.1 ns): keeps ngspice's timestep off nH-pF resonances
                cu.append(f"RL{sn}_{cnt} m{sn}_{cnt} {nc} {l*10:.4g}")
            else:
                cu.append(f"R{sn}_{cnt} {na} {nc} {max(r,1e-7):.5g}")
    cu.append(f"* {net}: {len(nodes)} nodes, {len(edges)} edges, reduced to {len(adj)} nodes, {cnt} branches")
    names = sorted({nn(i) for k, i in nodes.items() if k[0] == "pad"})
    PADNODES[net] = names
    first = names[0] if net != "GND" else "0"
    for x in names:
        if x != first: lump.append(f"Rl_{x} {x} {first} 1e-6")
open(os.path.join(OUTD, "cu.inc"), "w").write("\n".join(cu) + "\n")
open(os.path.join(OUTD, "lumped.inc"), "w").write("\n".join(lump) + "\n")

say(f"== {sys.argv[1]}")
for net in NETS:
    nodes, edges, padnode, segs, vias, zis = DATA[net]
    tl = defaultdict(float)
    for t in segs: tl[LNAME[t.GetLayer()]] += t.GetLength() / 1e6
    say(f"  {net:9s} track {dict((k, round(v, 1)) for k, v in tl.items())} mm, vias {len(vias)}, pour islands {len(zis)}, "
        f"nodes {len(nodes)}, edges {len(edges)}")
    lone = [k for k, ids in padnode.items() if not any(e[0] in ids or e[1] in ids for e in edges)]
    if lone: say(f"    UNCONNECTED pads: {lone}")

def path(net, a, c, note=""):
    nodes, edges, padnode, *_ = DATA[net]
    A = sum((padnode[x] for x in a), []); C = sum((padnode[x] for x in c), [])
    r = reff(len(nodes), edges, A, C); sp = shortest(edges, set(A), set(C))
    s = f"  {net:7s} {'+'.join(r_+'.'+p_ for r_,p_ in a)[:26]:26s} -> {'+'.join(r_+'.'+p_ for r_,p_ in c)[:22]:22s} R {r*1e3:7.2f} mohm"
    if sp: s += f" | shortest {sp[1]:5.1f} mm, L ~{sp[0]:5.2f} nH"
    say(s + (f"  {note}" if note else ""))

U1G = [("U1", str(n)) for n in (1, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37)]
say("-- series paths (R: effective, every parallel path; L: partial, along the lowest-L path, mutuals ignored)")
path("+VIN_RAW", [("J3", "1")], [("F1", "1")], "terminal -> fuse")
path("+VIN_F", [("F1", "2")], [("D1", "2")], "fuse -> D1 anode")
path("+VIN_F", [("F1", "2")], [("D2", "1")], "fuse -> TVS")
path("+VIN", [("D1", "1")], [("C1", "1")], "D1 K -> C1")
path("+VIN", [("C1", "1")], [("C2", "1")], "C1 -> C2")
path("+VIN", [("C2", "1")], [("U2", "2"), ("U2", "3")], "C2 -> U2 VIN")
path("+VIN", [("D3", "1")], [("U2", "2"), ("U2", "3")], "D3 K -> U2 VIN (USB path)")
path("VBUS", [("J1", "A4B9"), ("J1", "B4A9")], [("C6", "1")], "J1 -> C6")
path("VBUS", [("J1", "A4B9"), ("J1", "B4A9")], [("D3", "2")], "J1 -> D3 anode")
path("U2_SW", [("U2", "5")], [("L1", "2")], "U2 SW -> L1")
path("+3V3", [("L1", "1")], [("C5", "1")], "L1 -> C5")
path("+3V3", [("L1", "1")], [("C4", "1")], "L1 -> C4")
path("+3V3", [("L1", "1")], [("R91", "1")], "L1 -> FB sense (R91)")
path("+3V3", [("C4", "1")], [("R91", "1")], "C4 -> R91")
path("+3V3", [("C4", "1")], [("U1", "2")], "C4 -> module")
path("+3V3", [("L1", "1")], [("U1", "2")], "L1 -> module")
path("+3V3", [("R91", "1")], [("U1", "2")], "sense -> module")
path("+3V3", [("U1", "2")], [("C11", "1")], "module -> C11")
for ref, pin in (("U4", "5"), ("U11", "5"), ("U3", "5"), ("U9", "8"), ("D26", "1"), ("R4", "1")):
    path("+3V3", [("L1", "1")], [(ref, pin)], f"L1 -> {ref}")
path("U2_FB", [("U2", "1")], [("R92", "1")], "FB pin -> divider")
path("GND", [("U2", "4")], [("C2", "2")], "U2 GND -> C2 (input loop return)")
path("GND", [("U2", "4")], [("C4", "2"), ("C5", "2")], "U2 GND -> output caps")
path("GND", [("C4", "2")], U1G, "C4 GND -> module GND")
path("GND", [("J3", "2")], [("U2", "4")], "terminal GND -> U2")
path("GND", [("J3", "2")], [("D2", "2")], "terminal GND -> TVS")
path("GND", [("R92", "2")], [("U2", "4")], "divider GND -> U2 GND")
rep.close()

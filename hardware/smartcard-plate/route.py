#!/usr/bin/env python3
"""Route rp2350-smartcard-plate.kicad_pcb: 2-layer grid A* router + GND pours + stitching vias.

Run inside the KiCad 9 container after build_pcb.py. Writes the routed board in place.
Every result is checked afterwards with `kicad-cli pcb drc`.
"""
import heapq
import math
import os
import sys

import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import POWER_NETS  # noqa: E402
import build_pcb as B  # noqa: E402

PCB = os.path.join(HERE, "rp2350-smartcard-plate.kicad_pcb")
G = 0.1                      # grid (mm)
CLR = 0.2                    # copper clearance (board rule is 0.2)
EPS = 0.03
EDGE = 0.35                  # copper to board edge
VIA_D, VIA_DRILL = 0.6, 0.3
SIG_W = 0.2
VIA_COST = 12.0
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)

NX = int(math.ceil(B.W / G)) + 1
NY = int(math.ceil(B.H / G)) + 1
XS = np.arange(NX) * G
YS = np.arange(NY) * G
GX, GY = np.meshgrid(XS, YS, indexing="xy")   # shape (NY, NX)


def to_mm(v):
    return pcbnew.ToMM(v)


# ---------------------------------------------------------------- board-edge distance field
def sdf_rrect(x1, y1, x2, y2, r):
    """Signed distance to a rounded rectangle (negative inside). Corner radii all r."""
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    hx, hy = (x2 - x1) / 2 - r, (y2 - y1) / 2 - r
    qx = np.abs(GX - cx) - hx
    qy = np.abs(GY - cy) - hy
    out = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
    ins = np.minimum(np.maximum(qx, qy), 0)
    return out + ins - r


def edge_distance():
    # outline: left corners r=1, right r=6 -> union of two approximations (conservative)
    left = sdf_rrect(0, 0, B.W, B.H, B.R_LEFT)
    right = sdf_rrect(0, 0, B.W, B.H, B.R_RIGHT)
    outline = np.where(GX < B.W / 2, left, right)
    x1, y1, x2, y2, r = B.CAM
    cam = sdf_rrect(x1, y1, x2, y2, r)
    d = np.minimum(-outline, cam)          # distance to nearest edge, negative = outside copper area
    for hx, hy in B.HOLES:
        d = np.minimum(d, np.hypot(GX - hx, GY - hy) - 1.1)
    return d


# ---------------------------------------------------------------- obstacles
class Obs:
    __slots__ = ("kind", "layers", "net", "geom")

    def __init__(self, kind, layers, net, geom):
        self.kind, self.layers, self.net, self.geom = kind, layers, net, geom


def collect_pads(board):
    obs = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            rect = (to_mm(bb.GetX()), to_mm(bb.GetY()), to_mm(bb.GetRight()), to_mm(bb.GetBottom()))
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                c = p.GetPosition()
                obs.append(Obs("hole", LAYERS, "", (to_mm(c.x), to_mm(c.y), to_mm(p.GetDrillSize().x) / 2)))
                continue
            layers = tuple(L for L in LAYERS if p.IsOnLayer(L))
            obs.append(Obs("rect", layers, p.GetNetname(), rect))
    return obs


def mask_obs(o, infl, layer):
    """Boolean (NY, NX) mask of cells within `infl` of obstacle o on `layer`."""
    m = np.zeros((NY, NX), bool)
    if layer not in o.layers:
        return m
    if o.kind == "rect":
        x1, y1, x2, y2 = o.geom
        i1, i2 = max(0, int((x1 - infl) / G) - 1), min(NX, int((x2 + infl) / G) + 2)
        j1, j2 = max(0, int((y1 - infl) / G) - 1), min(NY, int((y2 + infl) / G) + 2)
        sx, sy = GX[j1:j2, i1:i2], GY[j1:j2, i1:i2]
        dx = np.maximum(np.maximum(x1 - sx, sx - x2), 0)
        dy = np.maximum(np.maximum(y1 - sy, sy - y2), 0)
        m[j1:j2, i1:i2] = np.hypot(dx, dy) < infl
    elif o.kind in ("circle", "hole"):
        x, y, r = o.geom
        R = r + infl
        i1, i2 = max(0, int((x - R) / G) - 1), min(NX, int((x + R) / G) + 2)
        j1, j2 = max(0, int((y - R) / G) - 1), min(NY, int((y + R) / G) + 2)
        m[j1:j2, i1:i2] = np.hypot(GX[j1:j2, i1:i2] - x, GY[j1:j2, i1:i2] - y) < R
    elif o.kind == "seg":
        (ax, ay, bx, by, w) = o.geom
        R = w / 2 + infl
        i1, i2 = max(0, int((min(ax, bx) - R) / G) - 1), min(NX, int((max(ax, bx) + R) / G) + 2)
        j1, j2 = max(0, int((min(ay, by) - R) / G) - 1), min(NY, int((max(ay, by) + R) / G) + 2)
        sx, sy = GX[j1:j2, i1:i2], GY[j1:j2, i1:i2]
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = np.clip(((sx - ax) * vx + (sy - ay) * vy) / L2, 0, 1) if L2 > 0 else 0
        m[j1:j2, i1:i2] = np.hypot(sx - (ax + t * vx), sy - (ay + t * vy)) < R
    return m


# ---------------------------------------------------------------- router
class Router:
    def __init__(self, board):
        self.board = board
        self.edge = edge_distance()
        self.obs = collect_pads(board)
        self.nets = {n.GetNetname(): n for n in board.GetNetsByName().values()}
        self.tracks = []   # (net, layer, ax, ay, bx, by, w)
        self.vias = []     # (net, x, y)

    def width(self, net):
        return POWER_NETS.get(net, SIG_W)

    def blocked(self, net, w):
        bl = []
        for L in LAYERS:
            m = self.edge < (EDGE + w / 2)
            for o in self.obs:
                if o.net == net and o.kind != "hole":
                    continue
                infl = (0.25 + w / 2) if o.kind == "hole" else (CLR + w / 2 + EPS)
                m |= mask_obs(o, infl, L)
            bl.append(m)
        vm = self.edge < (EDGE + VIA_D / 2)
        for o in self.obs:
            if o.net == net and o.kind == "circle":      # same-net via: drill-to-drill spacing
                vm |= mask_obs(o, 0.3 + EPS, pcbnew.F_Cu)
                continue
            if o.net == net and o.kind != "hole":
                continue
            infl = (0.3 + VIA_D / 2) if o.kind == "hole" else (CLR + VIA_D / 2 + EPS)
            for L in LAYERS:
                vm |= mask_obs(o, infl, L)
        return bl, vm

    def own_cells(self, net):
        """Cells (layer index, j, i) occupied by copper of `net` (pads, tracks, vias)."""
        cells = set()
        for o in self.obs:
            if o.net != net or o.kind == "hole":
                continue
            for li, L in enumerate(LAYERS):
                if L in o.layers:
                    js, is_ = np.nonzero(mask_obs(o, -0.0001 if o.kind == "rect" else 0.0, L) |
                                         (mask_obs(o, 0.05, L) if o.kind != "rect" else False))
                    cells.update((li, j, i) for j, i in zip(js, is_))
        return cells

    def pad_groups(self, net):
        groups = []
        for o in self.obs:
            if o.net == net and o.kind == "rect":
                g = set()
                for li, L in enumerate(LAYERS):
                    if L in o.layers:
                        x1, y1, x2, y2 = o.geom
                        for j in range(int(math.ceil(y1 / G)), int(y2 / G) + 1):
                            for i in range(int(math.ceil(x1 / G)), int(x2 / G) + 1):
                                g.add((li, j, i))
                if g:
                    groups.append((o, g))
        return groups

    def astar(self, starts, targets, bl, vm, window):
        i1, j1, i2, j2 = window
        targets = set(targets)
        tj = np.array([t[1] for t in targets])
        ti = np.array([t[2] for t in targets])
        tcj, tci = tj.mean(), ti.mean()

        def h(j, i):
            return 0.9 * math.hypot(j - tcj, i - tci) if len(targets) > 50 else \
                0.95 * min(math.hypot(j - a, i - b) for a, b in zip(tj[:200], ti[:200]))

        openh = []
        g = {}
        came = {}
        for s in starts:
            li, j, i = s
            if bl[li][j, i] and s not in targets:
                pass  # pad interior cells may sit inside an inflated neighbour; allow starting
            g[s] = 0.0
            heapq.heappush(openh, (h(j, i), 0.0, s))
        steps = [(0, 1, 1), (1, 0, 1), (0, -1, 1), (-1, 0, 1), (1, 1, 1.414), (1, -1, 1.414),
                 (-1, 1, 1.414), (-1, -1, 1.414)]
        n = 0
        while openh:
            f, gc, cur = heapq.heappop(openh)
            if gc > g.get(cur, 1e18):
                continue
            if cur in targets:
                path = [cur]
                while cur in came:
                    cur = came[cur]
                    path.append(cur)
                return path[::-1]
            n += 1
            if n > 600000:
                return None
            li, j, i = cur
            for dj, di, c in steps:
                nj, ni = j + dj, i + di
                if not (j1 <= nj < j2 and i1 <= ni < i2):
                    continue
                nxt = (li, nj, ni)
                if bl[li][nj, ni] and nxt not in targets:
                    continue
                if dj and di and (bl[li][j, ni] or bl[li][nj, i]):
                    continue
                ng = gc + c + (0.15 if li == 1 else 0.0)
                if ng < g.get(nxt, 1e18):
                    g[nxt] = ng
                    came[nxt] = cur
                    heapq.heappush(openh, (ng + h(nj, ni), ng, nxt))
            if vm[j, i]:
                continue
            nxt = (1 - li, j, i)
            if bl[1 - li][j, i] and nxt not in targets:
                continue
            ng = gc + VIA_COST
            if ng < g.get(nxt, 1e18):
                g[nxt] = ng
                came[nxt] = cur
                heapq.heappush(openh, (ng + h(j, i), ng, nxt))
        return None

    def commit(self, net, path, w):
        # split into same-layer runs, merge collinear steps
        runs, cur = [], [path[0]]
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]:
                runs.append(cur)
                self.add_via(net, b[2] * G, b[1] * G)
                cur = [b]
            else:
                cur.append(b)
        runs.append(cur)
        for run in runs:
            if len(run) < 2:
                continue
            pts = [run[0]]
            for k in range(1, len(run) - 1):
                d1 = (run[k][1] - pts[-1][1], run[k][2] - pts[-1][2])
                d2 = (run[k + 1][1] - run[k][1], run[k + 1][2] - run[k][2])
                n1 = math.hypot(*d1)
                if n1 and abs(d1[0] * d2[1] - d1[1] * d2[0]) < 1e-9 and (d1[0] * d2[0] + d1[1] * d2[1]) > 0:
                    continue
                pts.append(run[k])
            pts.append(run[-1])
            L = LAYERS[run[0][0]]
            for a, b in zip(pts, pts[1:]):
                self.add_track(net, L, a[2] * G, a[1] * G, b[2] * G, b[1] * G, w)

    def add_track(self, net, L, ax, ay, bx, by, w):
        if (ax, ay) == (bx, by):
            return
        self.tracks.append((net, L, ax, ay, bx, by, w))
        self.obs.append(Obs("seg", (L,), net, (ax, ay, bx, by, w)))

    def add_via(self, net, x, y):
        self.vias.append((net, x, y))
        self.obs.append(Obs("circle", LAYERS, net, (x, y, VIA_D / 2)))

    def route_net(self, net):
        w = self.width(net)
        groups = self.pad_groups(net)
        if len(groups) < 2:
            return True
        bl, vm = self.blocked(net, w)
        # start tree from the first pad; connect the nearest remaining pad each time
        tree = set(groups[0][1])
        left = groups[1:]
        ok = True
        while left:
            tj = np.array([t[1] for t in tree])
            ti = np.array([t[2] for t in tree])

            def dist(gr):
                o = gr[0]
                cx = (o.geom[0] + o.geom[2]) / 2 / G
                cy = (o.geom[1] + o.geom[3]) / 2 / G
                return float(np.min(np.hypot(tj - cy, ti - cx)))

            left.sort(key=dist)
            o, cells = left.pop(0)
            if cells & tree:
                tree |= cells
                continue
            allc = list(cells) + list(tree)
            js = [c[1] for c in allc]
            is_ = [c[2] for c in allc]
            path = None
            for margin in (60, 150, 10000):
                win = (max(0, min(is_) - margin), max(0, min(js) - margin),
                       min(NX, max(is_) + margin), min(NY, max(js) + margin))
                path = self.astar(list(cells), tree, bl, vm, win)
                if path:
                    break
            if not path:
                print(f"  FAILED: {net} pad at {o.geom}")
                ok = False
                continue
            self.commit(net, path, w)
            tree |= set(path) | cells
        return ok

    def gnd_vias(self):
        """Connect every top-side GND pad to a nearby via (A* on the top layer) for the bottom pour."""
        net = "GND"
        for o in list(self.obs):
            if o.net != net or o.kind != "rect" or pcbnew.F_Cu not in o.layers or pcbnew.B_Cu in o.layers:
                continue
            x1, y1, x2, y2 = o.geom
            if (x2 - x1) > 2.5 and (y2 - y1) > 2.5:   # exposed pad: vias added before routing
                continue
            bl, vm = self.blocked(net, 0.3)
            cells = [g for oo, g in self.pad_groups(net) if oo is o][0]
            cx, cy = (x1 + x2) / 2 / G, (y1 + y2) / 2 / G
            R = int(3.0 / G)
            i1, i2 = max(0, int(cx) - R), min(NX, int(cx) + R)
            j1, j2 = max(0, int(cy) - R), min(NY, int(cy) + R)
            free = (~vm[j1:j2, i1:i2]) & (~bl[0][j1:j2, i1:i2])
            js, is_ = np.nonzero(free)
            targets = {(0, j + j1, i + i1) for j, i in zip(js, is_)
                       if math.hypot(j + j1 - cy, i + i1 - cx) > 0.55 / G}
            if not targets:
                print("  no GND via for pad at", o.geom)
                continue
            top_only = [bl[0], np.ones_like(bl[1])]
            path = self.astar(list(cells), targets, top_only, np.ones_like(vm), (i1, j1, i2, j2))
            if not path:
                print("  no GND via path for pad at", o.geom)
                continue
            self.commit(net, path, 0.3)
            end = path[-1]
            self.add_via(net, end[2] * G, end[1] * G)

    @staticmethod
    def _near(seg, o):
        ax, ay, bx, by, w = seg.geom
        n = max(2, int(math.hypot(bx - ax, by - ay) / 0.05))
        for k in range(n + 1):
            t = k / n
            x, y = ax + t * (bx - ax), ay + t * (by - ay)
            if o.kind == "rect":
                x1, y1, x2, y2 = o.geom
                d = math.hypot(max(x1 - x, 0, x - x2), max(y1 - y, 0, y - y2))
                if d < CLR + w / 2 + EPS:
                    return True
            elif o.kind == "circle":
                if math.hypot(x - o.geom[0], y - o.geom[1]) < o.geom[2] + CLR + w / 2 + EPS:
                    return True
            elif o.kind == "seg":
                px, py, qx, qy, ww = o.geom
                vx, vy = qx - px, qy - py
                L2 = vx * vx + vy * vy
                tt = max(0, min(1, ((x - px) * vx + (y - py) * vy) / L2)) if L2 else 0
                if math.hypot(x - px - tt * vx, y - py - tt * vy) < ww / 2 + CLR + w / 2 + EPS:
                    return True
        return False

    def stitch(self, pitch=3.0):
        net = "GND"
        _, vm = self.blocked(net, 0.3)
        y = 2.0
        while y < B.H - 1:
            x = 2.0
            while x < B.W - 1:
                i, j = int(round(x / G)), int(round(y / G))
                lx1, ly1, lx2, ly2 = B.LOGO_BOX
                if lx1 <= x <= lx2 and ly1 <= y <= ly2:
                    x += pitch
                    continue
                if not vm[j, i]:
                    self.add_via(net, i * G, j * G)
                    vm |= mask_obs(Obs("circle", LAYERS, net, (i * G, j * G, VIA_D / 2)), CLR + VIA_D / 2 + 0.2, pcbnew.F_Cu)
                x += pitch
            y += pitch

    def write(self):
        b = self.board
        for net, L, ax, ay, bx, by, w in self.tracks:
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(B.pt(ax, ay))
            t.SetEnd(B.pt(bx, by))
            t.SetWidth(B.mm(w))
            t.SetLayer(L)
            t.SetNet(self.nets[net])
            b.Add(t)
        for net, x, y in self.vias:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(B.pt(x, y))
            v.SetWidth(B.mm(VIA_D))
            v.SetDrill(B.mm(VIA_DRILL))
            v.SetNet(self.nets[net])
            b.Add(v)


def add_zones(board):
    gnd = board.FindNet("GND")
    for L in LAYERS:
        z = pcbnew.ZONE(board)
        z.SetLayer(L)
        z.SetNet(gnd)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((0, 0), (B.W, 0), (B.W, B.H), (0, B.H)):
            ol.Append(B.mm(x), B.mm(y))
        z.SetLocalClearance(B.mm(0.25))
        z.SetMinThickness(B.mm(0.25))
        z.SetThermalReliefGap(B.mm(0.3))
        z.SetThermalReliefSpokeWidth(B.mm(0.4))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def island_vias(board, r):
    """Give every GND pour island that has no via a stitching via. Returns True if any added."""
    gnd_vias = [B.pt(x, y) for n, x, y in r.vias if n == "GND"]
    _, vm = r.blocked("GND", 0.3)
    added = False
    for z in board.Zones():
        polys = z.GetFilledPolysList(z.GetLayer())
        for k in range(polys.OutlineCount()):
            ol = polys.Outline(k)
            if any(ol.PointInside(v) for v in gnd_vias):
                continue
            bb = ol.BBox()
            x1, y1 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
            x2, y2 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
            done = False
            for j in range(int(y1 / G), int(y2 / G) + 1):
                for i in range(int(x1 / G), int(x2 / G) + 1):
                    if not (0 <= i < NX and 0 <= j < NY) or vm[j, i]:
                        continue
                    p = B.pt(i * G, j * G)
                    # via pad must sit well inside the island
                    if all(ol.PointInside(B.pt(i * G + dx, j * G + dy)) for dx, dy in
                           ((0.35, 0), (-0.35, 0), (0, 0.35), (0, -0.35), (0, 0))):
                        v = pcbnew.PCB_VIA(board)
                        v.SetPosition(p)
                        v.SetWidth(B.mm(VIA_D))
                        v.SetDrill(B.mm(VIA_DRILL))
                        v.SetNet(board.FindNet("GND"))
                        board.Add(v)
                        r.add_via("GND", i * G, j * G)
                        gnd_vias.append(p)
                        _, vm = r.blocked("GND", 0.3)
                        added = done = True
                        break
                if done:
                    break
            if not done:
                print("  island without room for a via at", (round(x1, 1), round(y1, 1)))
    return added


ORDER = ["+5V", "SC_VCC", "VDD33", "SEC_RESET_N", "SC_RST", "SC_CLK", "SC_CLK_C", "SC_IO", "SC_C4",
         "SC_C8", "SC_PRSNT_N", "SEC_RXD", "SEC_TXD", "UART_TX", "UART_RX", "RD_EN", "NDRAIN",
         "PGATE", "FB", "SW", "3V3_SW", "+3V3", "LED_A"]


def route_all(board, order):
    """Route every net in `order` on a fresh router; returns (router, nets that failed)."""
    r = Router(board)
    # exposed-pad vias first so other nets see them
    ep = board.FindFootprintByReference("U1").FindPadByNumber("25").GetPosition()
    _, vm = r.blocked("GND", 0.3)
    for dx in (-0.8, 0.0, 0.8):
        for dy in (-0.8, 0.0, 0.8):
            x = round((B.pcbnew.ToMM(ep.x) + dx) / G) * G
            y = round((B.pcbnew.ToMM(ep.y) + dy) / G) * G
            if not vm[int(round(y / G)), int(round(x / G))]:
                r.add_via("GND", x, y)
                _, vm = r.blocked("GND", 0.3)
    r.gnd_vias()          # GND pad -> via stubs first, so signals route around them
    failed = []
    for net in order:
        print("route", net)
        if not r.route_net(net):
            failed.append(net)
    return r, failed


def main():
    board = pcbnew.LoadBoard(PCB)
    for t in list(board.GetTracks()):
        board.Remove(t)
    for z in list(board.Zones()):
        board.Remove(z)
    order = list(ORDER)
    for attempt in range(8):
        r, failed = route_all(board, order)
        if not failed:
            break
        print("  attempt", attempt + 1, "failed:", ", ".join(failed), "-> routing those first")
        order = failed + [n for n in order if n not in failed]
    allok = not failed
    r.stitch()
    r.write()
    if not os.environ.get("NOZONES"):
        add_zones(board)
        for _ in range(3):
            if not island_vias(board, r):
                break
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    # remove dangling track stubs left by path merging
    for _ in range(5):
        board.BuildConnectivity()
        conn = board.GetConnectivity()
        dead = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and
                (conn.TestTrackEndpointDangling(t, False))]
        if not dead:
            break
        for t in dead:
            board.Remove(t)
        print("  removed", len(dead), "dangling stub(s)")
    board.Save(PCB)
    print("tracks", len(r.tracks), "vias", len(r.vias), "all routed" if allok else "SOME NETS FAILED")


if __name__ == "__main__":
    main()

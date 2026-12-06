#!/usr/bin/python3
"""Grid maze router for the signal nets of the BLDC driver board.

Power paths (DC bus, phase nodes, shunt nodes, ground plane) are copper zones
created by gen_pcb.py; this router only adds the thin connections: it walks an
8-direction A* search over a 0.25 mm grid on F.Cu / In2.Cu / B.Cu, keeps the
design-rule clearance around foreign copper, treats same-net zones as valid
end points and drops a via into the ground plane for every SMD ground pad.

Connections that fail are retried after ripping up the routes that block them
(with a memory of contended cells), and as a last resort the area around a
walled-in pad is cleared and rebuilt.

usage: router.py in.kicad_pcb out.kicad_pcb
"""
import heapq, math, sys, time
import numpy as np
import pcbnew
from pcbnew import ToMM, FromMM, VECTOR2I

RES = 0.25
TW = 0.25
CLR, PCLR = 0.2, 0.3
VIA_D, VIA_H = 0.6, 0.3
EDGE = 0.5
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
PROX_R = 0.8         # mm around SMD pads of other nets that tracks avoid when they can
PROX_COST = 0.8
HW = 1.6            # heuristic weight (weighted A*: far fewer expansions on long nets)
VIA_COST = 14.0
SOFT_ZONES = ("VBUS_BOTTOM", "VINF_BOTTOM")       # foreign vias may pass through these pours (they get an anti-pad)
PLANE_NET = "GND"                   # every pad of this net may simply via into inner layer 1
POWER_PREFIX = ("VBUS", "VIN", "PH_", "SH_")

DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
DCOST = [1.0, 1.4142, 1.0, 1.4142, 1.0, 1.4142, 1.0, 1.4142]
TURN = {0: 0.0, 1: 0.35, 2: 1.2}


def is_power(name):
    return name.startswith(POWER_PREFIX)


class Router:
    def __init__(self, board):
        self.b = board
        bb = board.GetBoardEdgesBoundingBox()
        self.W, self.H = ToMM(bb.GetRight()), ToMM(bb.GetBottom())
        self.nx, self.ny = int(round(self.W / RES)) + 1, int(round(self.H / RES)) + 1
        self.hard = np.zeros((3, self.ny, self.nx), np.int32)     # fixed copper + routed copper
        self.trk = np.zeros((3, self.ny, self.nx), np.int32)      # routed copper only (for rip-up)
        self.routes = {}             # key -> dict(net, tracks, vias)
        self.cur = None              # route currently being built
        self.rips = {}
        self.zblk = np.zeros((3, self.ny, self.nx), np.int32)
        self.zsoft = np.zeros((3, self.ny, self.nx), bool)
        self.novia = np.zeros((self.ny, self.nx), bool)
        self.ztarget = {}            # net -> bool[3,ny,nx]
        self.pads = []
        self.netname = {}
        self.fixed = {}              # net -> [(layer, ix, iy)] of copper drawn by hand before routing
        self.plane_now = False
        self.YY, self.XX = np.mgrid[0:self.ny, 0:self.nx]
        self.load()

    # ---------------------------------------------------------------- stamping
    def _win(self, x1, y1, x2, y2):
        ix1 = max(0, int(math.ceil(x1 / RES - 1e-6)))
        ix2 = min(self.nx - 1, int(math.floor(x2 / RES + 1e-6)))
        iy1 = max(0, int(math.ceil(y1 / RES - 1e-6)))
        iy2 = min(self.ny - 1, int(math.floor(y2 / RES + 1e-6)))
        return ix1, iy1, ix2, iy2

    def _stamp(self, l, ix1, iy1, ix2, iy2, net, mask=None):
        if ix2 < ix1 or iy2 < iy1:
            return
        for arr in ((self.hard, self.trk) if self.cur is not None else (self.hard,)):
            sub = arr[l, iy1:iy2 + 1, ix1:ix2 + 1]
            m = np.ones(sub.shape, bool) if mask is None else mask
            if net <= 0:
                sub[m] = -1
                continue
            conflict = m & (sub != 0) & (sub != net)
            sub[m & (sub == 0)] = net
            sub[conflict] = -1

    def stamp_rect(self, l, x1, y1, x2, y2, r, net):
        self._stamp(l, *self._win(x1 - r, y1 - r, x2 + r, y2 + r), net)

    def stamp_seg(self, l, x1, y1, x2, y2, r, net):
        ix1, iy1, ix2, iy2 = self._win(min(x1, x2) - r, min(y1, y2) - r, max(x1, x2) + r, max(y1, y2) + r)
        if ix2 < ix1 or iy2 < iy1:
            return
        X = self.XX[iy1:iy2 + 1, ix1:ix2 + 1] * RES
        Y = self.YY[iy1:iy2 + 1, ix1:ix2 + 1] * RES
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = np.zeros(X.shape) if L2 == 0 else np.clip(((X - x1) * dx + (Y - y1) * dy) / L2, 0, 1)
        d2 = (X - (x1 + t * dx)) ** 2 + (Y - (y1 + t * dy)) ** 2
        self._stamp(l, ix1, iy1, ix2, iy2, net, d2 <= r * r)

    # ---------------------------------------------------------------- board -> grid
    def load(self):
        b = self.b
        for n in range(b.GetNetCount()):
            ni = b.FindNet(n)
            if ni:
                self.netname[n] = ni.GetNetname()
        for l in range(3):                       # board edge keep-out
            k = int(round(EDGE / RES))
            self.hard[l, :k + 1, :] = -1; self.hard[l, -k - 1:, :] = -1
            self.hard[l, :, :k + 1] = -1; self.hard[l, :, -k - 1:] = -1
        for fp in b.GetFootprints():
            ref = fp.GetReference()
            for pad in fp.Pads():
                if ref.startswith("NT") and pad.GetNumber() == "1":
                    continue                     # net-tie pad 1 sits on the shunt pad of its own net
                bb = pad.GetBoundingBox()
                x1, y1, x2, y2 = ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())
                net = pad.GetNetCode()
                name = pad.GetNetname()
                att = pad.GetAttribute()
                if att == pcbnew.PAD_ATTRIB_NPTH:
                    d = ToMM(pad.GetDrillSize().x) / 2
                    c = pad.GetPosition()
                    for l in range(3):
                        self.stamp_seg(l, ToMM(c.x), ToMM(c.y), ToMM(c.x), ToMM(c.y), d + 0.3 + TW / 2, -1)
                    continue
                ls = [i for i, L in enumerate(LAYERS) if pad.IsOnLayer(L)]
                if not ls:
                    continue
                r = (PCLR if is_power(name) else CLR) + TW / 2 + 0.02
                for l in ls:
                    self.stamp_rect(l, x1, y1, x2, y2, r, net if net > 0 else -1)
                c = pad.GetPosition()
                smd = att == pcbnew.PAD_ATTRIB_SMD
                if smd:
                    ix1, iy1, ix2, iy2 = self._win(x1 - VIA_D / 2 - 0.1, y1 - VIA_D / 2 - 0.1, x2 + VIA_D / 2 + 0.1, y2 + VIA_D / 2 + 0.1)
                    self.novia[iy1:iy2 + 1, ix1:ix2 + 1] = True
                if net > 0:
                    self.pads.append(dict(ref=ref, num=pad.GetNumber(), net=net, name=name, box=(x1, y1, x2, y2),
                                          c=(ToMM(c.x), ToMM(c.y)), layers=ls, smd=smd))
        for t in b.GetTracks():
            net = t.GetNetCode()
            fx = self.fixed.setdefault(net, [])  # hand-placed copper: part of the net's connected tree
            if t.GetClass() == "PCB_VIA":
                p = t.GetPosition()
                self.mark_via(ToMM(p.x), ToMM(p.y), net, ToMM(t.GetWidth()))
                fx += [(l, int(round(ToMM(p.x) / RES)), int(round(ToMM(p.y) / RES))) for l in range(3)]
            else:
                l = LAYERS.index(t.GetLayer()) if t.GetLayer() in LAYERS else None
                if l is not None:
                    s, e = t.GetStart(), t.GetEnd()
                    xa, ya, xb, yb = ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)
                    self.stamp_seg(l, xa, ya, xb, yb, ToMM(t.GetWidth()) / 2 + CLR + TW / 2 + 0.02, net)
                    n = max(1, int(math.hypot(xb - xa, yb - ya) / (RES / 2)))
                    fx += [(l, int(round((xa + (xb - xa) * i / n) / RES)), int(round((ya + (yb - ya) * i / n) / RES)))
                           for i in range(n + 1)]
        for z in b.Zones():
            if z.GetIsRuleArea():
                continue
            if z.GetLayer() not in LAYERS:
                continue
            l = LAYERS.index(z.GetLayer())
            net = z.GetNetCode()
            ol = z.Outline().Outline(0)
            pts = [(ToMM(ol.CPoint(i).x), ToMM(ol.CPoint(i).y)) for i in range(ol.PointCount())]
            inside = self.raster(pts)
            blk = self.dilate(inside, 2)
            cur = self.zblk[l]
            cur[blk & (cur != 0) & (cur != net)] = -1
            cur[blk & (cur == 0)] = net
            if z.GetZoneName() in SOFT_ZONES:
                self.zsoft[l] |= blk
            tg = self.ztarget.setdefault(net, np.zeros((3, self.ny, self.nx), bool))
            tg[l] |= ~self.dilate(~inside, 3)
        self.base = self.hard.copy()
        self.novia_base = self.novia.copy()
        self.prox = np.zeros((3, self.ny, self.nx), np.int32)
        for p in self.pads:
            if not p["smd"]:
                continue
            x1, y1, x2, y2 = p["box"]
            ix1, iy1, ix2, iy2 = self._win(x1 - PROX_R, y1 - PROX_R, x2 + PROX_R, y2 + PROX_R)
            for l in p["layers"]:
                sub = self.prox[l, iy1:iy2 + 1, ix1:ix2 + 1]
                sub[(sub != 0) & (sub != p["net"])] = -1
                sub[sub == 0] = p["net"]
        self.hist = {}

    def rebuild(self):
        """recompute the obstacle maps from the fixed copper plus all surviving routes"""
        self.hard = self.base.copy()
        self.trk[:] = 0
        self.novia = self.novia_base.copy()
        for key, r in self.routes.items():
            self.cur = r
            power = is_power(self.netname[r["net"]])
            rt = TW / 2 + (PCLR if power else CLR) + TW / 2 + 0.03
            for (l, xa, ya, xb, yb) in r["tracks"]:
                self.stamp_seg(l, xa, ya, xb, yb, rt, r["net"])
            for (x, y) in r["vias"]:
                self.mark_via(x, y, r["net"])
        self.cur = None

    def raster(self, pts):
        X, Y = self.XX * RES, self.YY * RES
        inside = np.zeros(X.shape, bool)
        n = len(pts)
        for i in range(n):
            (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % n]
            if ya == yb:
                continue
            cond = ((ya > Y) != (yb > Y)) & (X < (xb - xa) * (Y - ya) / (yb - ya) + xa)
            inside ^= cond
        return inside

    @staticmethod
    def dilate(m, k):
        out = m.copy()
        for _ in range(k):
            o = out.copy()
            o[1:, :] |= out[:-1, :]; o[:-1, :] |= out[1:, :]
            o[:, 1:] |= out[:, :-1]; o[:, :-1] |= out[:, 1:]
            o[1:, 1:] |= out[:-1, :-1]; o[:-1, :-1] |= out[1:, 1:]
            o[1:, :-1] |= out[:-1, 1:]; o[:-1, 1:] |= out[1:, :-1]
            out = o
        return out

    def mark_via(self, x, y, net, dia=VIA_D):
        for l in range(3):
            self.stamp_seg(l, x, y, x, y, dia / 2 + CLR + TW / 2 + 0.03, net)
        ix1, iy1, ix2, iy2 = self._win(x - dia - 0.25, y - dia - 0.25, x + dia + 0.25, y + dia + 0.25)
        self.novia[iy1:iy2 + 1, ix1:ix2 + 1] = True      # keeps via-to-via spacing

    # ---------------------------------------------------------------- per-net maps
    def maps(self, net, relaxed=False):
        name = self.netname.get(net, "")
        H = self.base if relaxed else self.hard
        hf = (H == 0) | (H == net)
        zf = (self.zblk == 0) | (self.zblk == net)
        free = hf & zf
        own = np.zeros_like(free)
        for p in self.pads:
            if p["net"] == net:
                for l in p["layers"]:
                    ix1, iy1, ix2, iy2 = self._win(*p["box"])
                    own[l, iy1:iy2 + 1, ix1:ix2 + 1] = True
        if is_power(name):                         # power class needs 0.3 mm: stay one more cell away
            er = np.stack([~self.dilate(~free[l], 1) for l in range(3)])
            free = er | (free & own) | (free & self.ztarget.get(net, np.zeros_like(free)))
        e0 = ~self.dilate(~free[0], 1)
        e1 = ~self.dilate(~hf[1], 1)
        fb = hf[2] & (zf[2] | self.zsoft[2])
        e2 = ~self.dilate(~fb, 1)
        viaok = e0 & e1 & e2 & ~(self.novia_base if relaxed else self.novia)
        self.proxb = ((self.prox != 0) & (self.prox != net)).tobytes()
        if relaxed:
            pen = (self.trk != 0) & (self.trk != net)
            penv = self.dilate(pen[0] | pen[1] | pen[2], 2) | (self.novia & ~self.novia_base)
            return free, viaok, pen, penv
        return free, viaok

    def pad_cells(self, p):
        x1, y1, x2, y2 = p["box"]
        ix1, iy1, ix2, iy2 = self._win(x1 + 0.04, y1 + 0.04, x2 - 0.04, y2 - 0.04)
        cells = [(ix, iy) for iy in range(iy1, iy2 + 1) for ix in range(ix1, ix2 + 1)]
        if not cells:
            cells = [(int(round(p["c"][0] / RES)), int(round(p["c"][1] / RES)))]
        return cells

    # ---------------------------------------------------------------- A*
    def search(self, net, src_pad, tree, rects, free, viaok, plane, limit=2500000, pen=None, penv=None):
        nx, ny = self.nx, self.ny
        nl = nx * ny
        freeb = free.tobytes()
        viab = viaok.tobytes()
        treeb = tree.tobytes()
        penb = pen.tobytes() if pen is not None else None
        penvb = penv.tobytes() if penv is not None else None
        PEN = 60.0
        proxb = self.proxb
        hist = self.hist

        def h(x, y):
            best = 1e9
            for (a, b, c, d) in rects:
                dx = a - x if x < a else (x - c if x > c else 0)
                dy = b - y if y < b else (y - d if y > d else 0)
                v = max(dx, dy) + 0.4142 * min(dx, dy)
                if v < best:
                    best = v
            return best * HW if rects else 0.0

        hf = (lambda x, y: 0.0) if plane and not rects else h
        openq = []
        g = {}
        parent = {}
        for (ix, iy) in self.pad_cells(src_pad):
            for l in src_pad["layers"]:
                idx = l * nl + iy * nx + ix
                if not freeb[idx]:
                    continue
                s = idx * 9 + 8
                g[s] = 0.0
                heapq.heappush(openq, (hf(ix, iy), 0.0, s))
        count = 0
        goal = None
        while openq:
            f, gc, s = heapq.heappop(openq)
            if g.get(s, 1e18) < gc - 1e-9:
                continue
            idx, d = divmod(s, 9)
            if idx < 0:                       # pseudo node: via into the plane
                goal = s
                break
            l, rem = divmod(idx, nl)
            y, x = divmod(rem, nx)
            if treeb[idx] and gc > 0:
                goal = s
                break
            if treeb[idx] and gc == 0 and not src_pad.get("force"):
                goal = s
                break
            count += 1
            if count > limit:
                break
            for nd in range(8):
                if d != 8:
                    turn = min((nd - d) % 8, (d - nd) % 8)
                    if turn > 2:
                        continue
                    tc = TURN[turn]
                else:
                    tc = 0.0
                dx, dy = DIRS[nd]
                X, Y = x + dx, y + dy
                if X < 0 or Y < 0 or X >= nx or Y >= ny:
                    continue
                nidx = l * nl + Y * nx + X
                if not freeb[nidx]:
                    continue
                if nd & 1 and not (freeb[l * nl + y * nx + X] and freeb[l * nl + Y * nx + x]):
                    continue
                ns = nidx * 9 + nd
                ng = gc + DCOST[nd] * (1.0 if l != 1 else 1.05) + tc
                if proxb[nidx]:
                    ng += PROX_COST
                if hist:
                    ng += hist.get(nidx, 0.0)
                if penb is not None and penb[nidx]:
                    ng += PEN
                if ng < g.get(ns, 1e18):
                    g[ns] = ng
                    parent[ns] = s
                    heapq.heappush(openq, (ng + hf(X, Y), ng, ns))
            if viab[rem]:
                vpen = PEN * 2 if (penvb is not None and penvb[rem]) else 0.0
                if plane:
                    ns = -(idx + 1) * 9
                    ng = gc + VIA_COST * 0.6 + vpen
                    if ng < g.get(ns, 1e18):
                        g[ns] = ng
                        parent[ns] = s
                        heapq.heappush(openq, (ng, ng, ns))
                for l2 in range(3):
                    if l2 == l:
                        continue
                    nidx = l2 * nl + rem
                    if not freeb[nidx]:
                        continue
                    ns = nidx * 9 + 8
                    ng = gc + VIA_COST + vpen
                    if ng < g.get(ns, 1e18):
                        g[ns] = ng
                        parent[ns] = s
                        heapq.heappush(openq, (ng + hf(x, y), ng, ns))
        if goal is None:
            return None
        path = []
        s = goal
        while True:
            idx, d = divmod(s, 9)
            if idx < 0:
                path.append(("via",))
            else:
                l, rem = divmod(idx, nl)
                y, x = divmod(rem, nx)
                path.append((l, x, y))
            if s not in parent:
                break
            s = parent[s]
        path.reverse()
        return path

    # ---------------------------------------------------------------- commit a path
    def commit(self, net, path, src_pad, tree, power):
        r_trk = TW / 2 + (PCLR if power else CLR) + TW / 2 + 0.03
        pts = [p for p in path if p[0] != "via"]
        plane_via = path[-1][0] == "via"
        # stub from the exact pad centre to the first grid node
        l0, x0, y0 = pts[0]
        cx, cy = src_pad["c"]
        segs = []
        if abs(cx - x0 * RES) > 1e-6 or abs(cy - y0 * RES) > 1e-6:
            segs.append((l0, cx, cy, x0 * RES, y0 * RES))
        run = [pts[0]]
        for a, bpt in zip(pts, pts[1:]):
            if a[0] != bpt[0]:
                self.add_via(net, a[1] * RES, a[2] * RES)
                segs += self.runs(run)
                run = [bpt]
            else:
                run.append(bpt)
        segs += self.runs(run)
        if plane_via:
            self.add_via(net, pts[-1][1] * RES, pts[-1][2] * RES)
        else:                                    # stub onto the centre of the pad we landed on
            l, x, y = pts[-1]
            for p in self.pads:
                if p["net"] == net and l in p["layers"] and p is not src_pad:
                    x1, y1, x2, y2 = p["box"]
                    if x1 <= x * RES <= x2 and y1 <= y * RES <= y2:
                        if (x2 - x1) < 3.0 and (y2 - y1) < 3.0 and (abs(p["c"][0] - x * RES) > 1e-6 or abs(p["c"][1] - y * RES) > 1e-6):
                            segs.append((l, x * RES, y * RES, p["c"][0], p["c"][1]))
                        break
        for (l, xa, ya, xb, yb) in segs:
            self.cur["tracks"].append((l, xa, ya, xb, yb))
            self.stamp_seg(l, xa, ya, xb, yb, r_trk, net)
        if not self.plane_now:
            for (l, x, y) in pts:
                tree[l, y, x] = True
            xs = [p[1] for p in pts]; ys = [p[2] for p in pts]
            self.cur_rects.append((min(xs), min(ys), max(xs), max(ys)))

    @staticmethod
    def runs(run):
        out = []
        if len(run) < 2:
            return out
        l = run[0][0]
        start = run[0]
        prev = run[0]
        pd = None
        for p in run[1:]:
            d = (p[1] - prev[1], p[2] - prev[2])
            if pd is not None and d != pd:
                out.append((l, start[1] * RES, start[2] * RES, prev[1] * RES, prev[2] * RES))
                start = prev
            pd = d
            prev = p
        out.append((l, start[1] * RES, start[2] * RES, prev[1] * RES, prev[2] * RES))
        return out

    def add_via(self, net, x, y):
        self.cur["vias"].append((x, y))
        self.mark_via(x, y, net)

    # ---------------------------------------------------------------- net level
    def route_net(self, net):
        """route every pad of a net; returns (failed pads, blocking route keys)"""
        name = self.netname[net]
        pads = [p for p in self.pads if p["net"] == net]
        plane = name == PLANE_NET
        self.plane_now = plane
        power = is_power(name)
        tree = np.zeros((3, self.ny, self.nx), bool)
        rects = []
        self.cur_rects = rects
        zt = self.ztarget.get(net)
        todo = list(pads)
        if zt is not None:
            hfree = np.stack([~self.dilate(~((self.base[l] == 0) | (self.base[l] == net)), 1) for l in range(3)])
            tree |= zt & hfree
            for l in range(3):
                ys, xs = np.nonzero(tree[l])
                if len(xs):
                    rects.append((xs.min(), ys.min(), xs.max(), ys.max()))
        fx = self.fixed.get(net)
        if fx and not plane:
            for (l, ix, iy) in fx:
                tree[l, iy, ix] = True
            rects.append((min(c[1] for c in fx), min(c[2] for c in fx), max(c[1] for c in fx), max(c[2] for c in fx)))
        done = []
        for p in list(todo):                      # pads already sitting in their zone / in the plane
            cix, ciy = int(round(p["c"][0] / RES)), int(round(p["c"][1] / RES))
            inz = zt is not None and any(zt[l, ciy, cix] for l in p["layers"])
            if inz or (plane and not p["smd"]):
                todo.remove(p); done.append(p)
        if not done and not rects:
            first = max(todo, key=lambda p: (not p["smd"], (p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1])))
            todo.remove(first); done.append(first)
        grew = True                              # pads stacked on a connected pad (thermal vias under an EP ...)
        while grew:
            grew = False
            for p in list(todo):
                for q in done:
                    if q["ref"] == p["ref"] and q["num"] == p["num"] and set(q["layers"]) & set(p["layers"]) and \
                            p["box"][0] < q["box"][2] and q["box"][0] < p["box"][2] and \
                            p["box"][1] < q["box"][3] and q["box"][1] < p["box"][3]:
                        todo.remove(p); done.append(p); grew = True
                        break
        for p in done:
            self.join(tree, rects, p)
        fails, blockers = [], set()
        while todo:
            def dist(p):
                best = 1e9
                for q in done:
                    best = min(best, abs(p["c"][0] - q["c"][0]) + abs(p["c"][1] - q["c"][1]))
                for (a, b, c, d) in rects[:3]:
                    dx = max(a * RES - p["c"][0], 0, p["c"][0] - c * RES)
                    dy = max(b * RES - p["c"][1], 0, p["c"][1] - d * RES)
                    best = min(best, dx + dy)
                return best
            p = min(todo, key=dist)
            todo.remove(p)
            key = (net, p["ref"], p["num"]) if plane else net
            if plane and key in self.routes and (self.routes[key]["tracks"] or self.routes[key]["vias"]):
                done.append(p)                    # this pad's plane drop survived earlier passes
                continue
            if key not in self.routes:
                self.routes[key] = dict(net=net, tracks=[], vias=[])
            self.cur = self.routes[key]
            free, viaok = self.maps(net)
            path = self.search(net, p, tree, rects, free, viaok, plane)
            src = p
            if path is None and not plane and done:
                # search the other way round: out of the (often congested) connected end towards this pad
                t2 = np.zeros((3, self.ny, self.nx), bool)
                r2 = []
                self.join(t2, r2, p)
                q = min(done, key=lambda q: abs(p["c"][0] - q["c"][0]) + abs(p["c"][1] - q["c"][1]))
                path = self.search(net, q, t2, r2, free, viaok, False, limit=4000000)
                src = q
            if path is None:
                self.cur = None
                fails.append(p)
                free, viaok, pen, penv = self.maps(net, relaxed=True)
                rp = self.search(net, p, tree, rects, free, viaok, plane, pen=pen, penv=penv)
                if rp is not None:
                    blockers |= self.blockers_of(net, rp)
                continue
            if not (len([q for q in path if q[0] != "via"]) == 1 and path[-1][0] != "via"):
                self.commit(net, path, src, tree, power)
            self.cur = None
            done.append(p)
            if not plane:
                self.join(tree, rects, p)
        return fails, blockers

    def join(self, tree, rects, p):
        """make a pad part of the already-connected tree of its net"""
        cells = self.pad_cells(p)
        for l in p["layers"]:
            for (ix, iy) in cells:
                tree[l, iy, ix] = True
        xs = [c[0] for c in cells]; ys = [c[1] for c in cells]
        rects.append((min(xs), min(ys), max(xs), max(ys)))

    def blockers_of(self, net, path):
        """route keys whose copper a relaxed path runs into"""
        pts = [p for p in path if p[0] != "via"]
        cells = set()
        for i, (l, x, y) in enumerate(pts):
            isvia = (i + 1 < len(pts) and pts[i + 1][0] != l) or (i > 0 and pts[i - 1][0] != l) or \
                    (i == len(pts) - 1 and path[-1][0] == "via")
            if isvia:
                for ll in range(3):
                    for dx in (-2, -1, 0, 1, 2):
                        for dy in (-2, -1, 0, 1, 2):
                            cells.add((ll, x + dx, y + dy))
            else:
                cells.add((l, x, y))
        hot = [(l, x, y) for (l, x, y) in cells
               if 0 <= x < self.nx and 0 <= y < self.ny and self.trk[l, y, x] not in (0, net)]
        nl = self.nx * self.ny
        for (l, x, y) in hot:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    k = l * nl + (y + dy) * self.nx + (x + dx)
                    self.hist[k] = min(self.hist.get(k, 0.0) + (2.0 if dx == 0 and dy == 0 else 1.0), 30.0)
        keys = set()
        for (l, x, y) in hot:
            px, py = x * RES, y * RES
            for key, r in self.routes.items():
                if r["net"] == net or key in keys:
                    continue
                hit = False
                for (tl, xa, ya, xb, yb) in r["tracks"]:
                    if tl != l:
                        continue
                    dx, dy = xb - xa, yb - ya
                    L2 = dx * dx + dy * dy
                    t = 0 if L2 == 0 else max(0, min(1, ((px - xa) * dx + (py - ya) * dy) / L2))
                    if (px - xa - t * dx) ** 2 + (py - ya - t * dy) ** 2 < 0.75 ** 2:
                        hit = True
                        break
                if not hit:
                    for (vx, vy) in r["vias"]:
                        if (px - vx) ** 2 + (py - vy) ** 2 < 1.1 ** 2:
                            hit = True
                            break
                if hit:
                    keys.add(key)
        return keys

    def near_keys(self, net, padlist, radius):
        """routes of other nets that have copper within `radius` mm of the given pads"""
        boxes = []
        for (ref, num) in padlist:
            for p in self.pads:
                if p["ref"] == ref and p["num"] == num and p["net"] == net:
                    x1, y1, x2, y2 = p["box"]
                    boxes.append((x1 - radius, y1 - radius, x2 + radius, y2 + radius))
        keys = set()
        for key, rt in self.routes.items():
            if rt["net"] == net and not isinstance(key, tuple):
                continue
            pts = list(rt["vias"])
            for (l, xa, ya, xb, yb) in rt["tracks"]:
                n = max(1, int(math.hypot(xb - xa, yb - ya) / 0.25))
                pts += [(xa + (xb - xa) * i / n, ya + (yb - ya) * i / n) for i in range(n + 1)]
            if any(x1 <= x <= x2 and y1 <= y <= y2 for (x, y) in pts for (x1, y1, x2, y2) in boxes):
                keys.add(key)
        return keys

    def rip(self, key):
        self.routes.pop(key, None)
        self.rips[key] = self.rips.get(key, 0) + 1

    def run(self):
        nets = {}
        for p in self.pads:
            nets.setdefault(p["net"], []).append(p)
        plane_code = [n for n in nets if self.netname[n] == PLANE_NET][0]

        def span(net):
            ps = nets[net]
            xs = [p["c"][0] for p in ps]; ys = [p["c"][1] for p in ps]
            return (max(xs) - min(xs)) + (max(ys) - min(ys))
        order = sorted((n for n in nets if len(nets[n]) >= 2 or n in self.ztarget), key=span)
        order.remove(plane_code)
        order.insert(0, plane_code)
        t0 = time.time()
        from collections import deque
        failed = {}
        state = {"budget": 700}

        def drain(queue):
            while queue:
                net = queue.popleft()
                name = self.netname[net]
                if name != PLANE_NET and self.routes.pop(net, None) is not None:
                    self.rebuild()
                fails, blockers = self.route_net(net)
                if not fails:
                    failed.pop(net, None)
                    continue
                # do not rip nets that were already ripped too often
                blockers = {k for k in blockers if self.rips.get(k, 0) < 7}
                if blockers and state["budget"] > 0:
                    state["budget"] -= 1
                    for k in blockers:
                        self.rip(k)
                    if name != PLANE_NET:
                        self.routes.pop(net, None)
                    self.rebuild()
                    redo = []
                    for k in blockers:
                        n2 = k[0] if isinstance(k, tuple) else k
                        if n2 not in redo:
                            redo.append(n2)
                    for n2 in reversed(redo):
                        if n2 in queue:
                            queue.remove(n2)
                        queue.appendleft(n2)
                    if net in queue:
                        queue.remove(net)
                    queue.appendleft(net)
                    print(f"  rip-up for {name}: {sorted(self.netname[k[0] if isinstance(k, tuple) else k] for k in blockers)}")
                else:
                    failed[net] = [(p["ref"], p["num"]) for p in fails]

        drain(deque(order))
        # last resort for pads that are walled in: clear everything routed around them, connect them first,
        # then put the removed connections back
        for radius in (1.5, 2.5, 4.0, 6.0):
            for net in list(failed):
                keys = self.near_keys(net, failed[net], radius)
                if not keys:
                    continue
                print(f"  clearing {radius} mm around {self.netname[net]} {failed[net]}: "
                      f"{sorted(set(self.netname[k[0] if isinstance(k, tuple) else k] for k in keys))}")
                for k in keys:
                    self.routes.pop(k, None)
                if self.netname[net] != PLANE_NET:
                    self.routes.pop(net, None)
                self.rebuild()
                del failed[net]
                redo = [net]
                for k in keys:
                    n2 = k[0] if isinstance(k, tuple) else k
                    if n2 not in redo:
                        redo.append(n2)
                drain(deque(redo))
            if not failed:
                break
        budget = state["budget"]
        ntr = sum(len(r["tracks"]) for r in self.routes.values())
        nvi = sum(len(r["vias"]) for r in self.routes.values())
        nfail = sum(len(v) for v in failed.values())
        print(f"routed in {time.time()-t0:.0f} s: {ntr} segments, {nvi} vias, {nfail} unrouted pads, budget left {budget}")
        for net, v in failed.items():
            print("  UNROUTED", self.netname[net], v)
        return failed

    def write(self, out):
        b = self.b
        for r in self.routes.values():
            for (l, xa, ya, xb, yb) in r["tracks"]:
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(VECTOR2I(FromMM(xa), FromMM(ya))); t.SetEnd(VECTOR2I(FromMM(xb), FromMM(yb)))
                t.SetWidth(FromMM(TW)); t.SetLayer(LAYERS[l]); t.SetNetCode(r["net"])
                b.Add(t)
            for (x, y) in r["vias"]:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(VECTOR2I(FromMM(x), FromMM(y)))
                v.SetWidth(FromMM(VIA_D)); v.SetDrill(FromMM(VIA_H))
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNetCode(r["net"])
                b.Add(v)
        pcbnew.SaveBoard(out, b)


if __name__ == "__main__":
    board = pcbnew.LoadBoard(sys.argv[1])
    r = Router(board)
    fails = r.run()
    r.write(sys.argv[2])
    sys.exit(1 if fails else 0)

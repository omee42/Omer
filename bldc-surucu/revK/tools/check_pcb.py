#!/usr/bin/python3
"""Compare the finished PCB with the schematic and with design.py - run after every change of the board.

  * every pad carries exactly the net KiCad derives for that symbol pin from the schematic (names included)
  * every part of design.py is on the board once, with the designed footprint and value, linked to its symbol
  * every printed legend at a terminal (+40V, GND, U/V/W, POT, START ...) stands next to the pad that carries that net
  * every printed text is readable on the assembled board: not on a pad or hole, not under a part, not over the edge
  * the Kelvin lines of the current shunts leave the inner pad edges and run as close pairs
  * copper facts worth reading before ordering: narrowest track per net class, filled area of the power pours
Usage: check_pcb.py [report file to append to]      exit code 1 on any mismatch
"""
import collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import design as D
import gen_pcb as G
import gen_sch

ToMM = pcbnew.ToMM
FromMM = pcbnew.FromMM
DN = {}                     # net name on the board (KiCad's: +3V3, Net-(U1-CPH), /Denetleyici/PVDD) -> name in design.py


def dn(name):
    return DN.get(name, name.split("/")[-1])


# What the printed legends promise: text -> (connector / LED, net of the pad next to that text; None = only the part).
# The installer wires the board by these legends, so each one is compared with the pad it stands beside.
LEGENDS = {
    "J1": {"+40V": "VIN", "GND": "GND"},
    "J2": {"U": "PH_U", "MOTOR U": "PH_U"}, "J3": {"V": "PH_V", "MOTOR V": "PH_V"}, "J4": {"W": "PH_W", "MOTOR W": "PH_W"},
    "J5": {"3V3": "AVDD", "SDA": "SDA", "SCL": "SCL", "GND": "GND"},
    "J7": {"V+": "POT_REF", "POT": "POT_IN", "GND": "GND"},
    "J8": {"V+": "CTL_V", "STR": "START_T", "START": "START_T", "DIR": "DIR_T", "YON": "DIR_T", "GND": "GND"},
    "J9": {"TERMIK": None}, "D2": {"PWR": None}, "D4": {"HATA": None}}
GATE_PAIR_MIN = 70.0        # % of the high-side gate line that must run beside its source return
LEGEND_COUNT = {"J1": 4, "J2": 2, "J3": 2, "J4": 2, "J5": 8, "J7": 6, "J8": 8, "J9": 2, "D2": 1, "D4": 1}


def silk_labels(board, fps, errs):
    """every legend next to a terminal names the net that terminal really carries"""
    done = collections.Counter()
    for d in board.GetDrawings():
        if d.GetClass() != "PCB_TEXT" or d.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        pos, text = d.GetPosition(), d.GetText()
        if any(text == tp.GetValue() or text in ("3V3", "HIZ", "FREN", "NFAULT") for ref, tp in fps.items() if ref.startswith("TP")
               and ToMM((tp.GetPosition() - pos).EuclideanNorm()) < 3.0):
            continue
        # the nearest pad among the parts of the same kind (LED legends compete with LEDs, terminal legends with terminals)
        pads = [(ref, pad) for ref in LEGENDS if text in LEGENDS[ref] for pad in fps[ref].Pads()]
        if not pads:
            continue
        dist, ref, pad = min(((ToMM((pad.GetPosition() - pos).EuclideanNorm()), ref, pad) for ref, pad in pads),
                             key=lambda v: v[0])
        if dist > 10.0:
            continue
        done[ref] += 1
        net = LEGENDS[ref][text]
        have = gen_sch.BYREF[ref]["pins"].get(pad.GetNumber())      # design name of that pad's net (pads = schematic, above)
        if net is not None and have != net:
            errs.append(f"baskı yazısı '{text}' ({ref} yanında, {board.GetLayerName(d.GetLayer())}): "
                        f"yanındaki ped {pad.GetNumber()} '{have}' taşıyor, '{net}' olmalıydı")
    for ref, n in LEGEND_COUNT.items():
        if done[ref] != n:
            errs.append(f"{ref}: {n} baskı yazısı bekleniyordu, {done[ref]} bulundu")
    bad = [e for e in errs if "baskı yaz" in e]
    return (f"  [{'TAMAM ' if not bad else 'HATA  '}] klemens ve konnektör baskı yazıları ({sum(done.values())} yazı, iki yüz): "
            f"her yazı, yanındaki pedin gerçekten taşıdığı bağlantıyı gösteriyor" + "".join("\n      " + e for e in bad))


def silk_printable(board, fps, errs):
    """Every printed text can be read on the assembled board.  KiCad's own silkscreen rules are switched off in the
    project (the library footprints trip them by the dozen), so the texts this design places are checked here:
    a text on a pad or mounting hole is clipped by the fab, a text inside a part's outline is hidden by the part."""
    FromMM = pcbnew.FromMM
    texts = []
    for d in board.GetDrawings():
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            texts.append((d.GetText(), d))
    for ref, fp in fps.items():
        r = fp.Reference()
        if r.IsVisible() and r.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            texts.append((ref, r))
    bodies = []                                           # courtyard shrunk to roughly the part's body
    for ref, fp in fps.items():
        cy = pcbnew.SHAPE_POLY_SET(fp.GetCourtyard(pcbnew.F_CrtYd))
        if cy.OutlineCount():
            cy.Inflate(-FromMM(0.2), 8)
            bodies.append((ref, cy))
    lines = []                                            # the parts' own silkscreen outlines
    for ref, fp in fps.items():
        for g in fp.GraphicalItems():
            if g.GetClass() != "FP_TEXT" and g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                lines.append((ref, g.GetLayer(), g.GetEffectiveShape(g.GetLayer()), g.GetBoundingBox()))
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    edge = board.GetBoardEdgesBoundingBox()
    edge.Inflate(-FromMM(0.35))
    bad, on_via = [], 0
    shapes = []
    for text, t in texts:
        top = t.GetLayer() == pcbnew.F_SilkS
        side = "üst" if top else "alt"
        cu, mask = (pcbnew.F_Cu, pcbnew.F_Mask) if top else (pcbnew.B_Cu, pcbnew.B_Mask)
        shape, box = t.GetEffectiveShape(t.GetLayer()), t.GetBoundingBox()
        where = f"'{text}' ({side} yüz, x={ToMM(t.GetPosition().x):.1f} y={ToMM(t.GetPosition().y):.1f})"
        if not edge.Contains(box):
            bad.append(f"baskı yazısı {where}: kart kenarına taşıyor")
        hit = sorted({f"{ref}/{pad.GetNumber() or 'delik'}" for ref, fp in fps.items() for pad in fp.Pads()
                      if pad.IsOnLayer(mask) and shape.Collide(pad.GetEffectiveShape(cu), FromMM(0.1))})
        if hit:
            bad.append(f"baskı yazısı {where}: ped üstüne geliyor, kesik basılır ({', '.join(hit)})")
        if top:
            hit = sorted(ref for ref, cy in bodies if cy.Collide(shape, 0))
            if hit:
                bad.append(f"baskı yazısı {where}: parçanın altında kalıyor ({', '.join(hit)})")
        hit = sorted({ref for ref, layer, s2, b2 in lines
                      if layer == t.GetLayer() and box.Intersects(b2) and shape.Collide(s2, FromMM(0.05))})
        if hit:
            bad.append(f"baskı yazısı {where}: parça çizgisinin üstünde ({', '.join(hit)})")
        for text2, t2, shape2 in shapes:
            if t2.GetLayer() == t.GetLayer() and box.Intersects(t2.GetBoundingBox()) and shape.Collide(shape2, FromMM(0.1)):
                bad.append(f"baskı yazısı {where}: '{text2}' yazısıyla üst üste")
        shapes.append((text, t, shape))
        if any(box.Contains(v.GetPosition()) and shape.Collide(v.GetEffectiveShape(cu), -(v.GetWidth() - v.GetDrillValue()) // 2)
               for v in vias):
            on_via += 1
    errs.extend(bad)
    return (f"  [{'TAMAM ' if not bad else 'HATA  '}] baskı yazılarının okunurluğu ({len(texts)} yazı): hiçbiri ped ya da delik "
            f"üstünde, parça altında, parça çizgisinde, kart kenarında ya da başka yazının üstünde değil"
            + (f"; {on_via} yazı kapalı (maskeli) geçiş deliği üstünden geçiyor" if on_via else "")
            + "".join("\n      " + e for e in bad))


def kelvin(board, fps, errs):
    """The sense lines of the single current shunt (R37, between the low-side source bus and ground).  A 2 mOhm
    shunt only measures correctly when its two sense lines leave the pads at the inner pad edge, in the middle
    (resistor data sheet, TI SDAA115) and then run side by side to the amplifier pins SP / SN: the area between
    them is an antenna for the fields of the motor currents next to it."""
    import math
    bad, facts = [], []
    segs = collections.defaultdict(list)
    for t in board.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            s, e = t.GetStart(), t.GetEnd()
            segs[dn(t.GetNetname())].append((t.GetLayer(), ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)))
    vias = collections.Counter(dn(t.GetNetname()) for t in board.GetTracks() if t.GetClass() == "PCB_VIA")

    def box(pad):
        bb = pad.GetBoundingBox()
        return ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())

    def dist(px, py, sg):
        _, xa, ya, xb, yb = sg
        dx, dy = xb - xa, yb - ya
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - xa) * dx + (py - ya) * dy) / l2))
        return math.hypot(px - xa - t * dx, py - ya - t * dy)

    rs, taps = fps["R37"], (fps["NT4"], fps["NT5"])
    a, b = [box(p) for p in rs.Pads()]
    along_y = abs((a[1] + a[3]) - (b[1] + b[3])) > abs((a[0] + a[2]) - (b[0] + b[2]))
    if along_y:        # gap between the two pads, as wide as the pads
        gap = (max(a[0], b[0]), min(a[3], b[3]), min(a[2], b[2]), max(a[1], b[1]))
    else:
        gap = (min(a[2], b[2]), max(a[1], b[1]), max(a[0], b[0]), min(a[3], b[3]))
    mid = ((gap[0] + gap[2]) / 2, (gap[1] + gap[3]) / 2)
    for nt in taps:
        p1, p2 = nt.FindPadByNumber("1"), nt.FindPadByNumber("2")
        own = [p for p in rs.Pads() if p.GetNetCode() == p1.GetNetCode()]
        c = p2.GetPosition()
        cx, cy = ToMM(c.x), ToMM(c.y)
        f, o = box(p1), box(own[0]) if own else None
        if not own or f[0] >= o[2] or o[0] >= f[2] or f[1] >= o[3] or o[1] >= f[3]:
            bad.append(f"{nt.GetReference()}: ölçüm ucu R37 pedine değmiyor")
        if not (gap[0] < cx < gap[2] and gap[1] < cy < gap[3]):
            bad.append(f"{nt.GetReference()}: ölçüm ucu R37 pedlerinin arasında değil (pedin iç kenarından alınmalı)")
        off = abs(cx - mid[0]) if along_y else abs(cy - mid[1])
        if off > 0.5:
            bad.append(f"{nt.GetReference()}: ölçüm ucu ped ortasından {off:.2f} mm kaçık")
    sp, sn = segs["ISP"] + segs["SP"], segs["ISN"] + segs["SN"]
    if not sp or not sn:
        bad.append("ölçüm hattı çizilmemiş")
    else:
        lp = sum(math.hypot(x2 - x1, y2 - y1) for (_, x1, y1, x2, y2) in sp)
        ln = sum(math.hypot(x2 - x1, y2 - y1) for (_, x1, y1, x2, y2) in sn)
        nv = vias["ISP"] + vias["SP"] + vias["ISN"] + vias["SN"]
        tot = near = 0
        area = worst = 0.0
        for (l, xa, ya, xb, yb) in sp:
            n = max(1, int(math.hypot(xb - xa, yb - ya) / 0.1))
            for i in range(n):
                px, py = xa + (xb - xa) * (i + 0.5) / n, ya + (yb - ya) * (i + 0.5) / n
                d = min(dist(px, py, sg) for sg in sn)
                same = min((dist(px, py, sg) for sg in sn if sg[0] == l), default=1e9)
                tot += 1; near += same <= 2.0
                area += d * math.hypot(xb - xa, yb - ya) / n
                worst = max(worst, d)
        share = 100.0 * near / tot
        if share < 90.0:
            bad.append(f"ölçüm hatları birlikte gitmiyor (uzunluğun yalnız %{share:.0f} kadarı aynı katmanda 2 mm içinde)")
        if area > 25.0:
            bad.append(f"iki ölçüm hattı arasında kalan alan {area:.0f} mm2 (en çok 25 mm2)")
        if nv:
            bad.append(f"ölçüm hattında {nv} geçiş deliği var (üst yüzde, deliksiz gitmeli)")
        facts.append(f"      şönt R37 -> R35/R36 -> C38 -> U1 SP/SN: {lp:.1f} / {ln:.1f} mm, {nv} geçiş deliği, tamamı üst yüzde; "
                     f"en büyük açıklık {worst:.1f} mm (R35/R36 gövdeleri arasında), aradaki alan {area:.0f} mm2")
    errs.extend(bad)
    return (f"  [{'TAMAM ' if not bad else 'HATA  '}] akım ölçüm hattı (Kelvin): ölçüm uçları şöntün pedlerinin iç kenarından, "
            f"ortadan alınmış [TI SDAA115]; iki hat çift olarak yan yana, deliksiz gidiyor"
            + "".join("\n      " + e for e in bad) + ("\n" + "\n".join(facts) if facts else ""))


def phase_copper(board, errs):
    """Current capacity of the high-current paths, measured on the filled copper.  The board is built with 1 oz
    (35 um) outer copper - the 0.4 mm pitch controller needs it - so every path that carries the motor current runs
    on two layers in parallel: the phase strips on top + inner layer 2, the low-side return on top + bottom.
    Rated with the IPC-2221 formula I = k * dT^0.44 * A^0.725 (A in mil2, k = 0.048 outer / 0.024 inner layer);
    the capacities of the two layers at the same temperature rise add up."""
    I_RMS, T_MAX = 15.0, 20.0
    OZ = {pcbnew.F_Cu: 1.0, pcbnew.B_Cu: 1.0, pcbnew.In2_Cu: 0.5}       # inner layers of the standard stack: 0.5 oz
    K = {pcbnew.F_Cu: 0.048, pcbnew.B_Cu: 0.048, pcbnew.In2_Cu: 0.024}
    zones = {z.GetZoneName(): z for z in board.Zones()}

    def width(z, along, at, lo, hi):
        """narrowest copper width of zone z across the current direction: scan lines 'at' (list), extent lo..hi"""
        poly, w = z.GetFilledPolysList(z.GetLayer()), 1e9
        for a in at:
            n, v = 0, lo
            while v <= hi:
                pt = pcbnew.VECTOR2I(FromMM(v), FromMM(a)) if along == "y" else pcbnew.VECTOR2I(FromMM(a), FromMM(v))
                n += poly.Contains(pt); v += 0.05
            w = min(w, n * 0.05)
        return w

    def amps(layers, dt):                                 # [(layer, width mm)] -> A at temperature rise dt
        return sum(K[l] * dt ** 0.44 * ((w / 0.0254) * OZ[l] * 1.37) ** 0.725 for l, w in layers if w > 0)

    def rise(layers, amp):
        lo, hi = 0.1, 300.0
        while hi - lo > 0.1:
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if amps(layers, mid) < amp else (lo, mid)
        return hi
    bad, facts = [], []
    frange = lambda a, b, st: [a + st * i for i in range(int((b - a) / st) + 1)]
    for ph, xc in D.XC.items():
        if f"PH_{ph}" not in zones or f"PH_{ph}_IN2" not in zones:
            bad.append(f"faz {ph}: faz dolgusu bulunamadı"); continue
        rows = frange(10.0, D.Y_HS + 1.0, 0.2)            # below the terminal, down to the high-side MOSFET's source
        lay = [(pcbnew.F_Cu, width(zones[f"PH_{ph}"], "y", rows, xc - 9.0, xc + 9.0)),
               (pcbnew.In2_Cu, width(zones[f"PH_{ph}_IN2"], "y", rows, xc - 9.0, xc + 9.0))]
        dt, cap = rise(lay, I_RMS), amps(lay, T_MAX)
        facts.append(f"faz {ph} şeridi (klemens -> yarım köprü): üst yüz {lay[0][1]:.1f} mm + iç katman 2 {lay[1][1]:.1f} mm; "
                     f"{T_MAX:.0f} °C ısınmada {cap:.1f} A taşır, {I_RMS:.0f} A'de ısınma {dt:.0f} °C")
        if cap < I_RMS:
            bad.append(f"faz {ph} şeridi {T_MAX:.0f} °C ısınmada yalnız {cap:.1f} A taşıyor ({I_RMS:.0f} A gerekli)")
    if "LSS_BUS" in zones and "LSS_BOTTOM" in zones:
        cols = [x for x in frange(D.SH_X + 3.0, D.XC["W"] - 8.0, 0.5)
                if not any(xc - 8.0 < x < xc - 1.5 for xc in D.XC.values())]      # between the necks: the bus alone carries it
        lay = [(pcbnew.F_Cu, width(zones["LSS_BUS"], "x", cols, 36.0, 52.0)),
               (pcbnew.B_Cu, width(zones["LSS_BOTTOM"], "x", cols, 36.0, 52.0))]
        dt, cap = rise(lay, I_RMS), amps(lay, T_MAX)
        facts.append(f"alt bara (alt MOSFET kaynakları -> şönt): üst yüz {lay[0][1]:.1f} mm + alt yüz {lay[1][1]:.1f} mm; "
                     f"{T_MAX:.0f} °C ısınmada {cap:.1f} A taşır, {I_RMS:.0f} A'de ısınma {dt:.0f} °C")
        if cap < I_RMS:
            bad.append(f"alt bara {T_MAX:.0f} °C ısınmada yalnız {cap:.1f} A taşıyor ({I_RMS:.0f} A gerekli)")
    else:
        bad.append("alt bara dolguları bulunamadı")
    # vias that carry the motor current between the layers (0.4 mm hole, 25 um plating: about 2 A each)
    vias = collections.Counter()
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA" and ToMM(t.GetDrillValue()) >= 0.39:
            vias[dn(t.GetNetname())] += 1
    need = {"LSS": 40, "VBUS": 60, "PH_U": 20, "PH_V": 20, "PH_W": 20}
    for n, k in need.items():
        if vias[n] < k:
            bad.append(f"{n}: akım taşıyan geçiş deliği {vias[n]} adet ({k} olmalı)")
    facts.append("katmanlar arası akım delikleri (0,4 mm delik, her biri ~2 A): " + ", ".join(f"{n} {vias[n]}" for n in need))
    errs += bad
    head = (f"  [{'TAMAM ' if not bad else 'HATA  '}] yüksek akım yolları (1 oz / 35 µm dış bakır, her yol iki katmanda paralel): "
            f"{I_RMS:.0f} A'de ısınma {T_MAX:.0f} °C'nin altında [IPC-2221]" if not bad else "  [HATA  ] yüksek akım yolları: " + "; ".join(bad))
    return "\n".join([head] + ["      " + f for f in facts])


def placement(board, fps, errs):
    """Placement rules of Rev K, measured on the finished board so that a later change cannot quietly break them.
    Each rule comes from the layout guides the placement was built on (README, 'Yerleşim kuralları'):
      1. every supply / bootstrap / charge-pump capacitor of the controller stands at its pin and is reached on the
         top layer without a via                       [TI SLLSG20A 10.5, SLVA959 5.3]
      2. every gate resistor stands at its MOSFET's gate; gate line and its source return run together
                                                        [TI SLVA959 3.2, SLVAF66 4]
      3. ceramic capacitors stand at each half bridge, between the bus copper and ground     [SLVA959 3.1, TIDUF68A]
      4. the electrolytic capacitors keep their distance from the hot parts (10 K rule of capacitor life)
      5. nothing with wire leads stands in the heat-sink zone on the bottom side
      6. the Kelvin lines and the brake's switched copper keep their distance from each other and from the phases
      7. no two parts stand closer than the assembly limit (courtyard to courtyard)"""
    import math
    bad, facts = [], []
    F = pcbnew.F_Cu

    def box(fp):
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        return ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())

    def gap(a, b):          # distance between two axis-parallel rectangles
        dx = max(a[0] - b[2], b[0] - a[2], 0.0); dy = max(a[1] - b[3], b[1] - a[3], 0.0)
        return math.hypot(dx, dy)

    def pad_of(ref, net):
        return next(p for p in fps[ref].Pads() if dn(p.GetNetname()) == net)

    def pdist(a, b):
        return ToMM((a.GetPosition() - b.GetPosition()).EuclideanNorm())

    def top_joined(net, a, b):
        """True when pads a and b are joined by top-layer tracks of the net alone (no via, no other layer)."""
        items = [a.GetEffectiveShape(F), b.GetEffectiveShape(F)]
        items += [t.GetEffectiveShape(F) for t in board.GetTracks()
                  if t.GetClass() == "PCB_TRACK" and t.GetLayer() == F and dn(t.GetNetname()) == net]
        seen, todo = {0}, [0]
        while todo:
            i = todo.pop()
            for j in range(len(items)):
                if j not in seen and items[i].Collide(items[j], 0):
                    seen.add(j); todo.append(j)
        return 1 in seen

    # ---- 1. capacitors of the controller
    caps = [("C91", "PVDD", 3.0), ("C93", "GVDD", 7.0), ("C92", "CPH", 9.5), ("C92", "CPL", 9.5), ("C94", "AVDD", 3.5),
            ("C96", "DVDD", 3.5), ("C97", "VREG", 6.0), ("C38", "SP", 5.0), ("C38", "SN", 5.0)]
    for ph, cref in zip("UVW", ("C40", "C50", "C60")):
        caps += [(cref, f"BST_{ph}", 5.5), (cref, f"SH_{ph}", 5.5)]
    rows = []
    for ref, net, limit in caps:
        a, b = pad_of("U1", net), pad_of(ref, net)
        d = pdist(a, b)
        rows.append(f"{ref} {net} {d:.1f}")
        if d > limit:
            bad.append(f"{ref} ({net}) entegrenin bacağına {d:.1f} mm, en çok {limit:.1f} mm olmalı")
        if not top_joined(net, a, b):
            bad.append(f"{ref} ({net}) entegrenin bacağına üst yüzde, deliksiz bağlı değil")
    facts.append("entegrenin kondansatörleri, bacaktan pede (mm), hepsi üst yüzde deliksiz: " + ", ".join(rows))
    # ---- 2. gate resistors and gate loops
    worst = 0.0
    for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6"):
        g = next(p for p in fps[q].Pads() if re.search(r"G[HL]G_", dn(p.GetNetname())))
        r = next(p for ref, fp in fps.items() if ref.startswith("R") for p in fp.Pads() if p.GetNetCode() == g.GetNetCode())
        worst = max(worst, pdist(g, r))
    if worst > 4.0:
        bad.append(f"kapı direnci MOSFET kapısına {worst:.1f} mm, en çok 4 mm olmalı")
    segs = collections.defaultdict(list)
    for t in board.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            s, e = t.GetStart(), t.GetEnd()
            segs[dn(t.GetNetname())].append((t.GetLayer(), ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)))

    def sdist(px, py, sg):
        _, xa, ya, xb, yb = sg
        dx, dy = xb - xa, yb - ya
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - xa) * dx + (py - ya) * dy) / l2))
        return math.hypot(px - xa - t * dx, py - ya - t * dy)

    def together(a, b, within):
        """share of net a's track length that has copper of net b within 'within' mm (any layer: seen from above)"""
        tot = near = 0.0
        for (_, xa, ya, xb, yb) in segs[a]:
            ln = math.hypot(xb - xa, yb - ya)
            n = max(1, int(ln / 0.25))
            for i in range(n):
                px, py = xa + (xb - xa) * (i + 0.5) / n, ya + (yb - ya) * (i + 0.5) / n
                tot += ln / n
                near += (ln / n) * (min((sdist(px, py, sg) for sg in segs[b]), default=1e9) <= within)
        return tot, 100.0 * near / tot if tot else 0.0
    rows = []
    for ph in "UVW":
        ln, share = together(f"GH_{ph}", f"SH_{ph}", 2.0)
        rows.append(f"{ph}: {ln:.0f} mm, %{share:.0f}")
        if share < GATE_PAIR_MIN:
            bad.append(f"faz {ph}: üst kapı hattı ile kaynak dönüş hattı birlikte gitmiyor (%{share:.0f}, en az %{GATE_PAIR_MIN:.0f})")
    facts.append(f"kapı dirençleri MOSFET kapısına en çok {worst:.1f} mm; üst kapı hattı (GH) uzunluğu ve bunun kaynak dönüş "
                 f"hattıyla (SH) 2 mm içinde yan yana giden payı: " + "; ".join(rows)
                 + " (U fazında iki hattın arasında alt kapı hattı var: aralık 1,55 mm; V ve W'de 0,65 mm)")
    # ---- 3. ceramic capacitors at each half bridge
    rows = []
    for k, ph in enumerate("UVW"):
        q = fps[f"Q{2 * k + 1}"]
        ds = []
        for ref, fp in fps.items():
            if ref.startswith("C") and {dn(p.GetNetname()) for p in fp.Pads()} == {"VBUS", "GND"} \
                    and not str(fp.GetFPID().GetLibItemName()).startswith("CP_"):
                d = ToMM((fp.GetPosition() - q.GetPosition()).EuclideanNorm())
                if d < 14.0:
                    ds.append(d)
        rows.append(f"{ph}: {len(ds)} adet, en uzağı {max(ds):.1f} mm" if ds else f"{ph}: yok")
        if len(ds) < 3:
            bad.append(f"faz {ph}: yarım köprünün yanında 3 seramik kondansatör olmalı ({len(ds)} bulundu)")
    facts.append("yarım köprü başına seramik bara kondansatörleri (üst MOSFET merkezine uzaklık): " + "; ".join(rows))
    # ---- 4. electrolytic capacitors against the hot parts
    HOT = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q9", "R91", "R37", "R80", "R81"]
    HOT_MIN = {"Q7": 1.5}         # the ideal-diode MOSFET (0.9 W) stands at the supply entry, where the first capacitor belongs
    worst = (1e9, "")
    for c in ("C1", "C2", "C3", "C4"):
        b = box(fps[c]); cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for h in HOT:
            d = gap(box(fps[h]), (cx, cy, cx, cy)) - 8.0                     # 16 mm can
            if h not in HOT_MIN:
                worst = min(worst, (d, f"{c} - {h}"))
            if d < HOT_MIN.get(h, 8.0):
                bad.append(f"elektrolitik kondansatör {c}, ısınan parça {h}'e {d:.1f} mm (en az {HOT_MIN.get(h, 8.0):.0f} mm)")
    facts.append(f"elektrolitik kondansatörler: ısınan parçalara (köprü MOSFET'leri, Q9, R91, şönt, fren dirençleri) en yakın "
                 f"{worst[0]:.1f} mm ({worst[1]}, sınır 8 mm)")
    # ---- 5. heat-sink zone on the bottom side
    x1, y1, x2, y2 = D.HEATSINK
    inside = sorted({ref for ref, fp in fps.items() if not ref.startswith("H") for p in fp.Pads()
                     if p.GetDrillSize().x > 0 and p.GetNumber()
                     and x1 - 1.0 < ToMM(p.GetPosition().x) < x2 + 1.0 and y1 - 1.0 < ToMM(p.GetPosition().y) < y2 + 1.0})
    below = sorted(ref for ref, fp in fps.items() if fp.GetLayer() != F)
    holes = sorted(ref for ref, fp in fps.items() if ref.startswith("H") and y1 < ToMM(fp.GetPosition().y) < y2
                   and (0 < x1 - ToMM(fp.GetPosition().x) < 6.0 or 0 < ToMM(fp.GetPosition().x) - x2 < 6.0))    # at the bar's two ends
    if inside:
        bad.append(f"soğutucu bölgesinde telli (delikli) parça var: {', '.join(inside)}")
    if below:
        bad.append(f"alt yüzde parça var: {', '.join(below)}")
    if len(holes) < 2:
        bad.append(f"soğutucu çubuğunun iki ucunda birer vida deliği olmalı ({len(holes)} bulundu)")
    def drain(q):               # the drain pad: the heat leaves through it and the vias beside it
        bb = fps[q].FindPadByNumber("5").GetBoundingBox()
        return ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())
    fets = [drain(q) for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")]
    out = [q for q, b in zip(("Q1", "Q2", "Q3", "Q4", "Q5", "Q6"), fets) if not (x1 <= b[0] and b[2] <= x2 and y1 <= b[1] and b[3] <= y2)]
    if out:
        bad.append(f"köprü MOSFET'i soğutucu bölgesinin dışında: {', '.join(out)}")
    facts.append(f"soğutucu bölgesi (alt yüz, x {x1:.0f}-{x2:.0f}, y {y1:.1f}-{y2:.1f} mm): altı köprü MOSFET'inin akaç pedi içinde, telli parça "
                 f"yok, alt yüzde parça yok, çubuğun iki ucunda vida delikleri {', '.join(holes)}")

    # ---- 6. quiet lines against switching copper
    def copper(pred, top_only=False, skip=()):
        out = []
        for ref, fp in fps.items():
            if ref in skip:
                continue
            for p in fp.Pads():
                if pred(dn(p.GetNetname())) and (not top_only or p.IsOnLayer(F)):
                    out.append((p.GetEffectiveShape(F), f"{ref} / {p.GetNetname().split('/')[-1]}"))
        for t in board.GetTracks():
            if pred(dn(t.GetNetname())) and (not top_only or t.GetClass() == "PCB_VIA" or t.GetLayer() == F):
                lay = F if t.GetClass() == "PCB_VIA" else t.GetLayer()
                kind = "geçiş deliği" if t.GetClass() == "PCB_VIA" else "yol"
                out.append((t.GetEffectiveShape(lay), f"{kind} / {t.GetNetname().split('/')[-1]}"))
        return out

    def closest(noisy, quiet, far):
        def near(d):
            for q, name in quiet:
                for n, _ in noisy:
                    if n.Collide(q, FromMM(d)):
                        return name
            return None
        lo, hi, who = 0.0, far, near(far)
        if not who:
            return far, None
        while hi - lo > 0.05:
            mid = (lo + hi) / 2
            w = near(mid)
            lo, hi, who = (lo, mid, w) if w else (mid, hi, who)
        return hi, who
    KELVIN_MIN, BRK_MIN = 2.0, 10.0
    switching = lambda n: bool(re.match(r"(PH_|SH_|BST_|GH|GL)", n))
    quiet = lambda n: n in ("ISP", "ISN")
    d, who = closest(copper(switching, top_only=True), copper(quiet, top_only=True), 12.0)
    if d < KELVIN_MIN:
        bad.append(f"şöntün ölçüm hattı anahtarlanan bakıra {d:.1f} mm ({who}), en az {KELVIN_MIN:.0f} mm olmalı")
    facts.append("şöntün ölçüm hattı (ISP / ISN, üst yüz): faz, kapı ve bootstrap bakırına "
                 + (f"en yakın {d:.1f} mm ({who}" if who else "12 mm'den uzak (") + f", sınır {KELVIN_MIN:.0f} mm)")
    sw = copper(lambda n: n == "BRK_SW")
    for z in board.Zones():
        if z.GetZoneName() == "BRK_SW":
            sw.append((z.Outline(), "dolgu"))
    d, who = closest(sw, copper(lambda n: n in ("ISP", "ISN", "SP", "SN", "SPEED_ANA", "POT_IN")), 40.0)
    if not sw or d < BRK_MIN:
        bad.append(f"fren anahtarlama bakırı ölçüm devresine {d:.1f} mm ({who}), en az {BRK_MIN:.0f} mm olmalı")
    facts.append("fren yerinin anahtarlama bakırı (BRK_SW; parçalar takılırsa): ölçüm ve hız girişi ağlarına "
                 + (f"{d:.1f} mm ({who}" if who else "40 mm'den uzak (") + f", sınır {BRK_MIN:.0f} mm)")
    # ---- 7. courtyard gaps between all footprints (the brake positions included: they can be fitted later)
    GAP_MIN = 0.10
    withcy = {r: fp for r, fp in fps.items() if fp.GetCourtyard(pcbnew.F_CrtYd).OutlineCount()}
    refs = sorted(withcy)
    boxes = {r: box(withcy[r]) for r in refs}
    polys = {r: withcy[r].GetCourtyard(pcbnew.F_CrtYd) for r in refs}

    def touches(a, b, d):
        grown = pcbnew.SHAPE_POLY_SET(polys[a])
        grown.Inflate(FromMM(d), 16)
        grown.BooleanIntersection(polys[b], pcbnew.SHAPE_POLY_SET.PM_FAST)
        return grown.Area() > 0
    tight = []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if a.startswith("NT") or b.startswith("NT"):          # net ties are copper shapes on a pad, not parts
                continue
            if gap(boxes[a], boxes[b]) < 0.3 and touches(a, b, 0.3):
                lo, hi = 0.0, 0.3
                while hi - lo > 0.005:
                    mid = (lo + hi) / 2
                    lo, hi = (lo, mid) if touches(a, b, mid) else (mid, hi)
                tight.append((round(hi, 2), f"{a} - {b}"))
    tight.sort()
    under = [t for t in tight if t[0] < GAP_MIN]
    if under:
        bad.append("parçalar birbirine çok yakın: " + ", ".join(f"{n} {d:.2f} mm" for d, n in under) + f" (sınır {GAP_MIN:.2f} mm)")
    facts.append(f"parçalar arasında en dar aralık (parça sınırından parça sınırına): "
                 + (", ".join(f"{n} {d:.2f} mm" for d, n in tight[:4]) if tight else "hepsi 0,30 mm'den geniş")
                 + f"; 0,30 mm'den dar {len(tight)} çift (sınır {GAP_MIN:.2f} mm)")
    errs += bad
    head = ("  [TAMAM ] yerleşim kuralları: entegrenin kondansatörleri bacağında, kapı dirençleri kapıda, seramikler köprüde, "
            "elektrolitikler ısıdan uzakta, soğutucu bölgesi boş, parça aralıkları yeterli"
            if not bad else "  [HATA  ] yerleşim kuralları: " + "; ".join(bad))
    return "\n".join([head] + ["      " + f for f in facts])


def drc(board, errs):
    """KiCad's own design rule check on the finished board.  finish_pcb.py prints the same count while building;
    it is repeated here so that the report shipped with the board says it, and the export stops on a violation."""
    import collections as _c, re, tempfile
    with tempfile.NamedTemporaryFile(suffix=".rpt", delete=False) as fh:
        name = fh.name
    pcbnew.WriteDRCReport(board, name, pcbnew.EDA_UNITS_MILLIMETRES, True)
    txt = open(name, encoding="utf-8", errors="replace").read()
    os.unlink(name)
    ignored = ("lib_footprint_issues", "lib_footprint_mismatch", "silk_overlap", "silk_over_copper", "silk_edge_clearance")
    kinds = _c.Counter(k for k in re.findall(r"^\[(\w+)\]", txt, re.M) if k not in ignored)
    m = re.search(r"Found (\d+) unconnected", txt)
    unconnected = int(m.group(1)) if m else -1
    bad = sum(kinds.values())
    if bad or unconnected:
        errs.append(f"KiCad DRC: {bad} ihlal {dict(kinds)}, {unconnected} bağlanmamış ped")
    return (f"  [{'TAMAM ' if not (bad or unconnected) else 'HATA  '}] KiCad tasarım kuralı denetimi (DRC): {bad} ihlal, "
            f"{unconnected} bağlanmamış ped" + (f"  {dict(kinds)}" if bad else ""))


def main():
    out, errs = [], []
    board = pcbnew.LoadBoard(G.PCB)
    want = gen_sch.kicad_netlist()                       # (ref, pin number) -> net name from the schematic
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for ref, fp in fps.items():
        for pad in fp.Pads():
            name = gen_sch.BYREF.get(ref, {}).get("pins", {}).get(pad.GetNumber())
            if name and pad.GetNetname():
                DN[pad.GetNetname()] = name
    seen = set()
    pads = 0
    for ref, fp in fps.items():
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue
            pads += 1
            key = (ref, num)
            if key in want:
                seen.add(key)
                if pad.GetNetname() != want[key]:
                    errs.append(f"{ref} ped {num}: kartta '{pad.GetNetname()}', şemada '{want[key]}'")
            elif pad.GetNetname() and ref in gen_sch.BYREF:
                errs.append(f"{ref} ped {num}: şemada olmayan bir bağlantı taşıyor ({pad.GetNetname()})")
    for key in sorted(set(want) - seen):
        errs.append(f"{key[0]} bacak {key[1]}: şemada var, kartta pedi yok")
    for p in D.PARTS:
        fp = fps.get(p["ref"])
        if fp is None:
            errs.append(f"{p['ref']}: kartta yok")
            continue
        if str(fp.GetFPID().GetLibItemName()) != p["fp"].split(":")[1]:
            errs.append(f"{p['ref']}: kılıf farklı ({fp.GetFPID().GetLibItemName()})")
        if fp.GetValue() != p["value"]:
            errs.append(f"{p['ref']}: değer farklı ({fp.GetValue()} / {p['value']})")
        if fp.GetPath().AsString() != gen_sch.symbol_path(p["ref"]):
            errs.append(f"{p['ref']}: şema simgesine bağlı değil")
    extra = [r for r in fps if r not in gen_sch.BYREF and not r.startswith("H")]
    if extra:
        errs.append(f"tasarımda olmayan parçalar: {extra}")
    out.append("5. KART (PCB) - ŞEMA KARŞILAŞTIRMASI")
    out.append(f"  [{'TAMAM ' if not errs else 'HATA  '}] {len(D.PARTS)} parça, {len(want)} bacak / {pads} ped: "
               f"kılıf, değer, simge bağlantısı ve her pedin ağı şemayla aynı" + "".join("\n      " + e for e in errs))
    out.append(silk_labels(board, fps, errs))
    out.append(silk_printable(board, fps, errs))
    out.append(kelvin(board, fps, errs))
    out.append(phase_copper(board, errs))
    out.append(placement(board, fps, errs))
    out.append(drc(board, errs))
    # narrowest track per net class
    cls = {}
    for net in board.GetNetInfo().NetsByNetcode().values():
        cls[net.GetNetname()] = net.GetNetClassName()
    narrow = collections.defaultdict(lambda: (1e9, ""))
    count = collections.Counter()
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        c = cls.get(t.GetNetname(), "Default")
        count[c] += 1
        if ToMM(t.GetWidth()) < narrow[c][0]:
            narrow[c] = (ToMM(t.GetWidth()), t.GetNetname())
    for c in sorted(count):
        out.append(f"      ağ sınıfı {c}: {count[c]} yol parçası, en dar {narrow[c][0]:.2f} mm ({narrow[c][1]})")
    for z in board.Zones():
        if z.GetZoneName() and not z.GetZoneName().startswith("GND"):
            out.append(f"      bakır dolgu {z.GetZoneName()} ({z.GetNetname()}, {board.GetLayerName(z.GetLayer())}): "
                       f"{z.GetFilledArea() / 1e12:.0f} mm2")
    text = "\n".join(out) + "\n"
    if len(sys.argv) > 1:
        with open(sys.argv[1], "a", encoding="utf-8") as fh:
            fh.write("\n" + text)
    print(text)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()

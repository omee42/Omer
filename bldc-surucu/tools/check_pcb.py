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
import collections, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import design as D
import gen_pcb as G
import gen_sch

ToMM = pcbnew.ToMM
FromMM = pcbnew.FromMM


# What the printed legends promise: text -> (connector / LED, net of the pad next to that text; None = only the part).
# The installer wires the board by these legends, so each one is compared with the pad it stands beside.
LEGENDS = {
    "J1": {"+40V": "VIN", "GND": "GND"},
    "J2": {"U": "PH_U", "MOTOR U": "PH_U"}, "J3": {"V": "PH_V", "MOTOR V": "PH_V"}, "J4": {"W": "PH_W", "MOTOR W": "PH_W"},
    "J5": {"3V3": "+3V3", "+3V3": "+3V3", "TX": "UART_TX", "RX": "UART_RX", "GND": "GND"},
    "J6": {"3V3": "+3V3", "+3V3": "+3V3", "CLK": "SWCLK", "SWCLK": "SWCLK", "GND": "GND", "DIO": "SWDIO", "SWDIO": "SWDIO",
           "RST": "NRST", "NRST": "NRST"},
    "J7": {"V+": "POT_REF", "POT": "POT_IN", "GND": "GND"},
    "J8": {"GND": "GND", "STR": "START_T", "START": "START_T", "DIR": "DIR_T", "YON": "DIR_T"},
    "D2": {"PWR": None}, "D3": {"DURUM": None}, "D4": {"HATA": None}}
LEGEND_COUNT = {"J1": 4, "J2": 2, "J3": 2, "J4": 2, "J5": 8, "J6": 10, "J7": 6, "J8": 8, "D2": 1, "D3": 1, "D4": 1}


def silk_labels(board, fps, errs):
    """every legend next to a terminal names the net that terminal really carries"""
    done = collections.Counter()
    for d in board.GetDrawings():
        if d.GetClass() != "PCB_TEXT" or d.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        pos, text = d.GetPosition(), d.GetText()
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
    """The sense lines of the three current shunts. A 2 mOhm shunt only measures correctly when its two sense lines
    leave the pads the way the resistor's data sheet draws it (inner pad edge, in the middle) and when both lines then
    run side by side: the area between them is an antenna for the fields of the motor currents next to it."""
    import math
    bad, facts = [], []
    segs = collections.defaultdict(list)
    for t in board.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            s, e = t.GetStart(), t.GetEnd()
            segs[t.GetNetCode()].append((t.GetLayer(), ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)))
    vias = collections.Counter(t.GetNetCode() for t in board.GetTracks() if t.GetClass() == "PCB_VIA")

    def box(pad):
        bb = pad.GetBoundingBox()
        return ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())

    def dist(px, py, sg):
        _, xa, ya, xb, yb = sg
        dx, dy = xb - xa, yb - ya
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - xa) * dx + (py - ya) * dy) / l2))
        return math.hypot(px - xa - t * dx, py - ya - t * dy)

    for k, ph in enumerate("UVW"):
        rs, taps = fps[f"R{37 + 10 * k}"], (fps[f"NT{2 * k + 1}"], fps[f"NT{2 * k + 2}"])
        a, b = [box(p) for p in rs.Pads()]
        along_y = abs((a[1] + a[3]) - (b[1] + b[3])) > abs((a[0] + a[2]) - (b[0] + b[2]))
        if along_y:        # gap between the two pads, as wide as the pads
            gap = (max(a[0], b[0]), min(a[3], b[3]), min(a[2], b[2]), max(a[1], b[1]))
        else:
            gap = (min(a[2], b[2]), max(a[1], b[1]), max(a[0], b[0]), min(a[3], b[3]))
        mid = ((gap[0] + gap[2]) / 2, (gap[1] + gap[3]) / 2)
        nets = []
        for nt in taps:
            p1, p2 = nt.FindPadByNumber("1"), nt.FindPadByNumber("2")
            own = [p for p in rs.Pads() if p.GetNetCode() == p1.GetNetCode()]
            c = p2.GetPosition()
            cx, cy = ToMM(c.x), ToMM(c.y)
            f, o = box(p1), box(own[0]) if own else None
            if not own or f[0] >= o[2] or o[0] >= f[2] or f[1] >= o[3] or o[1] >= f[3]:
                bad.append(f"{nt.GetReference()}: ölçüm ucu {rs.GetReference()} pedine değmiyor")
            if not (gap[0] < cx < gap[2] and gap[1] < cy < gap[3]):
                bad.append(f"{nt.GetReference()}: ölçüm ucu {rs.GetReference()} pedlerinin arasında değil (pedin iç kenarından alınmalı)")
            off = abs(cx - mid[0]) if along_y else abs(cy - mid[1])
            if off > 0.5:
                bad.append(f"{nt.GetReference()}: ölçüm ucu ped ortasından {off:.2f} mm kaçık")
            nets.append(p2.GetNetCode())
        sp, sn = segs[nets[0]], segs[nets[1]]
        if not sp or not sn:
            bad.append(f"faz {ph}: ölçüm hattı çizilmemiş")
            continue
        length = {n: sum(math.hypot(x2 - x1, y2 - y1) for (_, x1, y1, x2, y2) in segs[n]) for n in nets}
        tot = near = 0
        area = worst = 0.0
        for (l, xa, ya, xb, yb) in sp:
            n = max(1, int(math.hypot(xb - xa, yb - ya) / 0.1))
            for i in range(n):
                px, py = xa + (xb - xa) * (i + 0.5) / n, ya + (yb - ya) * (i + 0.5) / n
                d = min(dist(px, py, sg) for sg in sn)
                same = min((dist(px, py, sg) for sg in sn if sg[0] == l), default=1e9)
                tot += 1; near += same <= 1.0
                area += d * math.hypot(xb - xa, yb - ya) / n
                worst = max(worst, d)
        share = 100.0 * near / tot
        if share < 90.0:
            bad.append(f"faz {ph}: ölçüm hatları birlikte gitmiyor (uzunluğun yalnız %{share:.0f} kadarı aynı katmanda 1 mm içinde)")
        if area > 120.0:
            bad.append(f"faz {ph}: iki ölçüm hattı arasında kalan alan {area:.0f} mm2 (en çok 120 mm2)")
        facts.append(f"      faz {ph}: {length[nets[0]]:.0f} / {length[nets[1]]:.0f} mm, {vias[nets[0]]} + {vias[nets[1]]} geçiş deliği, "
                     f"uzunluğun %{share:.0f} kadarı yan yana (aynı katman, <= 1 mm), en büyük açıklık {worst:.1f} mm, aradaki alan {area:.0f} mm2")
    errs.extend(bad)
    return (f"  [{'TAMAM ' if not bad else 'HATA  '}] akım ölçüm hatları (Kelvin): ölçüm uçları 3 şöntte de pedlerin iç kenarından, "
            f"ortadan alınmış [Bourns CSS2H-2512 ped çizimi]; iki hat çift olarak yan yana gidiyor"
            + "".join("\n      " + e for e in bad) + "\n" + "\n".join(facts))


def phase_copper(board, errs):
    """Width of the three phase pours on the top layer. The motor current runs along these strips from the MOSFETs
    to the terminal; a pad of another net inside a strip (the snubber's middle node) cuts a notch into it. The
    narrowest place is measured on the filled copper and rated with the IPC-2221 formula for outer layers, as if
    the whole strip were that narrow (a short notch runs cooler than that: the wide copper next to it carries
    the heat away)."""
    LIMIT, I_RMS, T_MAX = 5.0, 15.0, 20.0
    bad, facts = [], []
    for z in board.Zones():
        if z.GetZoneName() not in ("PH_U", "PH_V", "PH_W") or z.GetLayer() != pcbnew.F_Cu:
            continue
        poly, bb = z.GetFilledPolysList(pcbnew.F_Cu), z.GetBoundingBox()
        rows, y = [], 12.0                               # below the terminal, above the MOSFET row
        while y <= D.FET_Y - 6.0:
            n, x = 0, ToMM(bb.GetLeft())
            while x <= ToMM(bb.GetRight()):
                n += poly.Contains(pcbnew.VECTOR2I(FromMM(x), FromMM(y)))
                x += 0.05
            rows.append((n * 0.05, y)); y += 0.2
        w, at = min(rows)
        full = sorted(r[0] for r in rows)[len(rows) // 2]
        length = 0.2 * sum(1 for r in rows if r[0] < full - 0.5)
        rise = {}
        for oz in (2, 1):
            area = (w / 0.0254) * (oz * 1.37)            # mil2
            rise[oz] = (I_RMS / (0.048 * area ** 0.725)) ** (1 / 0.44)
        facts.append(f"faz {z.GetZoneName()[-1]}: şerit {full:.1f} mm, en dar yer {w:.1f} mm (y = {at:.1f} mm, "
                     f"{length:.1f} mm boyunca); şeridin tamamı bu kadar dar olsaydı {I_RMS:.0f} A'de ısınma "
                     f"2 oz bakırda {rise[2]:.0f} °C, 1 oz bakırda {rise[1]:.0f} °C")
        if w < LIMIT or rise[2] > T_MAX:
            bad.append(f"{z.GetZoneName()}: faz bakırı {w:.1f} mm'ye daralıyor (sınır {LIMIT:.0f} mm, 2 oz'da {T_MAX:.0f} °C)")
    if len(facts) != 3:
        bad.append("üç faz dolgusu bulunamadı")
    errs += bad
    head = (f"  [{'TAMAM ' if not bad else 'HATA  '}] faz akımı yolları (üst yüz dolguları): en dar yerde bile "
            f">= {LIMIT:.0f} mm; daralma snubber yerinin orta ucundan gelir, kısa olduğu için ısınmaya etkisi küçüktür"
            if not bad else "  [HATA  ] faz akımı yolları: " + "; ".join(bad))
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

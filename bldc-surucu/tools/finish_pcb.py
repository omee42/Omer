#!/usr/bin/python3
"""Stage 3: take the routed board, add ground pours and silkscreen, fill the zones and run KiCad's DRC."""
import collections, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
import design as D
import gen_pcb as G
import gen_sch

W, H = D.BOARD_W, D.BOARD_H
FS, BS = pcbnew.F_SilkS, pcbnew.B_SilkS
# set to "ignore" in the project file (the scripted DRC report lists them regardless)
IGNORED = ("lib_footprint_issues", "lib_footprint_mismatch", "silk_overlap", "silk_over_copper", "silk_edge_clearance")

# reference designators that get a hand-picked silkscreen position (x, y, rotation).  Every position stands
# beside its part, never on it: check_pcb.py fails the export if a text lies on a pad, under a part or on a line.
REFPOS = {
    "J1": (D.XI - 28.6, 3.2, 0), "Q7": (D.QX + 5.9, 13.4, 90), "J2": (D.X0["U"] + 13.4, 10.4, 0), "J3": (D.X0["V"] + 13.4, 10.4, 0),
    "J4": (D.X0["W"] + 13.4, 10.4, 0),
    "D1": (65.3, 33.0, 0), "U2": (57.5, 51.15, 0), "L1": (64.7, 58.5, 90),
    "U3": (42.5, 62.3, 0), "SW1": (11.5, 50.6, 0), "Y1": (13.0, 20.9, 0), "U1": (17.5, 26.0, 90),
    "C1": (D.X0["U"] - 6.5, 32.7, 0), "C2": (D.X0["V"] - 8.0, 10.6, 0), "C3": (D.X0["W"] - 8.0, 10.6, 0),
    "C4": (D.X0["W"] + 19.5, D.C4_Y - 9.4, 0),
    # brake zone
    "U8": (D.U8_X - 3.3, D.U8_Y - 4.3, 0), "Q8": (D.Q8_X + 3.4, D.Q8_Y, 90), "D21": (D.BRK_X + 11.3, 20.2, 0),
    "R80": (D.BRK_X - 4.8, 43.5, 90), "R81": (D.BRK_X + 13.9, 48.0, 90),
}
for _ph, _x0 in D.X0.items():
    _k = "UVW".index(_ph)
    REFPOS[f"Q{2*_k+1}"] = (_x0 + 13.6, 61.9, 0)
    REFPOS[f"Q{2*_k+2}"] = (_x0 + 2.54, 61.9, 0)
    REFPOS[f"U{4+_k}"] = (_x0 + 16.85, 46.4, 0)
    REFPOS[f"D{5+_k}"] = (_x0 + 18.6, 43.9, 0)
    REFPOS[f"R{37+10*_k}"] = (_x0 + 1.0, 57.0, 90)


def silkscreen(B, board):
    # ---- reference designators: small parts are identified on the assembly drawing (F.Fab) instead
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        r = fp.Reference()
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        area = 0.0
        if cy.OutlineCount():
            bb = cy.BBox()
            area = ToMM(bb.GetWidth()) * ToMM(bb.GetHeight())
        small = area < 16.0 or ref.startswith(("NT", "H")) or ref in ("J5", "J6", "J7", "J8")
        fp.Value().SetVisible(False)
        if small and ref not in REFPOS:
            r.SetVisible(False)
            continue
        r.SetTextSize(VECTOR2I(FromMM(0.8), FromMM(0.8)))
        r.SetTextThickness(FromMM(0.13))
        if ref in REFPOS:
            x, y, rot = REFPOS[ref]
            r.SetPosition(G.P(x, y))
            r.SetTextAngleDegrees(rot - fp.GetOrientationDegrees())   # stored relative to the footprint
            r.SetVisible(True)

    t = B.text
    xu = D.X0["U"]
    # ---- top side
    t("BLDC SURUCU", 24.0, 8.6, 1.05)
    t("500W 40V 3F", 24.0, 10.6, 1.05)
    t(f"REV {D.REV}", 24.0, 12.6, 1.05)
    t("DIS SIGORTA", D.XI - 34.0, 8.6, 0.8)
    t("SART: 20A", D.XI - 34.0, 10.2, 0.8)       # no fuse on the board: the supply line must carry one
    t("+40V", D.XI - 24.0, 13.05, 0.9, thick=0.16)
    t("GND", D.XI - 18.92, 13.0, 0.9, thick=0.16)
    for ph, x0 in D.X0.items():
        t(ph, x0 + 6.0, 14.8, 2.4, thick=0.4)
    for x, s in ((10.0, "PWR"), (19.0, "DURUM"), (28.0, "HATA")):
        t(s, x + 0.8, 5.3, 0.8)
    t("FREN", D.Q8_X + 1.5, D.U8_Y - 6.6, 1.0)
    t("SICAK YUZEY", D.BRK_X - 4.8, 55.0, 0.8, rot=90)        # the brake resistors run hot
    t("J6 SWD", 5.4, D.J6_Y - 2.5, 0.7)
    for i, s in enumerate(("3V3", "CLK", "GND", "DIO", "RST")):
        t(s, 5.6, D.J6_Y + 2.54 * i, 0.7, just="left")
    t("J5 UART", 1.3, D.J5_Y + 3.81, 0.7, rot=90)       # beside the header: the gap to J6 above it is too small
    for i, s in enumerate(("3V3", "TX", "RX", "GND")):
        t(s, 5.6, D.J5_Y + 2.54 * i, 0.7, just="left")
    t("J7 POT", 3.6, 62.0, 0.8, rot=90)
    for i, s in enumerate(("V+", "POT", "GND")):
        t(s, 8.0 + 2.54 * i, 59.5, 0.65)
    t("J8", 32.4, 62.8, 0.8)
    t("KUMANDA", 32.4, 64.3, 0.8)
    for i, s in enumerate(("GND", "STR", "DIR", "GND")):
        t(s, 19.0 + 2.54 * i, 59.5, 0.65)

    # ---- bottom side (no components there): large legends
    # (below the capacitor pads: a legend across a pad is cut away by the solder-mask opening)
    t("BLDC MOTOR SURUCU  500W / 40V DC / 3 FAZ / SENSORSUZ", 105.0, 31.9, 1.8, layer=BS, thick=0.28)
    t(f"STM32G431RBT6 + 3 x LM5109B + 6 x IPP045N10N3G     REV {D.REV}  {D.DATE}", 105.0, 35.7, 1.3, layer=BS)
    t("DIKKAT: MOSFET SOGUTUCU YUZEYLERI CANLIDIR - IZOLASYON PEDI KULLANIN", 105.0, 59.5, 1.3, layer=BS,
      thick=0.2)
    t("+40V", D.XI - 24.0, 13.0, 1.4, layer=BS, thick=0.22)
    t("GND", D.XI - 18.7, 15.2, 1.4, layer=BS, thick=0.22)
    t("FREN DIRENCI 2 x 8R2 7W - SICAK", D.BRK_X + 4.5, 48.0, 1.1, layer=BS, rot=90)
    t("KARTTA SIGORTA YOK", 32.0, 6.0, 1.1, layer=BS)
    t("DIS SIGORTA SART: 20A, >= 60V DC", 32.0, 7.8, 1.1, layer=BS)
    for ph, x0 in D.X0.items():
        t(f"MOTOR {ph}", x0 + 6.0, 13.2, 1.8, layer=BS, thick=0.28)
    for (x, names, title) in ((8.0, ("V+", "POT", "GND"), "POT 10k"), (19.0, ("GND", "START", "YON", "GND"), "KUMANDA")):
        for i, s in enumerate(names):
            t(s, x + 2.54 * i, 57.4, 1.0, layer=BS, rot=90)
        t(title, x + 1.27 * (len(names) - 1), 52.2, 1.0, layer=BS)
    for (y, names, title) in ((D.J6_Y, ("+3V3", "SWCLK", "GND", "SWDIO", "NRST"), "SWD"), (D.J5_Y, ("+3V3", "TX", "RX", "GND"), "UART 3V3")):
        for i, s in enumerate(names):
            t(s, 8.6, y + 2.54 * i, 1.0, layer=BS)
        t(title, 16.0, y + 1.27 * (len(names) - 1), 1.0, layer=BS, rot=90)


def ground_pours(B):
    for layer, name in ((pcbnew.F_Cu, "GND_TOP"), (pcbnew.B_Cu, "GND_BOTTOM"), (pcbnew.In2_Cu, "GND_IN2")):
        B.zone("GND", layer, G.rectpts(0.4, 0.4, W - 0.4, H - 0.4), prio=0, clearance=0.3, name=name,
               thermal=True, min_w=0.25)
    # copper on the 3.3 V regulator's tab (its heat path): junction-to-air drops well below the 120 K/W
    # of the bare footprint that check_design.py assumes
    B.zone("+3V3", pcbnew.F_Cu, G.rectpts(44.3, 52.4, 50.6, 62.6), prio=2, clearance=0.25, name="LDO_TAB")


WIDE = ("+12V", "+3V3", "+3.3VA", "BK_SW", "BK_BST", "BK_VCC", "BST", "GH", "GL", "RP_G", "VBUS", "VIN", "PH_", "SH_")


def widen(board):
    """The router draws every track 0.25 mm wide.  Supply, gate-drive and power-net tracks are widened here to
    0.5 mm (or 0.4 mm) wherever the neighbouring copper leaves room; each segment is tested on its own against
    every pad, via and track of other nets on its layer, so a segment that leaves a fine-pitch pad stays narrow.
    The DRC that follows checks the result like any other copper."""
    power = tuple(D.NETCLASS["Power"][2])
    tracks = [t for t in board.GetTracks()]
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    layers = [l for l in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)]
    obst = {l: [] for l in layers}                 # layer -> [(net name, bounding box, shape)]
    for t in tracks:
        ls = layers if t.GetClass() == "PCB_VIA" else [t.GetLayer()]
        for l in ls:
            if l in obst:
                obst[l].append((t.GetNetname(), t.GetBoundingBox(), t.GetEffectiveShape(l), t))
    for p in pads:
        for l in layers:
            if p.IsOnLayer(l) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                obst[l].append((p.GetNetname(), p.GetBoundingBox(), p.GetEffectiveShape(l), p))
    done = collections.Counter()
    for t in tracks:
        name = t.GetNetname()
        if t.GetClass() != "PCB_TRACK" or not name.startswith(WIDE) or t.GetLayer() not in obst:
            continue
        bb = t.GetBoundingBox()
        if min(ToMM(bb.GetLeft()), ToMM(bb.GetTop()), W - ToMM(bb.GetRight()), H - ToMM(bb.GetBottom())) < 1.0:
            continue
        old = t.GetWidth()
        for w in (0.5, 0.4):
            t.SetWidth(FromMM(w))
            shape = t.GetEffectiveShape(t.GetLayer())
            box = t.GetBoundingBox()
            box.Inflate(FromMM(0.45))
            ok = True
            for (n2, b2, s2, item) in obst[t.GetLayer()]:
                if n2 == name or item is t or not box.Intersects(b2):
                    continue
                clr = 0.32 if (name.startswith(power) or n2.startswith(power)) else 0.22
                if item.GetClass() == "PCB_TRACK":      # a neighbour may itself have been widened a moment ago
                    s2 = item.GetEffectiveShape(t.GetLayer())
                if shape.Collide(s2, FromMM(clr)):
                    ok = False
                    break
            if ok:
                done[w] += 1
                break
            t.SetWidth(old)
    print("widened supply / gate / power tracks:", ", ".join(f"{n} to {w} mm" for w, n in sorted(done.items(), reverse=True)))


def run_drc(board, report):
    pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
    txt = open(report, encoding="utf-8", errors="replace").read()
    kinds = collections.Counter(re.findall(r"^\[(\w+)\]", txt, re.M))
    m = re.search(r"Found (\d+) unconnected", txt)
    unconnected = int(m.group(1)) if m else -1
    m = re.search(r"Found (\d+) DRC violations", txt)
    viol = int(m.group(1)) if m else -1
    return viol, unconnected, kinds


def link_schematic(board):
    """Give every net the name KiCad derives from the schematic and point every footprint at its symbol,
    so that 'Update PCB from Schematic' in KiCad finds nothing to change."""
    names = gen_sch.net_names()
    renamed = 0
    for net in board.GetNetInfo().NetsByNetcode().values():
        new = names.get(net.GetNetname())
        if new and new != net.GetNetname():
            net.SetNetname(new)
            renamed += 1
    unused = {k: v for k, v in gen_sch.kicad_netlist().items() if v.startswith("unconnected-")}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref not in gen_sch.BYREF:
            continue
        fp.SetPath(pcbnew.KIID_PATH(gen_sch.symbol_path(ref)))
        for pad in fp.Pads():           # unused pins carry a one-pad net of their own, as in KiCad's netlist
            name = unused.get((ref, pad.GetNumber()))
            if name and not pad.GetNetname():
                net = pcbnew.NETINFO_ITEM(board, name)
                board.Add(net)
                pad.SetNet(net)
    print(f"linked to the schematic: {renamed} nets renamed, {len(unused)} unused pins named")
    return names


def finish(src=None):
    src = src or os.path.join(G.WORK, "routed.kicad_pcb")
    board = pcbnew.LoadBoard(src)
    B = G.Builder(board)
    for n in board.GetNetsByName().items():
        B.nets[str(n[0])] = n[1]
    widen(board)
    ground_pours(B)
    silkscreen(B, board)
    names = link_schematic(board)
    pcbnew.SaveBoard(G.PCB, board)
    G.write_project(names)
    # fresh interpreter: pcbnew caches project settings, and fill + DRC must see the real net classes / rules
    return subprocess.run([sys.executable, os.path.abspath(__file__), "--check"]).returncode


def check():
    board = pcbnew.LoadBoard(G.PCB)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(G.PCB, board)
    os.makedirs(G.WORK, exist_ok=True)
    report = os.path.join(G.WORK, "drc.rpt")
    viol, unconnected, kinds = run_drc(board, report)
    bds = board.GetDesignSettings()
    shown = {k: v for k, v in kinds.items() if k not in IGNORED}
    print(f"DRC: {sum(v for k, v in shown.items() if k != 'unconnected_items')} violations, "
          f"{unconnected} unconnected pads  ->  {report}")
    for k, v in sorted(shown.items()):
        print(f"   {k}: {v}")
    return 1 if (shown or unconnected) else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        sys.exit(check())
    sys.exit(finish(sys.argv[1] if len(sys.argv) > 1 else None))

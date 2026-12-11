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
    "J1": (7.9, 14.1, 0), "Q7": (D.QX + 6.3, 4.5, 90),
    "C1": (39.3, 26.6, 90), "C3": (39.3, 40.0, 90), "C2": (4.2, 23.5, 90), "C4": (4.2, 40.0, 90),
    "U1": (66.3, 51.3, 0), "R37": (D.SH_X - 3.2, D.SH_Y, 90),
    "R80": (D.BX - 4.8, 43.5, 90), "R81": (D.BX + 13.9, 48.0, 90), "Q8": (D.BX + 7.9, 20.0, 90),
}
HIDE = {"D1", "D21", "D22", "R85", "R91", "U9", "U10", "C90", "Q9"}
for _ph, _xc in D.XC.items():
    _k = "UVW".index(_ph)
    REFPOS[f"J{2+_k}"] = (_xc - 3.4, 4.0, 0)
    REFPOS[f"Q{2*_k+1}"] = (_xc + 1.4, D.Y_HS - 2.0, 90)
    REFPOS[f"Q{2*_k+2}"] = (_xc + 3.6, D.Y_LS - 1.0, 90)
# test pads: (text, dx, dy) beside the pad
TPTEXT = {"TP1": ("VBUS", 0, -1.7), "TP2": ("GND", 0, -1.7), "TP3": ("3V3", 0, 1.7), "TP4": ("GVDD", 0, -1.7),
          "TP6": ("FG", 0, -1.7), "TP7": ("NFAULT", -3.0, 0), "TP8": ("HIZ", 0, -1.7), "TP9": ("FREN", 0, -1.6),
          "TP10": ("GND", 0, -1.7)}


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
        small = area < 16.0 or ref.startswith(("NT", "H", "TP")) or ref in ("J5", "J7", "J8", "J9") or ref in HIDE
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
    # ---- top side
    t("BLDC SURUCU", 44.1, 2.2, 1.0)
    t("500W 40V 3F", 44.1, 4.1, 1.0)
    t(f"REV {D.REV}", 44.1, 6.0, 1.0)
    t("DIS SIGORTA SART: 20A", 44.4, 8.6, 0.72)       # no fuse on the board: the supply line must carry one
    t("+40V", 12.0, 13.25, 0.85, thick=0.15)
    t("GND", 17.08, 13.25, 0.85, thick=0.15)
    for ph, xc in D.XC.items():
        t(ph, xc + 3.8, 15.0, 2.4, thick=0.4)
    for ref, (txt, dx, dy) in TPTEXT.items():
        x, y = D.TPS[ref][1]
        t(txt, x + dx, y + dy, 0.6)
    t("PWR", 35.4, 56.4, 0.65)
    t("HATA", 42.0, 56.4, 0.65)
    t("J7 POT", D.J7_X + 2.54, 50.9, 0.8)
    for i, s_ in enumerate(("V+", "POT", "GND")):
        t(s_, D.J7_X + 2.54 * i, D.UI_Y - 4.0, 0.62)
    t("J8 KUMANDA", D.J8_X + 3.81, 50.9, 0.8)
    for i, s_ in enumerate(("V+", "STR", "DIR", "GND")):
        t(s_, D.J8_X + 2.54 * i, D.UI_Y - 4.0, 0.62)
    t("I2C", 32.3, 61.6, 0.75, rot=90)
    for i, s_ in enumerate(("3V3", "SDA", "SCL", "GND")):
        t(s_, 35.6 + 2.54 * i, 59.35, 0.6)
    t("TERMIK", 53.3, 59.4, 0.6)
    t("FREN (TAKILMAZ)", D.BX + 2.5, 3.6, 0.7)
    t("SICAK YUZEY", D.BX - 4.8, 53.5, 0.8, rot=90)        # the brake resistors (if fitted) run hot

    # ---- bottom side (no components there)
    x1, y1, x2, y2 = D.HEATSINK
    B.rect(x1, y1, x2, y2, BS, 0.2)
    t("SOGUTUCU CUBUGU BURAYA: ISI ILETEN YALITKAN PED ILE", (x1 + x2) / 2, y1 + 3.2, 1.2, layer=BS, thick=0.2)
    t("BU ALANDA BAKIR CANLIDIR (BARA / FAZ)", (x1 + x2) / 2, y1 + 6.0, 1.2, layer=BS, thick=0.2)
    t("BLDC MOTOR SURUCU  500W / 40V DC / 3 FAZ / SENSORSUZ", 73.5, 43.2, 1.5, layer=BS, thick=0.24)
    t(f"MCF8329HS + 6 x CSD19532Q5B     REV {D.REV}  {D.DATE}", 73.5, 46.2, 1.2, layer=BS)
    t("+40V", 12.0, 13.4, 1.3, layer=BS, thick=0.22)
    t("GND", 17.08, 15.6, 1.3, layer=BS, thick=0.22)
    t("KARTTA SIGORTA YOK", 38.0, 3.0, 1.0, layer=BS)
    t("DIS SIGORTA SART: 20A, >= 60V DC", 38.0, 4.8, 1.0, layer=BS)
    for ph, xc in D.XC.items():
        t(f"MOTOR {ph}", xc + 3.8, 13.2, 1.5, layer=BS, thick=0.24)
    for (x, names, title) in ((D.J7_X, ("V+", "POT", "GND"), "POT 10k"), (D.J8_X, ("V+", "START", "YON", "GND"), "KUMANDA")):
        for i, s_ in enumerate(names):
            t(s_, x + 2.54 * i, D.UI_Y - 5.8, 0.9, layer=BS, rot=90)
        t(title, x + 1.27 * (len(names) - 1), D.UI_Y - 10.4, 0.9, layer=BS)
    for i, s_ in enumerate(("3V3", "SDA", "SCL", "GND")):
        t(s_, 35.6 + 2.54 * i, 58.4, 0.8, layer=BS, rot=90)
    t("TERMIK", 53.3, 58.6, 0.8, layer=BS)


def ground_pours(B):
    for layer, name in ((pcbnew.F_Cu, "GND_TOP"), (pcbnew.B_Cu, "GND_BOTTOM"), (pcbnew.In2_Cu, "GND_IN2")):
        B.zone("GND", layer, G.rectpts(0.4, 0.4, W - 0.4, H - 0.4), prio=0, clearance=0.3, name=name,
               thermal=True, min_w=0.25)


WIDE = ("GVDD", "AVDD", "PVDD", "VREG", "BST_", "GH", "GL", "SH_", "LSS", "RP_G", "VBUS", "VIN", "PH_", "BRK_")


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


def drop_unused_vias(board):
    """gen_pcb.py places a via at the end of every signal escape of the controller.  Where the router then went on
    in the top layer, the via joins nothing: such a via is removed (a hole less, and nothing dangling in the DRC)."""
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    zoned = {z.GetNetCode() for z in board.Zones()}
    gone = 0
    for v in [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]:
        if v.GetNetCode() in zoned:
            continue
        r = v.GetWidth() // 2
        layers = {t.GetLayer() for t in tracks if t.GetNetCode() == v.GetNetCode()
                  and ((t.GetStart() - v.GetPosition()).EuclideanNorm() < r or (t.GetEnd() - v.GetPosition()).EuclideanNorm() < r)}
        if len(layers) < 2:
            board.Remove(v); gone += 1
    print(f"vias the router did not need: {gone} removed")


def finish(src=None):
    src = src or os.path.join(G.WORK, "routed.kicad_pcb")
    tidy = os.path.join(G.WORK, "routed_tidy.kicad_pcb")      # pcbnew cannot go on after a removal: own process
    subprocess.run([sys.executable, os.path.abspath(__file__), "--tidy", src, tidy], check=True)
    board = pcbnew.LoadBoard(tidy)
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
    if len(sys.argv) > 1 and sys.argv[1] == "--tidy":
        _b = pcbnew.LoadBoard(sys.argv[2])
        drop_unused_vias(_b)
        pcbnew.SaveBoard(sys.argv[3], _b)
        sys.exit(0)
    sys.exit(finish(sys.argv[1] if len(sys.argv) > 1 else None))

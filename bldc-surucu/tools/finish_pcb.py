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

# reference designators that get a hand-picked silkscreen position (x, y, rotation)
REFPOS = {
    "J1": (63.2, 10.4, 0), "J2": (D.X0["U"] + 13.4, 10.4, 0), "J3": (D.X0["V"] + 13.4, 10.4, 0),
    "J4": (D.X0["W"] + 13.4, 10.4, 0),
    "F1": (48.9, 19.5, 90), "D1": (62.5, 33.6, 0), "U2": (63.6, 52.6, 0), "L1": (57.5, 65.6, 0),
    "U3": (42.5, 62.3, 0), "SW1": (11.5, 50.6, 0), "Y1": (13.0, 20.9, 0), "U1": (25.0, 26.0, 0),
    "C1": (D.X0["U"] - 8.0, 10.6, 0), "C2": (D.X0["V"] - 8.0, 10.6, 0), "C3": (D.X0["W"] - 8.0, 10.6, 0),
    "C4": (D.X0["W"] + 19.5, 10.6, 0),
}
for _ph, _x0 in D.X0.items():
    _k = "UVW".index(_ph)
    REFPOS[f"Q{2*_k+1}"] = (_x0 + 15.24, 66.85, 0)
    REFPOS[f"Q{2*_k+2}"] = (_x0 + 2.54, 66.85, 0)
    REFPOS[f"U{4+_k}"] = (_x0 + 16.85, 46.4, 0)
    REFPOS[f"D{5+_k}"] = (_x0 + 18.6, 39.3, 0)
    REFPOS[f"R{37+10*_k}"] = (_x0 - 1.6, 57.0, 90)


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
    t("BLDC SURUCU", 68.2, 2.6, 1.05)
    t("500W 40V 3F", 68.2, 4.6, 1.05)
    t(f"REV {D.REV}", 68.2, 6.6, 1.05)
    t("+40V", 52.0, 12.35, 1.0, thick=0.18)
    t("GND", 57.08, 12.35, 1.0, thick=0.18)
    for ph, x0 in D.X0.items():
        t(ph, x0 + 6.0, 13.6, 2.4, thick=0.4)
    for x, s in ((10.0, "PWR"), (19.0, "DURUM"), (28.0, "HATA")):
        t(s, x + 0.8, 5.3, 0.8)
    t("J6 SWD", 5.4, 2.5, 0.7)
    for i, s in enumerate(("3V3", "CLK", "GND", "DIO", "RST")):
        t(s, 5.6, 5.0 + 2.54 * i, 0.7, just="left")
    t("J5 UART", 5.6, 17.9, 0.7)
    for i, s in enumerate(("3V3", "TX", "RX", "GND")):
        t(s, 5.6, 20.0 + 2.54 * i, 0.7, just="left")
    t("J7 POT", 3.6, 62.0, 0.8, rot=90)
    for i, s in enumerate(("3V3", "POT", "GND")):
        t(s, 8.0 + 2.54 * i, 59.5, 0.65)
    t("J8", 32.4, 62.8, 0.8)
    t("KUMANDA", 32.4, 64.3, 0.8)
    for i, s in enumerate(("3V3", "STR", "DIR", "GND")):
        t(s, 19.0 + 2.54 * i, 59.5, 0.65)

    # ---- bottom side (no components there): large legends
    t("BLDC MOTOR SURUCU  500W / 40V DC / 3 FAZ / SENSORSUZ", 105.0, 28.0, 1.8, layer=BS, thick=0.28)
    t(f"STM32G431RBT6 + 3 x LM5109B + 6 x IPP045N10N3G     REV {D.REV}  {D.DATE}", 105.0, 32.0, 1.3, layer=BS)
    t("DIKKAT: MOSFET SOGUTUCU YUZEYLERI CANLIDIR - IZOLASYON PEDI KULLANIN", 105.0, 59.5, 1.3, layer=BS,
      thick=0.2)
    t("+40V", 52.0, 13.0, 1.4, layer=BS, thick=0.22)
    t("GND", 57.3, 15.2, 1.4, layer=BS, thick=0.22)
    t("SIGORTA 20A", 54.0, 33.0, 1.2, layer=BS)
    for ph, x0 in D.X0.items():
        t(f"MOTOR {ph}", x0 + 6.0, 13.2, 1.8, layer=BS, thick=0.28)
    for (x, names, title) in ((8.0, ("+3V3", "POT", "GND"), "POT 10k"), (19.0, ("+3V3", "START", "YON", "GND"), "KUMANDA")):
        for i, s in enumerate(names):
            t(s, x + 2.54 * i, 57.4, 1.0, layer=BS, rot=90)
        t(title, x + 1.27 * (len(names) - 1), 52.2, 1.0, layer=BS)
    for (y, names, title) in ((5.0, ("+3V3", "SWCLK", "GND", "SWDIO", "NRST"), "SWD"), (20.0, ("+3V3", "TX", "RX", "GND"), "UART 3V3")):
        for i, s in enumerate(names):
            t(s, 8.6, y + 2.54 * i, 1.0, layer=BS)
        t(title, 16.0, y + 1.27 * (len(names) - 1), 1.0, layer=BS, rot=90)


def ground_pours(B):
    for layer, name in ((pcbnew.F_Cu, "GND_TOP"), (pcbnew.B_Cu, "GND_BOTTOM"), (pcbnew.In2_Cu, "GND_IN2")):
        B.zone("GND", layer, G.rectpts(0.4, 0.4, W - 0.4, H - 0.4), prio=0, clearance=0.3, name=name,
               thermal=True, min_w=0.25)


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

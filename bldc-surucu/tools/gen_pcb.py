#!/usr/bin/python3
"""Build the PCB from design.py with the pcbnew API.

  gen_pcb.py place    -> footprints, nets, power copper, board outline (stage 1, unrouted board)
  router.py in out    -> stage 2, tracks and vias
  gen_pcb.py finish   -> stage 3: ground pours and silkscreen, zone fill, DRC (see finish_pcb.py)
"""
import json, os, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
import design as D
import gen_sch

HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = os.path.join(HERE, "..", "kicad")
PCB = os.path.join(KDIR, D.PROJECT + ".kicad_pcb")
PRO = os.path.join(KDIR, D.PROJECT + ".kicad_pro")
WORK = os.environ.get("BLDC_WORK", os.path.join(HERE, "..", "build"))
FPDIR = "/usr/share/kicad/footprints"
W, H = D.BOARD_W, D.BOARD_H


def P(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


# ------------------------------------------------------------------ project file (net classes live here)
def write_project(names=None):
    """names: design net -> net name in the schematic (gen_sch.net_names()), once the board uses those names"""
    def nc(name, track, clr, via, drill):
        return {"name": name, "clearance": clr, "track_width": track, "via_diameter": via, "via_drill": drill,
                "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.25,
                "diff_pair_via_gap": 0.25, "bus_width": 12, "wire_width": 6, "line_style": 0,
                "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    classes = [nc("Default", 0.25, 0.2, 0.6, 0.3)]
    patterns = []
    # a net is called by its design.py name while the board is being built and by the name KiCad derives
    # from the schematic in the finished board, so both spellings are assigned to the class
    design_nets = sorted({n for p in D.PARTS for n in p["pins"].values()})
    for name, (track, clr, prefixes) in D.NETCLASS.items():
        classes.append(nc(name, track, clr, 0.8, 0.4))
        for net in design_nets:
            if net.startswith(tuple(prefixes)):
                for spelling in dict.fromkeys((net, (names or {}).get(net, net))):
                    patterns.append({"netclass": name, "pattern": spelling})
    os.makedirs(KDIR, exist_ok=True)
    pro = {}
    if os.path.exists(PRO):                     # pcbnew rewrites the project with defaults when it saves a new board
        with open(PRO) as f:
            pro = json.load(f)
    ds = pro.setdefault("board", {}).setdefault("design_settings", {})
    ds.setdefault("rules", {}).update({
        "min_clearance": 0.15, "min_track_width": 0.2, "min_via_diameter": 0.5, "min_through_hole_diameter": 0.3,
        "min_via_annular_width": 0.1, "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.25,
        "min_hole_to_hole": 0.25, "solder_mask_to_copper_clearance": 0.0, "min_text_height": 0.6,
        "min_text_thickness": 0.08, "min_resolved_spokes": 1})
    ds["track_widths"] = [0.0, 0.25, 0.5, 1.0, 2.0]
    ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3},
                            {"diameter": 0.8, "drill": 0.4}]
    ds.setdefault("rule_severities", {}).update({
        "lib_footprint_issues": "ignore", "lib_footprint_mismatch": "ignore", "silk_overlap": "ignore",
        "silk_over_copper": "ignore", "silk_edge_clearance": "ignore", "courtyards_overlap": "error"})
    pro.setdefault("meta", {"filename": D.PROJECT + ".kicad_pro", "version": 1})
    pro["net_settings"] = {"classes": classes, "meta": {"version": 3}, "net_colors": None,
                           "netclass_assignments": None, "netclass_patterns": patterns}
    sch = pro.setdefault("schematic", {"legacy_lib_dir": "", "legacy_lib_list": []})
    # show next to every global label the pages on which the signal continues
    sch.setdefault("drawing", {}).update({"intersheets_ref_show": True, "intersheets_ref_own_page": False,
                                          "intersheets_ref_short": False, "intersheets_ref_prefix": "(s. ",
                                          "intersheets_ref_suffix": ")"})
    pro["sheets"] = gen_sch.sheets()
    pro.setdefault("text_variables", {})
    with open(PRO, "w") as f:
        json.dump(pro, f, indent=2)


# ------------------------------------------------------------------ helpers
class Builder:
    def __init__(self, board):
        self.b = board
        self.nets = {}

    def net(self, name):
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def zone(self, net, layer, pts, prio=0, clearance=0.3, name=None, thermal=False, min_w=0.25):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        if net:
            z.SetNet(self.net(net))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in pts:
            ol.Append(FromMM(x), FromMM(y))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL if thermal else pcbnew.ZONE_CONNECTION_FULL)
        z.SetThermalReliefGap(FromMM(0.3))
        z.SetThermalReliefSpokeWidth(FromMM(0.5))
        z.SetLocalClearance(FromMM(clearance))
        z.SetMinThickness(FromMM(min_w))
        z.SetAssignedPriority(prio)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if name:
            z.SetZoneName(name)
        self.b.Add(z)
        return z

    def via(self, net, x, y, dia=0.8, drill=0.4):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(P(x, y))
        v.SetWidth(FromMM(dia))
        v.SetDrill(FromMM(drill))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.net(net))
        self.b.Add(v)
        return v

    def track(self, net, layer, pts, width):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(P(x1, y1)); t.SetEnd(P(x2, y2))
            t.SetWidth(FromMM(width)); t.SetLayer(layer); t.SetNet(self.net(net))
            self.b.Add(t)

    def text(self, s, x, y, size=1.0, layer=pcbnew.F_SilkS, rot=0, thick=None, just=None):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(s)
        t.SetPosition(P(x, y))
        t.SetLayer(layer)
        t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size)))
        t.SetTextThickness(FromMM(thick or size * 0.15))
        t.SetTextAngleDegrees(rot)
        if just == "left":
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        if layer in (pcbnew.B_SilkS, pcbnew.B_Cu):
            t.SetMirrored(True)
        self.b.Add(t)

    def rect(self, x1, y1, x2, y2, layer, width=0.1):
        for a, c in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            s = pcbnew.PCB_SHAPE(self.b)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(P(*a)); s.SetEnd(P(*c)); s.SetLayer(layer); s.SetWidth(FromMM(width))
            self.b.Add(s)


def rectpts(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


# ------------------------------------------------------------------ stage 1: placement + power copper
_REMOVED = []


def tune_footprint(fp, name):
    """library footprints that need adapting to this board"""
    if name.startswith("NetTie"):
        # Kelvin tap: pad 1 lies on the shunt pad (same net), pad 2 is the sense net and overlaps pad 1.
        # The library's connecting polygon is dropped (it clashes with the copper pours); pads stay under mask.
        for item in list(fp.GraphicalItems()):
            if item.GetLayer() == pcbnew.F_Cu:
                fp.Remove(item)
        only_cu = pcbnew.LSET()
        only_cu.AddLayer(pcbnew.F_Cu)
        for pad in fp.Pads():
            x, w = (-0.45, 1.3) if pad.GetNumber() == "1" else (0.25, 0.5)
            pad.SetShape(pcbnew.PAD_SHAPE_RECT)
            pad.SetSize(VECTOR2I(FromMM(w), FromMM(0.5)))
            pad.SetPosition(P(x, 0)); pad.SetPos0(P(x, 0))
            pad.SetLayerSet(only_cu)
    if name == "R_2512_6332Metric":
        # current shunt: land pattern of the resistor's data sheet (Bourns CSS2H-2512: pads 1.80 x 3.40 mm, 3.40 mm apart)
        # instead of the generic 2512 pattern - a longer joint under the 30 A terminals, sense taps where the maker draws them
        for pad in fp.Pads():
            x = -2.6 if pad.GetNumber() == "1" else 2.6
            pad.SetSize(VECTOR2I(FromMM(1.8), FromMM(3.4)))
            pad.SetPosition(P(x, 0)); pad.SetPos0(P(x, 0))
        for item in fp.GraphicalItems():         # the library's silk lines would now end on the longer pads
            if item.GetLayer() == pcbnew.F_SilkS and isinstance(item, pcbnew.FP_SHAPE):
                a, e = item.GetStart0(), item.GetEnd0()
                a, e = P(max(-1.0, min(1.0, ToMM(a.x))), ToMM(a.y)), P(max(-1.0, min(1.0, ToMM(e.x))), ToMM(e.y))
                item.SetStart0(a); item.SetEnd0(e); item.SetStart(a); item.SetEnd(e)
    if name == "R_Axial_Power_L25.0mm_W9.0mm_P7.62mm_Vertical":
        # brake resistor: the library outline is a 9 mm square cement resistor; the part is a round wirewound
        # resistor (Vishay AC07: 7.5 mm diameter, 26 mm long) standing on pad 1, its other lead bent down to pad 2
        import math
        for item in list(fp.GraphicalItems()):
            if item.GetLayer() in (pcbnew.F_CrtYd, pcbnew.F_SilkS, pcbnew.F_Fab) and isinstance(item, pcbnew.FP_SHAPE):
                fp.Remove(item)
                _REMOVED.append(item)        # pcbnew's Python wrapper breaks when a removed item is garbage-collected

        def seg(layer, x1, y1, x2, y2, w):
            sh = pcbnew.FP_SHAPE(fp, pcbnew.SHAPE_T_SEGMENT)
            sh.SetLayer(layer); sh.SetWidth(FromMM(w))
            sh.SetStart0(P(x1, y1)); sh.SetEnd0(P(x2, y2)); sh.SetStart(P(x1, y1)); sh.SetEnd(P(x2, y2))
            fp.Add(sh)

        def ring(layer, r, w, a0=0.0, n=40):
            pts = [(r * math.cos(a0 + (2 * math.pi - 2 * a0) * k / n), r * math.sin(a0 + (2 * math.pi - 2 * a0) * k / n))
                   for k in range(n + 1)]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                seg(layer, x1, y1, x2, y2, w)
            return pts[0], pts[-1]

        # courtyard: a 9.5 mm circle (room for bodies up to 9 mm, so that other makes of 7 W wirewound resistor
        # fit as well) + a strip to pad 2
        a0 = math.asin(1.45 / 4.75)
        (xs, ys), (xe, ye) = ring(pcbnew.F_CrtYd, 4.75, 0.05, a0)
        seg(pcbnew.F_CrtYd, xs, ys, 9.07, 1.45, 0.05); seg(pcbnew.F_CrtYd, 9.07, 1.45, 9.07, -1.45, 0.05)
        seg(pcbnew.F_CrtYd, 9.07, -1.45, xe, ye, 0.05)
        ring(pcbnew.F_Fab, 3.75, 0.1); seg(pcbnew.F_Fab, 0, 0, 7.62, 0, 0.1)
        ring(pcbnew.F_SilkS, 3.87, 0.12, math.asin(1.6 / 3.87)); seg(pcbnew.F_SilkS, 3.87, 0, 6.1, 0, 0.12)
    if "ThermalVias" in name:
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and ToMM(pad.GetDrillSize().x) < 0.3:
                pad.SetDrillSize(VECTOR2I(FromMM(0.3), FromMM(0.3)))
                pad.SetSize(VECTOR2I(FromMM(0.6), FromMM(0.6)))
            if pad.GetNumber() == "9":
                pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and abs(ToMM(pad.GetSize().x) - 2.95) < 0.01:
                    # 0.3 mm from the 40 V pin instead of 0.2 mm (the exposed pad itself is 2.71 mm wide)
                    pad.SetSize(VECTOR2I(FromMM(2.75), pad.GetSize().y))


def place():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    bds = board.GetDesignSettings()
    bds.SetCopperLayerCount(4)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
    B = Builder(board)
    B.rect(0, 0, W, H, pcbnew.Edge_Cuts, 0.1)

    import sexpr
    for part in D.PARTS:
        lib, name = part["fp"].split(":")
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + ".pretty"), name)
        if fp is None:
            raise SystemExit(f"footprint not found: {part['fp']}")
        tune_footprint(fp, name)
        fp.SetReference(part["ref"])
        fp.SetValue(part["value"])
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetPath(pcbnew.KIID_PATH(gen_sch.symbol_path(part["ref"])))
        pins = sexpr.symbol_pins(sexpr.load_symbol(part["sym"]))
        nets = gen_sch.resolve_pins(part, pins)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num in nets:
                pad.SetNet(B.net(nets[num]))
        x, y, rot = part["pcb"][:3]
        board.Add(fp)
        fp.SetPosition(P(x, y))
        fp.SetOrientationDegrees(rot)
        if len(part["pcb"]) > 3 and part["pcb"][3] == "B":
            fp.Flip(P(x, y), False)
        for k, v in part["fields"].items():
            fp.SetProperty(gen_sch.FIELDNAMES.get(k, k), v)
        if "dnp" in part["fields"]:              # pads only: not in the placement file, not in the parts list
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM)
    for i, (x, y) in enumerate(D.MOUNT_HOLES):
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, "MountingHole.pretty"), "MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i+1}")
        fp.SetValue("M3")
        fp.Reference().SetVisible(False)
        board.Add(fp)
        fp.SetPosition(P(x, y))

    power_copper(B)
    board.BuildListOfNets()
    pcbnew.SaveBoard(PCB, board)
    write_project()
    os.makedirs(WORK, exist_ok=True)
    # pcbnew caches the project settings per process, so the fill runs in a fresh interpreter
    # where the net classes written above are really in effect
    subprocess.run([sys.executable, os.path.abspath(__file__), "fill"], check=True)


def fill():
    board = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print("placed", len(board.GetFootprints()), "footprints")
    overlaps(board)


def power_copper(B):
    F, Bk, I1 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu
    fy = D.FET_Y
    # solid ground plane on inner layer 1
    B.zone("GND", I1, rectpts(0.4, 0.4, W - 0.4, H - 0.4), prio=0, clearance=0.25, name="GND_PLANE")
    xu = D.X0["U"]
    # supply input: terminal (+) pin -> the near clip of the fuse, on both outer layers
    fx, fy_ = D.FUSE_X, D.FUSE_Y
    for layer in (F, Bk):
        B.zone("VIN", layer, [(xu - 26.6, 3.6), (xu - 21.4, 3.6), (xu - 21.4, 10.0), (fx + 2.3, fy_ + 2.1),
                              (fx - 9.7, fy_ + 2.1), (fx - 9.7, fy_ - 2.1), (xu - 26.6, fy_ - 2.1)], prio=5, name="VIN")
    # fuse -> ideal-diode MOSFET Q7.  The fuse lies left of the terminal, so its far clip is 34 mm away: the current
    # comes back on the bottom layer, 8 mm wide under the fuse body, passes below the near clip (5.5 mm wide, the
    # clip's own pads belong to VIN) and runs up to the board edge, where it is stitched to a top-layer strip that
    # carries the source pad.  Foreign vias may pass through the bottom pour (router: SOFT_ZONES).
    qx = D.QX
    B.zone("VIN_F", Bk, [(fx - 36.3, fy_ - 4.0), (fx - 10.3, fy_ - 4.0), (fx - 10.3, fy_ + 2.6), (fx + 2.6, fy_ + 2.6),
                         (xu - 21.4, 10.7), (xu - 19.1, 10.7), (xu - 19.1, 8.5), (xu - 17.0, 8.5), (xu - 17.0, 0.7),
                         (qx - 5.5, 0.7), (qx - 5.5, 14.6), (xu - 14.0, 14.6), (xu - 14.0, 25.0), (xu - 21.5, 25.0),
                         (xu - 21.5, fy_ + 8.1), (fx - 13.7, fy_ + 8.0), (fx - 17.7, fy_ + 4.0), (fx - 36.3, fy_ + 4.0)],
           prio=5, name="VINF_BOTTOM")
    B.zone("VIN_F", F, [(xu - 17.0, 0.7), (qx + 3.45, 0.7), (qx + 3.45, 4.0), (qx - 5.1, 4.0), (qx - 5.1, 3.5),
                        (xu - 17.0, 3.5)], prio=5, name="VINF_TOP")
    for vx in (qx - 11.1, qx - 9.75, qx - 8.4, qx - 7.05, qx - 5.7):
        for vy in (1.45, 2.75):
            B.via("VIN_F", vx, vy, 1.0, 0.5)
    # Q7 drain -> DC bus: top-layer copper from the drain pad to the first bulk capacitor, stitched to the bus pour
    B.zone("VBUS", F, rectpts(qx - 5.25, 5.95, qx + 5.25, 21.4), prio=4, name="VBUS_Q7")
    for vx in (qx - 4.5, qx - 3.0, qx - 1.5, qx, qx + 1.5, qx + 3.0, qx + 4.5):
        for vy in (15.25, 16.75):
            B.via("VBUS", vx, vy, 1.0, 0.5)
    # U7 pin 6 (drain sense, a few mA): on the top layer it is enclosed by the gate track and the source copper,
    # so it drops to inner layer 2 next to the pin and joins the bus at the first stitching via
    B.track("VBUS", F, [(qx - 7.0, 4.5), (qx - 5.5, 4.5)], 0.3)
    B.via("VBUS", qx - 5.5, 4.5, 0.6, 0.3)
    B.track("VBUS", pcbnew.In2_Cu, [(qx - 5.5, 4.5), (qx - 5.5, 15.25), (qx - 4.5, 15.25)], 0.3)
    # DC bus (+) on the bottom layer under the whole power stage (and under the drain pad of Q7)
    # (the tab at x = xu - 21 ... xu - 13.4 reaches the bus-side lead of brake resistor R80)
    B.zone("VBUS", Bk, [(xu - 26.4, 32.6), (xu - 21.0, 32.6), (xu - 21.0, 25.5), (xu - 13.4, 25.5), (xu - 13.4, 15.2), (qx - 4.9, 15.2), (qx - 4.9, 6.0),
                        (qx + 5.2, 6.0), (qx + 5.2, 15.0), (W - 2.5, 15.0), (W - 2.5, H - 1.0), (xu - 26.4, H - 1.0)],
           prio=3, name="VBUS_BOTTOM")
    # ---- brake chopper: Q8 drain -> the switched ends of R80 / R81 and the anode of D21, on the top layer
    bx, by = D.BRK_X, D.BRK_Y
    B.zone("BRK_SW", F, [(bx + 3.95, by - 10.25), (bx + 6.15, by - 10.25), (bx + 6.15, by - 2.6), (bx + 5.6, by - 2.0),
                         (bx + 5.6, by + 2.4), (bx + 7.8, by + 2.4), (bx + 7.8, by + 4.9), (bx + 2.6, by + 4.9),
                         (bx + 0.6, by + 6.4), (bx + 0.6, by + 10.9), (bx - 6.7, by + 10.9), (bx - 6.7, by + 8.2),
                         (bx - 3.8, by + 5.3), (bx - 3.8, by + 2.2), (bx - 1.6, by), (bx - 1.6, by - 1.8),
                         (bx + 2.6, by - 1.8), (bx + 3.95, by - 3.2)],
           prio=4, name="BRK_SW")
    # Q8 source -> ground plane: a top-layer patch under the package and four vias below it (clear of the
    # fused-supply copper on the bottom layer, which ends at y = FUSE_Y + 8.1)
    # (the patch stops short of the gate pad, which lies in the same pad row as the three source pads)
    B.zone("GND", F, [(bx - 1.1, by - 10.3), (bx + 3.55, by - 10.3), (bx + 3.55, by - 3.7), (bx + 1.6, by - 3.7),
                      (bx + 1.6, by - 6.9), (bx - 1.1, by - 6.9)], prio=4, name="GND_BRAKE")
    # gate: R83 pad 1 -> R82 pad 2 -> Q8 pin 4, 4 mm in all
    B.track("BRK_G", F, [(bx - 2.275, by - 7.93), (bx - 2.275, by - 6.0), (bx + 0.075, by - 6.0)], 0.4)
    for vx in (bx + 1.9, bx + 3.0):
        for vy in (by - 5.3, by - 4.2):
            B.via("GND", vx, vy)
    # D21 cathode -> bus pour on the bottom layer, through a via beside the pad
    B.track("VBUS", F, [(bx + 10.4, by + 3.7), (bx + 12.5, by + 3.7)], 0.6)
    B.via("VBUS", bx + 12.5, by + 3.7, 0.8, 0.4)
    for ph, x0 in D.X0.items():
        # phase node: FET pins -> straight strip -> motor terminal
        B.zone(f"PH_{ph}", F, [(x0 + 2.0, 3.6), (x0 + 10.0, 3.6), (x0 + 10.0, fy - 4.6), (x0 + 11.0, fy - 3.6),
                               (x0 + 13.9, fy - 3.6), (x0 + 13.9, fy + 2.0), (x0 + 1.5, fy + 2.0),
                               (x0 + 1.5, fy - 3.6), (x0 + 2.0, fy - 4.1)], prio=4, name=f"PH_{ph}")
        # low-side source -> shunt
        B.zone(f"SH_{ph}", F, [(x0 - 3.2, fy - 5.0), (x0 + 0.4, fy - 5.0), (x0 + 1.05, fy - 4.2),
                               (x0 + 1.05, fy + 2.0), (x0 - 1.1, fy + 2.0), (x0 - 1.1, fy - 2.4),
                               (x0 - 3.2, fy - 3.0)], prio=4, name=f"SH_{ph}")
        # Kelvin pair: from the two taps between the shunt pads to a common launch point west of the resistor;
        # from there the router takes both tracks to the amplifier side by side (router.py, PAIR_*)
        B.track(f"IS{ph}_P", F, [(x0 - 1.6, 58.05), (x0 - 2.5, 57.25), (x0 - 4.5, 57.25)], 0.25)
        B.track(f"IS{ph}_N", F, [(x0 - 1.6, 55.95), (x0 - 2.5, 56.75), (x0 - 4.5, 56.75)], 0.25)
        # shunt ground side: local pour stitched into the ground plane
        B.zone("GND", F, rectpts(x0 - 3.2, 44.6, x0 + 1.0, 54.8), prio=4, name=f"GND_SHUNT_{ph}")
        for vx in (x0 - 2.4, x0 - 1.1, x0 + 0.2):
            for vy in (45.6, 47.2, 48.8, 50.4, 52.0):
                if (vx, vy) != (x0 + 0.2, 52.0):         # that corner carries the ground pad of the snubber capacitor
                    B.via("GND", vx, vy)
        # snubber (not populated): its middle node lies on the edge of the phase pour, where the router sees only
        # foreign copper - the 0.6 mm link between the two pads is drawn here; the pour is cut back around it
        B.track(f"SNB_{ph}", F, [(x0 + 1.9, 52.0), (x0 + 3.55, 52.0)], 0.5)
        # high-side drain + its ceramic decoupling capacitor share a top-layer island
        B.zone("VBUS", F, [(x0 + 14.45, fy - 3.25), (x0 + 17.35, fy - 3.25), (x0 + 17.35, fy - 1.85),
                           (x0 + 16.3, fy - 1.3), (x0 + 16.3, fy + 2.0), (x0 + 14.3, fy + 2.0),
                           (x0 + 14.3, fy - 1.3)], prio=4, name=f"VBUS_TOP_{ph}")


def overlaps(board):
    """report courtyard overlaps so placement can be tuned (the real outlines, as KiCad's DRC compares them:
    a round capacitor's courtyard is a circle, not its bounding box)"""
    boxes = []
    for fp in board.GetFootprints():
        side = "B" if fp.IsFlipped() else "F"
        cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
        if cy.OutlineCount() == 0:
            continue
        bb = cy.BBox()
        boxes.append((fp.GetReference(), side, ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()),
                      pcbnew.SHAPE_POLY_SET(cy)))
    n = 0
    for i, a in enumerate(boxes):
        if a[2] < 0 or a[3] < 0 or a[4] > W or a[5] > H + 3.2:
            print("  off-board:", a[0], [round(v, 2) for v in a[2:6]])
        for b in boxes[i + 1:]:
            if a[1] == b[1] and a[2] < b[4] and b[2] < a[4] and a[3] < b[5] and b[3] < a[5]:
                ox = min(a[4], b[4]) - max(a[2], b[2]); oy = min(a[5], b[5]) - max(a[3], b[3])
                common = pcbnew.SHAPE_POLY_SET(a[6])
                common.BooleanIntersection(b[6], pcbnew.SHAPE_POLY_SET.PM_FAST)
                area = common.Area() / 1e12
                if min(ox, oy) > 0.02 and area > 0.01:
                    n += 1
                    print(f"  overlap: {a[0]} / {b[0]}  ({area:.2f} mm2 inside a {ox:.2f} x {oy:.2f} mm box)")
    print("courtyard overlaps:", n)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "place"
    if cmd == "place":
        place()
    elif cmd == "fill":
        fill()
    elif cmd == "finish":
        from finish_pcb import finish
        finish()

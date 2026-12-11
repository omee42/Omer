#!/usr/bin/python3
"""Build the PCB from design.py with the pcbnew API.

  gen_pcb.py place    -> footprints, nets, power copper, board outline (stage 1, unrouted board)
  router.py in out    -> stage 2, tracks and vias
  gen_pcb.py finish   -> stage 3: ground pours and silkscreen, zone fill, DRC (see finish_pcb.py)
"""
import json, math, os, subprocess, sys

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
LOCAL_LIB = "bldc_surucu"         # footprints of this project: kicad/bldc_surucu.pretty (listed in kicad/fp-lib-table)
W, H = D.BOARD_W, D.BOARD_H
DRAFT = bool(os.environ.get("BLDC_DRAFT"))        # placement study: no link to the schematic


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
        "min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.5, "min_through_hole_diameter": 0.3,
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
    sch.setdefault("drawing", {}).update({"intersheets_ref_show": True, "intersheets_ref_own_page": True,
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
def tune_footprint(fp, name, ref=""):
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
    if name == "R_2512_6332Metric" and ref == "R37":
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
        fp = pcbnew.FootprintLoad(os.path.join(KDIR if lib == LOCAL_LIB else FPDIR, lib + ".pretty"), name)
        if fp is None:
            raise SystemExit(f"footprint not found: {part['fp']}")
        tune_footprint(fp, name, part["ref"])
        fp.SetReference(part["ref"])
        fp.SetValue(part["value"])
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        if not DRAFT:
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
        if "dnp" in part["fields"] or "pad" in part["fields"]:      # pads only: not in the placement file, not in the parts list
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
    if not DRAFT:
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


def pad_xy(board, ref, num):
    for pad in board.FindFootprintByReference(ref).Pads():
        if pad.GetNumber() == str(num):
            return ToMM(pad.GetPosition().x), ToMM(pad.GetPosition().y)
    raise KeyError((ref, num))


def farm(B, net, xs, ys, dia=0.8, drill=0.4):
    """rows of vias (thermal and current path between the top copper and the bottom layer)"""
    for x in xs:
        for y in ys:
            B.via(net, x, y, dia, drill)


def power_copper(B):
    F, Bk, I1 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu
    board = B.b
    # solid ground plane on inner layer 1 (TI SLVA959 1.2: one continuous plane, every return path under its signal)
    B.zone("GND", I1, rectpts(0.4, 0.4, W - 0.4, H - 0.4), prio=0, clearance=0.25, name="GND_PLANE")
    qx, xi = D.QX, D.XI
    # ---- supply input: terminal (+) -> source of the ideal-diode MOSFET Q7 (same copper as Rev J)
    B.zone("VIN", Bk, [(xi - 26.6, 0.7), (qx - 5.5, 0.7), (qx - 5.5, 14.6), (xi - 14.0, 14.6), (xi - 14.0, 10.2),
                       (xi - 26.6, 10.2)], prio=5, name="VIN_BOTTOM")
    B.zone("VIN", F, [(xi - 26.6, 0.7), (qx + 3.45, 0.7), (qx + 3.45, 4.0), (qx - 5.1, 4.0), (qx - 5.1, 3.5),
                      (xi - 21.4, 3.5), (xi - 21.4, 8.2), (xi - 26.6, 8.2)], prio=5, name="VIN_TOP")
    B.zone("VIN", F, rectpts(5.3, 8.0, xi - 21.4, 9.95), prio=5, name="VIN_C80")        # input capacitor C80
    for vx in (qx - 11.1, qx - 9.75, qx - 8.4, qx - 7.05, qx - 5.7):
        for vy in (1.45, 2.75):
            B.via("VIN", vx, vy, 1.0, 0.5)
    # Q7 drain -> DC bus: top copper down to the first bulk capacitor, stitched to the bottom-layer bus
    B.zone("VBUS", F, rectpts(qx - 5.25, 5.95, qx + 5.25, 21.4), prio=4, name="VBUS_Q7")
    farm(B, "VBUS", [qx - 4.5 + 1.5 * i for i in range(7)], (15.25, 16.75), 1.0, 0.5)
    B.track("VBUS", F, [(qx - 7.0, 4.5), (qx - 5.5, 4.5)], 0.3)          # U7 pin 6 (drain sense)
    B.via("VBUS", qx - 5.5, 4.5, 0.6, 0.3)
    B.track("VBUS", pcbnew.In2_Cu, [(qx - 5.5, 4.5), (qx - 5.5, 15.25), (qx - 4.5, 15.25)], 0.3)
    # ---- DC bus (+) on the bottom layer: under the bulk capacitors, under the high-side row and on to the brake.
    # It stays clear of the low-side row (phase islands there) and of the controller / control area.
    B.zone("VBUS", Bk, [(2.5, 15.2), (qx - 4.9, 15.2), (qx - 4.9, 6.0), (qx + 5.2, 6.0), (qx + 5.2, 13.0),
                        (W - 2.5, 13.0), (W - 2.5, H - 1.0), (92.5, H - 1.0), (92.5, 48.2),
                        (104.0, 48.2), (104.0, 31.2), (40.0, 31.2), (40.0, 49.5), (2.5, 49.5)],
           prio=3, name="VBUS_BOTTOM")
    ybus0, ybus1 = D.Y_BUS
    for ph, xc in D.XC.items():
        fx = xc + D.FET_DX
        yh, yl = D.Y_HS, D.Y_LS
        # high-side drain: top copper from the ceramic capacitors to the drain pad, 24 vias into the bus below
        B.zone("VBUS", F, rectpts(xc - 8.4, 15.9, xc - 0.3, yh + 1.6), prio=4, name=f"VBUS_TOP_{ph}")
        farm(B, "VBUS", [xc - 7.6 + 1.1 * i for i in range(7)], (18.7, 19.9))
        farm(B, "VBUS", (xc - 7.3, xc - 6.2), [yh - 2.9 + 1.0 * i for i in range(5)])
        # switch node: high-side sources -> low-side drain -> strip up to the motor terminal (one piece of copper,
        # no layer change in the motor current path: TI SLVA959 6.3.1 / 6.3.2).  The notch holds the gate parts.
        B.zone(f"PH_{ph}", F, [(xc + 0.2, 3.6), (xc + 7.4, 3.6), (xc + 7.4, yl + 1.55), (xc - 7.6, yl + 1.55),
                               (xc - 7.6, yh + 1.8), (xc - 1.75, yh + 1.8), (xc - 1.75, yl - 3.8), (xc + 0.2, yl - 3.8)],
               prio=4, name=f"PH_{ph}")
        # low-side drain: thermal vias beside the pad into a bottom-layer island (pressed against the heat sink)
        ys = [yl - 2.8 + 0.95 * i for i in range(5)]
        farm(B, f"PH_{ph}", (xc - 7.0, xc - 5.9), ys)
        farm(B, f"PH_{ph}", (xc + 0.75, xc + 1.85), ys)
        B.zone(f"PH_{ph}", Bk, rectpts(xc - 8.0, yl - 3.8, xc + 7.6, yl + 1.8), prio=4, name=f"PH_{ph}_ALT")
        # low-side sources -> neck -> common source bus
        B.zone("LSS", F, rectpts(xc - 7.6, yl + 1.9, xc - 1.75, ybus0 + 0.2), prio=4, name=f"LSS_{ph}")
        # 1 oz copper: the phase strip is doubled on inner layer 2 (joined by the terminal pins and the strip's vias),
        # the low-side return is doubled on the bottom layer (12 vias under each low-side MOSFET's source copper)
        B.zone(f"PH_{ph}", pcbnew.In2_Cu, rectpts(xc + 0.45, 3.6, xc + 7.4, yl + 1.55), prio=4, name=f"PH_{ph}_IN2")
        farm(B, "LSS", (xc - 7.0, xc - 5.9, xc - 4.8, xc - 3.7), (40.2, 41.3, 42.4))
        # gate parts: gate pad -> gate resistor -> via to inner layer 2; pull-down resistor beside it
        gx, gy = pad_xy(board, f"Q{2*'UVW'.index(ph)+1}", 4)
        g1, g2 = D.GR_DY - 0.825, D.GR_DY + 0.825            # the two pads of a gate resistor
        B.track(f"GHG_{ph}", F, [(gx, gy), (gx, yh + g1), (fx + 3.5, yh + g1)], 0.4)
        B.track(f"GH_{ph}", F, [(gx, yh + g2), (xc - 1.0, yh + g2 + 1.1)], 0.4)
        B.via(f"GH_{ph}", xc - 1.0, yh + g2 + 1.1, 0.6, 0.3)
        nx, ny = pad_xy(board, f"NT{'UVW'.index(ph)+1}", 2)
        B.track(f"SH_{ph}", F, [(nx, ny), (xc - 2.25, yh + 6.0)], 0.3)
        B.via(f"SH_{ph}", xc - 2.25, yh + 6.0, 0.6, 0.3)
        gx, gy = pad_xy(board, f"Q{2*'UVW'.index(ph)+2}", 4)
        B.track(f"GLG_{ph}", F, [(gx, gy), (gx, yl + g1), (fx + 3.5, yl + g1)], 0.4)
        B.track(f"GL_{ph}", F, [(gx, yl + g2), (xc - 1.0, yl + g2 + 0.95)], 0.4)
        B.via(f"GL_{ph}", xc - 1.0, yl + g2 + 0.95, 0.6, 0.3)
        B.track("LSS", F, [(fx + 3.5, yl + g2), (fx + 3.5, ybus0 + 0.3)], 0.4)
        # snubber (not populated): link between its two parts
        B.track(f"SNB_{ph}", F, [(xc + 6.2, 38.9625), (xc + 6.2, 40.55)], 0.5)
    # ---- low-side source bus and the single shunt (TI SLVA959 7.5: in line with the power stage, between the
    # low-side sources and the star-point ground)
    xs = list(D.XC.values())
    B.zone("LSS", F, rectpts(xs[0] - 7.6, ybus0, xs[-1] + 1.6, ybus1), prio=4, name="LSS_BUS")
    sx, sy = D.SH_X, D.SH_Y
    B.zone("LSS", F, rectpts(sx - 2.2, ybus1 - 0.1, sx + 2.2, sy - 1.7), prio=4, name="LSS_SHUNT")
    B.zone("GND", F, rectpts(sx - 2.2, sy + 1.7, sx + 2.2, sy + 6.6), prio=4, name="GND_SHUNT")
    farm(B, "GND", (sx - 1.65, sx - 0.55, sx + 0.55, sx + 1.65), (sy + 4.1, sy + 5.1, sy + 6.1))
    # second layer of the low-side return: under the bus and the necks (outside the heat-sink zone), up to the shunt
    hs_y2 = D.HEATSINK[3]
    B.zone("LSS", Bk, [(xs[0] - 7.6, hs_y2 + 0.6), (xs[-1] + 1.6, hs_y2 + 0.6), (xs[-1] + 1.6, ybus1 + 0.7), (sx + 2.2, ybus1 + 0.7),
                       (sx + 2.2, 49.6), (sx - 2.2, 49.6), (sx - 2.2, ybus1 + 0.7), (xs[0] - 7.6, ybus1 + 0.7)],
           prio=4, name="LSS_BOTTOM")
    farm(B, "LSS", (sx - 1.6, sx - 0.5, sx + 0.6, sx + 1.7), (44.3, 45.4, 47.6, 48.7))
    # Kelvin pair: from the two taps between the shunt pads to a common launch point (the router continues as a pair)
    B.track("ISP", F, [(sx, sy - 1.05), (sx + 0.9, sy - 0.25), (sx + 2.3, sy - 0.25), (sx + 3.5, sy - 0.25)], 0.25)
    B.track("ISN", F, [(sx, sy + 1.05), (sx + 0.9, sy + 0.25), (sx + 2.3, sy + 0.25), (sx + 3.1, sy + 1.05),
                       (sx + 3.5, sy + 1.4)], 0.25)
    # ---- controller: every pin leaves the 0.4 mm pitch package on a hand-defined path.  Rules behind the paths
    # (TI SLLSG20A 10.5, SLVA959 5.3): each capacitor in line with its pin on the same layer, no via between a
    # supply pin and its capacitor, bends staggered so that neighbouring lines keep 0.2 mm, vias only on signals.
    u1 = board.FindFootprintByReference("U1")
    cx, cy = ToMM(u1.GetPosition().x), ToMM(u1.GetPosition().y)
    assert (cx, cy) == (73.5, 55.25) and u1.GetOrientationDegrees() == 180, "the routes below assume this position"
    pin = {}
    for pad in u1.Pads():
        if pad.GetNumber() in ("", "37"):
            continue
        px, py = round(ToMM(pad.GetPosition().x), 3), round(ToMM(pad.GetPosition().y), 3)
        if pad.GetNetname() == "GND":           # ground pins join the exposed pad
            dx, dy = px - cx, py - cy
            inner = (px - math.copysign(0.6, dx), py) if abs(abs(dx) - 1.9) < 0.05 else (px, py - math.copysign(0.6, dy))
            B.track("GND", F, [(px, py), inner], 0.2)
        else:
            pin[pad.GetNetname()] = (px, py)
    T, Bm, L, Rr = 52.85, 57.65, 71.6, 75.4     # pad rows: top, bottom, left, right
    E = 0.15                                    # escape width between the 0.2 mm pads
    ESC = {
        # top row: bootstrap capacitors above the package, gate lines to vias between them
        "SH_U": [([(72.1, T), (72.1, 52.2), (71.5, 51.6)], E), ([(71.5, 51.6), (70.5, 50.6), (70.5, 49.6), (70.35, 49.0)], 0.25)],
        "BST_U": [([(72.5, T), (72.5, 51.9), (71.7, 51.1)], E), ([(71.7, 51.1), (71.7, 49.5), (71.9, 49.0)], 0.25)],
        "GL_V": [([(72.9, T), (72.9, 51.6), (72.5, 51.2), (72.5, 50.5)], E)],
        "GH_V": [([(73.3, T), (73.3, 52.2), (73.25, 50.0)], E)],
        "SH_V": [([(73.7, T), (73.7, 51.4), (74.0, 51.1)], E), ([(74.0, 51.1), (74.0, 49.6), (73.9, 49.0)], 0.25)],
        "BST_V": [([(74.1, T), (74.1, 51.8), (74.9, 51.0)], E), ([(74.9, 51.0), (74.9, 49.6), (75.3, 49.1)], 0.25)],
        "GL_W": [([(74.5, T), (74.5, 52.0), (75.75, 50.75)], E)],
        "GH_W": [([(74.9, T), (74.9, 52.2), (75.6, 51.5), (76.5, 51.5)], E)],
        # right side: bootstrap W, gate supply, charge pump, bridge supply, regulator MOSFET
        "SH_W": [([(Rr, 53.45), (76.9, 53.45), (77.6, 52.75)], E), ([(77.6, 52.75), (77.6, 51.4), (78.3, 50.95), (78.9, 50.7), (78.9, 49.75)], 0.25)],
        "BST_W": [([(Rr, 53.85), (77.3, 53.85), (77.9, 53.25), (78.4, 53.1)], E)],
        "GVDD": [([(Rr, 54.25), (77.5, 54.25), (77.7, 54.05), (78.0, 54.05)], E), ([(78.0, 54.05), (80.6, 54.05), (80.9, 53.75)], 0.4),
                 ([(80.9, 53.75), (82.1, 53.4), (82.65, 52.85), (82.65, 51.5), (83.4, 50.75)], 0.25)],
        "CPH": [([(Rr, 54.65), (82.6, 54.65), (83.3, 53.95), (83.4, 53.0)], E)],
        "CPL": [([(Rr, 55.05), (82.9, 55.05), (83.3, 55.3)], E)],
        "PVDD": [([(Rr, 55.45), (77.1, 55.45)], E),
                 ([(77.1, 55.45), (77.3, 56.15), (77.7, 56.8), (79.5, 56.8), (79.8, 56.5), (85.0, 56.5), (85.6, 55.9), (85.6, 51.5),
                   (86.6, 50.5), (90.3, 50.5)], 0.25)],
        "GCTRL": [([(Rr, 56.25), (76.25, 56.25), (77.25, 57.25)], E), ([(77.25, 57.25), (78.0, 57.5), (79.9, 57.5), (80.3, 57.6)], 0.2),
                  ([(78.9, 57.5), (78.9, 58.5)], 0.2)],
        "VREG": [([(Rr, 56.65), (75.85, 56.65), (76.6, 57.4)], E), ([(76.6, 57.4), (77.0, 57.8), (77.0, 58.4), (76.1, 58.4)], 0.3),
                 ([(81.665, 57.6), (84.205, 57.6), (85.25, 57.75)], 0.5)],
        # left side: gate lines U to vias, low-side source return up to the bus, shunt amplifier, logic
        "GH_U": [([(L, 53.45), (71.25, 53.45), (70.95, 53.15), (71.0, 52.5)], E)],
        "GL_U": [([(L, 53.85), (70.9, 53.85), (70.55, 53.5), (70.25, 53.5)], E)],
        "LSS": [([(L, 54.25), (70.9, 54.25)], E), ([(70.9, 54.25), (69.6, 54.25), (69.2, 53.85)], 0.2),
                ([(69.2, 53.85), (69.2, 52.6)], 0.3), ([(69.2, 52.6), (69.2, ybus1 - 1.5)], 0.5)],
        "SP": [([(L, 54.65), (69.0, 54.65), (68.05, 53.7), (67.7, 53.5)], E), ([(67.7, 53.5), (67.1, 53.3), (66.2, 53.25)], 0.25)],
        "SN": [([(L, 55.05), (67.6, 55.05)], E), ([(67.6, 55.05), (67.1, 54.95), (66.2, 55.0)], 0.25)],
        "DRVOFF": [([(L, 55.45), (70.6, 55.45), (70.2, 55.65)], E)],
        "AVDD": [([(L, 56.25), (69.8, 56.25)], E), ([(69.8, 56.25), (69.5, 56.25), (69.2, 56.45)], 0.3)],
        "SPEED_WAKE": [([(L, 56.65), (70.5, 56.65), (70.15, 57.0), (70.0, 57.0)], E)],
        "FG": [([(L, 57.05), (71.0, 57.05), (70.75, 57.3), (70.75, 58.0)], E)],
        # bottom row: logic to vias, DVDD and BRAKE to their parts
        "SDA": [([(72.1, Bm), (72.1, 58.15), (71.25, 59.0)], E)],
        "SCL": [([(72.5, Bm), (72.5, 58.4), (72.0, 58.9), (72.0, 59.75)], E)],
        "DIR": [([(72.9, Bm), (72.9, 58.5), (72.75, 59.0)], E)],
        "SPEED_ANA": [([(73.7, Bm), (73.7, 59.0), (73.5, 59.75)], E)],
        "BRAKE": [([(74.1, Bm), (74.1, 59.9), (73.9, 60.6)], E)],
        "NFAULT": [([(74.5, Bm), (74.5, 58.6), (74.75, 58.85), (74.75, 59.25)], E)],
        "DVDD": [([(74.9, Bm), (74.9, 58.25), (75.35, 58.7), (75.35, 60.3)], E)],
    }
    VIAS = {"SH_U": [(70.5, 50.0)], "SH_V": [(74.0, 50.5)], "SH_W": [(78.9, 49.75)], "GL_V": [(72.5, 50.5)], "GH_V": [(73.25, 50.0)], "GL_W": [(75.75, 50.75)],
            "GH_W": [(76.5, 51.5)], "GH_U": [(71.0, 52.5)], "GL_U": [(70.25, 53.5)], "DRVOFF": [(70.2, 55.65)],
            "SPEED_WAKE": [(70.0, 57.0)], "FG": [(70.75, 58.0)], "SDA": [(71.25, 59.0)], "SCL": [(72.0, 59.75)],
            "DIR": [(72.75, 59.0)], "SPEED_ANA": [(73.5, 59.75)], "NFAULT": [(74.75, 59.25)],
            "VREG": [(76.1, 58.4), (85.25, 57.75)]}
    assert set(ESC) == set(pin), set(ESC) ^ set(pin)
    for net, lines in ESC.items():
        assert lines[0][0][0] == pin[net], (net, lines[0][0][0], pin[net])
        for pts, w in lines:
            B.track(net, F, pts, w)
        for x, y in VIAS.get(net, ()):
            B.via(net, x, y, 0.6, 0.3)
    # ---- gate drive: from the vias at the controller to the vias at the MOSFETs on inner layer 2, 0.4 mm wide
    # (TI SLVA959: gate traces >= 15-20 mil, as short as possible, the source return beside its gate line).  The
    # order of the three lines of a phase follows from the pin order of the controller, so no line crosses another.
    ygh, ygl = D.Y_HS + D.GR_DY + 0.825 + 1.1, D.Y_LS + D.GR_DY + 0.825 + 0.95       # the vias at the gate resistors
    GATE = {
        "GL_V": [(72.5, 50.5), (72.5, ygl)],
        "GH_V": [(73.25, 50.0), (73.25, 42.3), (72.65, 41.7), (72.65, ygh + 0.475), (72.5, ygh + 0.225), (72.5, ygh)],
        "SH_V": [(74.0, 50.5), (74.0, 42.1), (73.3, 41.4), (73.3, 30.9), (72.9, 30.5), (71.25, 30.5)],
        "SH_U": [(70.5, 50.0), (69.5, 50.0), (67.3, 52.2), (57.3, 52.2), (56.8, 51.7), (56.8, 31.0), (56.3, 30.5), (54.75, 30.5)],
        "GL_U": [(70.25, 53.5), (69.6, 52.85), (56.65, 52.85), (56.0, 52.2), (56.0, ygl)],
        "GH_U": [(71.0, 52.5), (71.0, 54.0), (70.6, 54.4), (69.6, 54.4), (68.7, 53.5), (55.9, 53.5), (55.25, 52.85),
                 (55.25, ygh + 0.875), (56.0, ygh + 0.125), (56.0, ygh)],
        "SH_W": [(78.9, 49.75), (87.1, 49.75), (87.6, 49.25), (87.6, 30.65), (87.75, 30.5)],
        "GH_W": [(76.5, 51.5), (77.0, 51.5), (78.0, 50.5), (87.6, 50.5), (88.25, 49.85), (88.25, ygh + 0.775), (89.0, ygh + 0.025), (89.0, ygh)],
        "GL_W": [(75.75, 50.75), (75.75, 51.9), (76.2, 52.35), (77.2, 52.35), (78.4, 51.15), (88.35, 51.15), (89.0, 50.5),
                 (89.0, ygl)],
    }
    viapos = {(t.GetNetname(), round(ToMM(t.GetPosition().x), 3), round(ToMM(t.GetPosition().y), 3))
              for t in board.GetTracks() if t.GetClass() == "PCB_VIA"}
    for net, pts in GATE.items():
        for end in (pts[0], pts[-1]):
            assert (net, round(end[0], 3), round(end[1], 3)) in viapos, f"{net}: no via at {end}"
        B.track(net, pcbnew.In2_Cu, pts, 0.4)
    B.track("VREG_D", F, [(84.2, 61.1), (86.1, 60.9)], 0.5)         # Q9 drain -> R91
    B.track("VREG_D", F, [(86.1, 60.9), (86.9, 59.7), (87.9, 58.5)], 0.4)         # C99 at the drain
    # ---- brake chopper (footprints only): switched node, source ground, freewheel diode
    bx = D.BX
    q8x, q8y = bx + 4.5, 20.0
    B.zone("BRK_SW", F, rectpts(bx - 1.8, q8y + 1.75, bx + 13.75, 28.8), prio=4, name="BRK_SW")
    B.zone("GND", F, [(q8x - 1.3, q8y - 6.6), (q8x + 0.9, q8y - 6.6), (q8x + 0.9, q8y - 3.8), (q8x + 2.9, q8y - 3.8),
                      (q8x + 2.9, q8y - 1.6), (q8x - 1.3, q8y - 1.6)], prio=4, name="GND_BRAKE")     # clear of D23's cathode pad
    farm(B, "GND", (q8x - 0.7, q8x + 0.3), (q8y - 5.8, q8y - 4.5), 0.6, 0.3)
    dx = bx + 12.0
    for vx in (dx - 0.6, dx + 0.6):
        B.track("VBUS", F, [(vx, 19.5), (vx, 17.2)], 0.6)
        B.via("VBUS", vx, 17.2, 0.8, 0.4)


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

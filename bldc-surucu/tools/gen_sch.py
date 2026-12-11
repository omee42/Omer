#!/usr/bin/env python3
"""Generate the KiCad schematic from design.py.

The schematic is a small hierarchy: a block-diagram root sheet plus one wired page per function
(power, MCU, one page per motor phase, control inputs).  design.py says what is connected to what;
this file only decides where things are drawn.  After drawing, the connectivity of the wires is
checked against design.py, first with a built-in check and then with the netlist KiCad itself exports.

All drawing coordinates are in grid units of 1.27 mm (50 mil), y pointing down.
"""
import collections, json, math, os, subprocess, sys, tempfile, uuid

sys.path.insert(0, os.path.dirname(__file__))
from sexpr import Sym, dump, load_symbol, symbol_pins, parse, find, first
import design as D

KDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kicad")
OUT = os.path.join(KDIR, D.PROJECT + ".kicad_sch")
NS = uuid.UUID("6f1d2c1e-5a55-4a57-9d0b-b1dc0500a000")
ROOT_UUID = str(uuid.uuid5(NS, "root"))
POWER = {"GND": "power:GND", "+3V3": "power:+3V3", "+12V": "power:+12V", "+3.3VA": "power:+3.3VA",
         "VBUS": "power:VBUS"}
U = 1.27
BYREF = {p["ref"]: p for p in D.PARTS}
FIELDNAMES = {"mpn": "MPN", "note": "Not", "tol": "Tolerans", "vr": "Anma gerilimi (V)", "diel": "Tip", "dnp": "Takılmaz"}


def uid(*a):
    return str(uuid.uuid5(NS, "/".join(str(x) for x in a)))


def S(*a):
    return [Sym(a[0])] + list(a[1:])


def mm(v):
    return round(v * U, 4)


def xf(px, py, rot):
    """library point (y up) -> sheet offset (y down) for a symbol rotated by rot degrees"""
    x, y = px, -py
    t = math.radians(rot)
    c, s = round(math.cos(t)), round(math.sin(t))
    return (x * c + y * s, -x * s + y * c)


def font(size=1.27, bold=False, justify=None, hide=False, color=None):
    f = S("font", S("size", size, size))
    if bold:
        f.append(Sym("bold"))
    if color:
        f.append(S("color", *color))
    e = S("effects", f)
    if justify:
        e.append(S("justify", *[Sym(j) for j in justify]))
    if hide:
        e.append(Sym("hide"))
    return e


def stroke(width=0.0, kind="default", color=None):
    s = S("stroke", S("width", width), S("type", Sym(kind)))
    if color:
        s.append(S("color", *color))
    return s


def resolve_pins(part, pins):
    """pin number -> net, accepting either pin names or pin numbers as keys"""
    out = {}
    for key, net in part["pins"].items():
        hits = [p for p in pins if p["name"] == key] or [p for p in pins if p["number"] == key]
        if not hits:
            raise SystemExit(f"{part['ref']}: no pin '{key}' in {part['sym']}")
        for p in hits:
            out[p["number"]] = net
    return out


def fld(name, text, x, y, just="c", rot=0, mirror=None, hide=False, size=1.27):
    """Symbol field at an absolute position.  'just' is how the text should look on the page; KiCad stores
    it relative to the symbol, so it is swapped for the orientations where KiCad flips it back."""
    flip = (rot in (90, 180)) != (mirror == "y")
    j = {"l": "left", "r": "right"}.get(just)
    if j and flip:
        j = "right" if j == "left" else "left"
    return S("property", name, text, S("at", mm(x), mm(y), 90 if rot in (90, 270) else 0),
             font(size, justify=[j] if j else None, hide=hide))


# how far the reference / value text sits from the centre of a two-pin symbol:
#   name -> (pins are vertical at rot 0, text offset beside the body, text offset above / below the body)
TWO = {"R": (True, 2.0, 2.0), "C": (True, 2.6, 2.7), "C_Polarized": (True, 2.6, 2.7), "L": (True, 2.0, 2.0),
       "Fuse": (True, 2.0, 2.0), "FerriteBead": (True, 2.4, 3.0), "Thermistor_NTC": (True, 2.8, 2.4),
       "D": (False, 2.4, 2.4), "D_Zener": (False, 2.4, 2.4), "D_Schottky": (False, 2.4, 2.4), "LED": (False, 2.6, 2.4),
       "NetTie_2": (False, 2.0, 1.6), "SW_Push": (False, 3.4, 2.2)}

PAGES = []
WHERE = {}                 # ref -> Page
pwr_count = [0]


class Pl(dict):
    """pin name / pin number -> (x, y) of a placed part; .a and .b are pins 1 and 2"""
    a = property(lambda s: s["1"])
    b = property(lambda s: s["2"])


class Page:
    def __init__(self, key, name, fname, title, comment=""):
        self.key, self.name, self.fname, self.title, self.comment = key, name, fname, title, comment
        self.root = key == "root"
        self.uuid = ROOT_UUID if self.root else uid("sheet", key)       # uuid of the sheet symbol
        self.path = "/" + ROOT_UUID + ("" if self.root else "/" + self.uuid)
        self.number = len(PAGES) + 1
        self.items, self.wires, self.labels, self.libs = [], [], [], {}
        self.pins = collections.defaultdict(list)       # point -> [(ref, pin number)]
        self.pwr_pts = set()
        PAGES.append(self)

    # ------------------------------------------------------------------ symbols
    def lib(self, libid):
        if libid not in self.libs:
            self.libs[libid] = load_symbol(libid)
        return self.libs[libid]

    def part(self, ref, x, y, rot=0, mirror=None, lab=None, refat=None, valat=None):
        """Place a part of design.py.  lab: where the reference / value text goes for two-pin parts
        ('r' right, 'l' left, 'tb' above + below, 't' one line above, 'b' one line below);
        refat / valat = (dx, dy, justification) override it."""
        p = BYREF[ref]
        if ref in WHERE:
            raise SystemExit(f"{ref} placed twice")
        WHERE[ref] = self
        if mirror and rot:
            raise SystemExit("mirror is only supported together with rot=0")
        pins = symbol_pins(self.lib(p["sym"]))
        nets = resolve_pins(p, pins)
        name = p["sym"].split(":")[1]
        sym = S("symbol", S("lib_id", p["sym"]), S("at", mm(x), mm(y), rot))
        if mirror:
            sym.append(S("mirror", Sym(mirror)))
        sym += [S("unit", 1), S("in_bom", Sym("no" if "dnp" in p["fields"] else "yes")), S("on_board", Sym("yes")),
                S("dnp", Sym("yes" if "dnp" in p["fields"] else "no")),
                S("uuid", uid("sym", ref))]
        if name in TWO and not (refat or valat):
            vert0, side, above = TWO[name]
            vertical = vert0 == (rot in (0, 180))
            lab = lab or ("r" if vertical else "tb")
            pos = {"r": ((side, -1.0, "l"), (side, 1.0, "l")), "l": ((-side, -1.0, "r"), (-side, 1.0, "r")),
                   "tb": ((0, -above, "c"), (0, above + 0.2, "c")),
                   "t": ((-0.5, -above, "r"), (0.5, -above, "l")), "b": ((-0.5, above + 0.2, "r"), (0.5, above + 0.2, "l"))}
            refat, valat = pos[lab]
        refat = refat or (0, -4, "c")
        valat = valat or (0, 4, "c")
        sym.append(fld("Reference", ref, x + refat[0], y + refat[1], refat[2], rot, mirror))
        sym.append(fld("Value", p["value"], x + valat[0], y + valat[1], valat[2], rot, mirror))
        sym.append(fld("Footprint", p["fp"], x, y, hide=True))
        sym.append(fld("Datasheet", "~", x, y, hide=True))
        for k, v in p["fields"].items():
            sym.append(fld(FIELDNAMES.get(k, k), v, x, y, hide=True))
        for n in sorted(set(q["number"] for q in pins)):
            sym.append(S("pin", n, S("uuid", uid("pin", ref, n))))
        sym.append(S("instances", S("project", D.PROJECT, S("path", self.path, S("reference", ref), S("unit", 1)))))
        self.items.append(sym)
        out = Pl()
        ncs = set(D.NC_PINS.get(ref, []))
        for q in pins:
            px, py = q["x"] / U, q["y"] / U
            if abs(px - round(px)) > 1e-6 or abs(py - round(py)) > 1e-6:
                raise SystemExit(f"{ref}: pin {q['number']} is off the 1.27 mm grid")
            px, py = round(px), round(py)
            if mirror == "y":
                px = -px
            if mirror == "x":
                py = -py
            ox, oy = xf(px, py, rot)
            pt = (x + ox, y + oy)
            if q["number"] in nets:
                self.pins[pt].append((ref, q["number"]))
            elif q["name"] in ncs:
                self.items.append(S("no_connect", S("at", mm(pt[0]), mm(pt[1])), S("uuid", uid("nc", ref, q["number"]))))
            else:
                raise SystemExit(f"{ref} pin {q['number']} ({q['name']}) has no net and is not in NC_PINS")
            out[q["number"]] = pt
            if q["name"] != "~":
                out.setdefault(q["name"], pt)
        return out

    def power(self, net, pt, flag=False):
        """power symbol (or a PWR_FLAG) with its pin at pt"""
        pwr_count[0] += 1
        ref = f"#FLG{pwr_count[0]:03d}" if flag else f"#PWR{pwr_count[0]:03d}"
        libid = "power:PWR_FLAG" if flag else POWER[net]
        self.lib(libid)
        x, y = pt
        sym = S("symbol", S("lib_id", libid), S("at", mm(x), mm(y), 0), S("unit", 1), S("in_bom", Sym("no")),
                S("on_board", Sym("no")), S("dnp", Sym("no")), S("uuid", uid("sym", ref)),
                fld("Reference", ref, x, y, hide=True),
                fld("Value", "PWR_FLAG" if flag else net, x, y - 3.0, hide=flag or net == "GND"),
                fld("Footprint", "", x, y, hide=True), fld("Datasheet", "", x, y, hide=True),
                S("pin", "1", S("uuid", uid("pin", ref, 1))),
                S("instances", S("project", D.PROJECT, S("path", self.path, S("reference", ref), S("unit", 1)))))
        self.items.append(sym)
        self.pwr_pts.add(pt)
        if not flag:
            self.labels.append(("g", net, pt))

    def gnd(self, pt, d=2):
        """ground symbol d units below pt"""
        end = (pt[0], pt[1] + d)
        if d:
            self.wire(pt, end)
        self.power("GND", end)

    def pwr(self, net, pt, d=2):
        """supply symbol d units above pt"""
        end = (pt[0], pt[1] - d)
        if d:
            self.wire(pt, end)
        self.power(net, end)

    def flag(self, pt):
        self.power(None, pt, flag=True)

    # ------------------------------------------------------------------ wires and labels
    def wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                raise SystemExit(f"{self.key}: diagonal wire {a} -> {b}")
            if a != b:
                self.wires.append((a, b))

    def glabel(self, net, pt, ang=0, shape="input"):
        """global label (a signal that continues on another page); ang 0 = text to the right of pt"""
        x, y = pt
        just = "left" if ang in (0, 90) else "right"
        self.items.append(S("global_label", net, S("shape", Sym(shape)), S("at", mm(x), mm(y), ang),
                            S("fields_autoplaced"), font(1.27, justify=[just]), S("uuid", uid("gl", self.key, net, x, y)),
                            S("property", "Intersheetrefs", "${INTERSHEET_REFS}",
                              S("at", mm(x + (len(net) * 0.94 + 2.8) * (1 if ang == 0 else -1)), mm(y), 0),
                              font(1.27, justify=[just]))))
        self.labels.append(("g", net, pt))

    def label(self, net, pt, ang=0):
        """local net name written on a wire"""
        x, y = pt
        just = ["left", "bottom"] if ang in (0, 90) else ["right", "bottom"]
        self.items.append(S("label", net, S("at", mm(x), mm(y), ang), S("fields_autoplaced"), font(1.27, justify=just),
                            S("uuid", uid("ll", self.key, net, x, y))))
        self.labels.append(("l", net, pt))

    # ------------------------------------------------------------------ graphics
    def text(self, x, y, s, size=1.5, bold=False, just=("left", "top"), color=None):
        self.items.append(S("text", s, S("at", mm(x), mm(y), 0), font(size, bold=bold, justify=list(just), color=color),
                            S("uuid", uid("txt", self.key, x, y, s[:24]))))

    def box(self, x1, y1, x2, y2, kind="dash", width=0.2, color=None, fill=None):
        self.items.append(S("rectangle", S("start", mm(x1), mm(y1)), S("end", mm(x2), mm(y2)), stroke(width, kind, color),
                            S("fill", S("type", Sym("color")), S("color", *fill)) if fill else S("fill", S("type", Sym("none"))),
                            S("uuid", uid("box", self.key, x1, y1, x2, y2))))

    def line(self, *pts, kind="solid", width=0.25, color=None):
        self.items.append(S("polyline", S("pts", *[S("xy", mm(x), mm(y)) for x, y in pts]), stroke(width, kind, color),
                            S("fill", S("type", Sym("none"))), S("uuid", uid("ln", self.key, *pts))))

    def arrow(self, *pts, color=None, width=0.4, both=False):
        """polyline with an arrow head at its end (and at its start when both=True)"""
        self.line(*pts, width=width, color=color)
        ends = [(pts[-2], pts[-1])] + ([(pts[1], pts[0])] if both else [])
        for (x0, y0), (x1, y1) in ends:
            d = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / d, (y1 - y0) / d
            a, b = 1.8, 0.8
            self.line((x1 - a * ux - b * uy, y1 - a * uy + b * ux), (x1, y1), (x1 - a * ux + b * uy, y1 - a * uy - b * ux),
                      width=width, color=color)

    # ------------------------------------------------------------------ connectivity
    def segments(self):
        """Wires broken at every connection point lying on them, so that everything that touches is joined
        the way KiCad joins it: end to end."""
        pts = set(self.pins) | {p for _, _, p in self.labels} | {e for w in self.wires for e in w}
        segs = set()
        for a, b in self.wires:
            lo, hi = min(a, b), max(a, b)
            on = sorted(p for p in pts if lo[0] <= p[0] <= hi[0] and lo[1] <= p[1] <= hi[1])
            segs.update(zip(on, on[1:]))
        return segs

    def finish(self):
        segs = self.segments()
        ends = collections.Counter(p for s in segs for p in s)
        fixed = set(self.pins) | {p for _, _, p in self.labels}
        # merge straight runs that were only broken by a wire crossing another wire's end point
        merged = []
        for axis in (0, 1):
            lines = collections.defaultdict(list)
            for a, b in segs:
                if a[axis] != b[axis]:
                    lines[a[1 - axis]].append((a, b))
            for run in lines.values():
                run.sort()
                cur = list(run[0])
                for a, b in run[1:]:
                    if a == cur[1] and ends[a] == 2 and a not in fixed:
                        cur[1] = b
                    else:
                        merged.append(tuple(cur))
                        cur = [a, b]
                merged.append(tuple(cur))
        for a, b in sorted(merged):
            self.items.append(S("wire", S("pts", S("xy", mm(a[0]), mm(a[1])), S("xy", mm(b[0]), mm(b[1]))), stroke(),
                                S("uuid", uid("w", self.key, a, b))))
        for p in sorted(ends):
            if ends[p] >= 3 or (ends[p] == 2 and (p in self.pins or p in self.pwr_pts)):
                self.items.append(S("junction", S("at", mm(p[0]), mm(p[1])), S("diameter", 0), S("color", 0, 0, 0, 0),
                                    S("uuid", uid("j", self.key, p))))
        return segs

    def write(self):
        root = S("kicad_sch", S("version", 20230121), S("generator", Sym("eeschema")),
                 S("uuid", ROOT_UUID if self.root else uid("file", self.key)), S("paper", "A4"),
                 S("title_block", S("title", self.title), S("date", D.DATE), S("rev", D.REV), S("company", "omee42"),
                   S("comment", 1, self.comment), S("comment", 2, D.TITLE)),
                 S("lib_symbols", *[self.libs[k] for k in sorted(self.libs)]))
        root.extend(self.items)
        if self.root:
            root.append(S("sheet_instances", S("path", "/", S("page", "1"))))
        os.makedirs(KDIR, exist_ok=True)
        with open(os.path.join(KDIR, self.fname), "w") as f:
            f.write(dump(root) + "\n")


def check(segs_by_page):
    """Compare the drawn connectivity with design.py; returns the list of problems."""
    parent = {}

    def find_(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def join(a, b):
        parent[find_(a)] = find_(b)

    want = {}
    missing = [p["ref"] for p in D.PARTS if p["ref"] not in WHERE]
    for p in D.PARTS:
        if p["ref"] in missing:
            continue
        for num, net in resolve_pins(p, symbol_pins(load_symbol(p["sym"]))).items():
            want[(p["ref"], num)] = net
    for pg in PAGES:
        for a, b in segs_by_page[pg.key]:
            join((pg.key, a), (pg.key, b))
        for pt, pins in pg.pins.items():
            for pin in pins:
                join(("pin",) + pin, (pg.key, pt))
        for kind, net, pt in pg.labels:
            join(("net", net) if kind == "g" else ("net", pg.key, net), (pg.key, pt))
    groups = collections.defaultdict(set)
    for pin, net in want.items():
        groups[find_(("pin",) + pin)].add(net)
    errs = [f"short between {sorted(nets)}" for nets in groups.values() if len(nets) > 1]
    if missing:
        errs.append(f"{len(missing)} parts are not drawn on any page: " + " ".join(missing[:12]))
    comps = collections.defaultdict(set)
    for pin, net in want.items():
        comps[net].add(find_(("pin",) + pin))
    for net, c in sorted(comps.items()):
        if len(c) > 1:
            parts = collections.defaultdict(list)
            for pin, n in want.items():
                if n == net:
                    parts[find_(("pin",) + pin)].append(f"{pin[0]}.{pin[1]}")
            errs.append(f"net {net} is in {len(c)} pieces: " + " | ".join(",".join(sorted(v)) for v in parts.values()))
    netof = {find_(("pin",) + pin): net for pin, net in want.items()}
    for pg in PAGES:
        for kind, net, pt in pg.labels:
            got = netof.get(find_((pg.key, pt)))
            if got != net:
                errs.append(f"{pg.key}: label {net} at {pt} sits on net {got}")
    return errs


# ====================================================================== colours and common page furniture
BLUE = (0, 70, 160, 1)
GREY = (90, 90, 90, 1)
RED = (170, 30, 30, 1)
PAPER = (255, 250, 225, 1)


def new_page(key, name, fname, title, comment, heading):
    g = Page(key, name, fname, title, comment)
    g.text(10, 9.5, heading, size=2.6, bold=True, color=BLUE)
    return g


def note(g, x, y, s, size=1.4):
    g.text(x, y, s, size=size, color=GREY)


def head(g, x, y, s):
    g.text(x, y, s, size=1.8, bold=True, color=BLUE)


# ====================================================================== page: power
def page_power():
    g = new_page("guc", "Güç", "guc.kicad_sch", "Güç girişi, DC bara ve beslemeler",
                 "40 V giriş -> ideal diyot -> bara -> 12 V (kapı sürücüleri) -> 3,3 V (işlemci); sigorta kartın dışındadır",
                 "GÜÇ GİRİŞİ, DC BARA VE BESLEMELER")
    P, W = g.part, g.wire

    # ---- A: 40 V input, reverse-polarity protection and DC bus
    head(g, 10, 16, "A · 40 V giriş, ters besleme koruması ve DC bara (VBUS)")
    yr, yg, yp = 28, 58, 54            # + rail, GND rail, floating ground of the ideal-diode controller
    j1 = P("J1", 22, yr + 2, 180, refat=(0, -5.2, "c"), valat=(0, 3.4, "c"))
    g.label("VIN", (28, yr))
    g.flag((33, yr))
    W(j1["1"], (30, yr + 2), (30, yg), (220, yg))
    # ideal diode: fuse -> Q7 (source up, drain down) -> bus; U7 senses source and drain and drives the gate
    q7 = P("Q7", 96, 36, mirror="x", refat=(4.4, -1, "l"), valat=(4.4, 1, "l"))
    W(j1["2"], (98, yr), q7["S"])
    c80 = P("C80", 50, yr + 6, lab="l"); W((50, yr), c80.a); g.gnd(c80.b)
    u7 = P("U7", 80, 44, refat=(-4.2, -7.4, "l"), valat=(-4.2, -9.4, "l"))
    W(u7["GATE"], q7["G"])
    W(u7["IN"], (70, 42), (70, yr))
    W(q7["D"], (98, 44))
    W(u7["OUT"], (98, 42), (104, 42), (104, yr), (220, yr))
    r70 = P("R70", 93, 44, 270, lab="b")
    W(u7["VS"], r70.b); W(r70.a, (98, 44))
    c79 = P("C79", 88, 50, lab="r")
    W((88, 44), c79.a); W(c79.b, (88, yp))
    W(u7["GND"], (80, yp))
    W(u7["OFF"], (72, 46), (72, yp))
    d15 = P("D15", 60, 41, 270)
    W((60, yr), d15["K"]); W(d15["A"], (60, yp))
    d16 = P("D16", 50, yp, lab="t")
    W(d16["A"], (88, yp)); W(d16["K"], (44, yp), (44, yg))
    g.label("RP_GND", (62, yp))
    d1 = P("D1", 108, 43, 270)
    W((108, yr), d1["K"]); W(d1["A"], (108, yg))
    d17 = P("D17", 121, 43, 270)
    W((121, yr), d17["K"]); W(d17["A"], (121, yg))
    for i, x in enumerate((133, 147, 161, 175)):
        c = P(f"C{i+1}", x, 43)
        W((x, yr), c.a); W(c.b, (x, yg))
    r1 = P("R1", 190, 38)
    r2 = P("R2", 190, 48)
    c5 = P("C5", 198, 48)
    W((190, yr), r1.a); W(r1.b, r2.a); W(r2.b, (190, yg))
    W((190, 43), (198, 43), c5.a); W(c5.b, (198, yg))
    W((198, 43), (206, 43))
    g.glabel("BUS_SENSE", (206, 43), 0, "output")
    g.flag((212, yr))
    g.pwr("VBUS", (220, yr))
    g.flag((212, yg))
    g.gnd((220, yg))
    note(g, 15, yr + 7.5, "+40 V DC\n(üst uç +)")
    note(g, 14, 19.4, "KARTTA SİGORTA YOKTUR: besleme hattına\n20 A, en az 60 V DC anmalı sigorta konmalıdır")
    note(g, 52, 19.5, "İdeal diyot (ters besleme koruması): doğru bağlantıda Q7\n"
                      "1,5 mΩ'luk bir iletkendir. + ve - ters bağlanırsa U7 kapıyı\n"
                      "sürmez, Q7 keser ve kart enerjilenmez. D15/D16 U7'yi korur.")
    note(g, 104, yg + 3, "D1 (TVS): gerilim sıçramalarını kırpar.\nD17: ters beslemede barayı -0,3 V'ta tutar.")
    note(g, 148, yg + 3, "Bara kondansatörleri 4 x 1000 µF:\nmotorun darbeli akımını karşılar")
    note(g, 185, yg + 3, "Bara gerilimi ölçümü (39k / 2k0):\n40 V -> 1,95 V   (3,3 V = 67,6 V)")

    # ---- B: 12 V buck
    head(g, 10, 67, "B · 12 V besleme (LM5017 anahtarlamalı düşürücü, kapı sürücüleri için)")
    yv, ys = 80, 90
    u2 = P("U2", 82, 92, refat=(-6, -7.2, "l"), valat=(1.6, 9.4, "l"))
    g.pwr("VBUS", (24, yv))
    W((24, yv), (72, yv), (72, u2["VIN"][1]), u2["VIN"])
    c6 = P("C6", 31, 87, lab="l"); W((31, yv), c6.a); g.gnd(c6.b)
    c7 = P("C7", 45, 87, lab="l"); W((45, yv), c7.a); g.gnd(c7.b)
    r4 = P("R4", 57, 87, lab="l"); r5 = P("R5", 57, 99, lab="l")
    W((57, yv), r4.a); W(r4.b, r5.a); g.gnd(r5.b)
    W((57, 94), u2["ULVO"])
    r6 = P("R6", 64, 85)
    W((64, yv), r6.a); W(r6.b, (64, 90), u2["RON"])
    c9 = P("C9", 99, 82, 90)
    W(u2["BST"], (94, 88), (94, 82), c9.a); W(c9.b, (102, 82), (102, ys))
    l1 = P("L1", 118, ys, 90, lab="t")
    W(u2["SW"], l1.a)
    g.label("BK_SW", (103, ys))
    r7 = P("R7", 115, 98, 90, lab="t")
    c10 = P("C10", 127, 98, 90, lab="t")
    c11 = P("C11", 121, 103)
    W((110, ys), (110, 98), r7.a); W(r7.b, c10.a); W(c10.b, (132, 98), (132, ys))
    W((121, 98), c11.a)
    W(u2["FB"], (106, 94), (106, 106), (142, 106))
    r8 = P("R8", 142, 96); r9 = P("R9", 142, 111)
    W((142, ys), r8.a); W(r8.b, r9.a); g.gnd(r9.b)
    c8 = P("C8", 96, 103)
    W(u2["VCC"], (96, 98), c8.a); g.gnd(c8.b)
    W(u2["RTN"], u2["RTNPAD"]); g.gnd(u2["RTNPAD"])
    W(l1.b, (186, ys))
    c12 = P("C12", 154, 97); W((154, ys), c12.a); g.gnd(c12.b)
    c13 = P("C13", 166, 97); W((166, ys), c13.a); g.gnd(c13.b)
    g.pwr("+12V", (179, ys))
    g.flag((186, ys))
    note(g, 10, 106, "R4/R5: giriş ~20 V'un altındayken\nregülatör çalışmaz (UVLO).\nR6: anahtarlama frekansı ~230 kHz.")
    note(g, 108, 109.5, "R7/C10/C11: kararlılık için\ndalgalanma enjeksiyonu")
    note(g, 147, 107, "R8/R9 çıkış gerilimini belirler:\n1,225 V x (1 + 8k87/1k) = 12,1 V")

    # ---- C: 3.3 V LDO
    head(g, 10, 122, "C · 3,3 V besleme (LDO, işlemci ve ölçüm devreleri için)")
    y3 = 134
    g.pwr("+12V", (22, y3))
    u3 = P("U3", 50, y3, refat=(-4, -6.4, "l"), valat=(-4, -4.6, "l"))
    W((22, y3), u3["VI"]); g.gnd(u3["GND"])
    c14 = P("C14", 32, 141); W((32, y3), c14.a); g.gnd(c14.b)
    W(u3["VO"], (102, y3))
    c15 = P("C15", 64, 141); W((64, y3), c15.a); g.gnd(c15.b)
    c16 = P("C16", 76, 141); W((76, y3), c16.a); g.gnd(c16.b)
    g.pwr("+3V3", (88, y3))
    r3 = P("R3", 102, 139); d2 = P("D2", 102, 147, 90)
    W((102, y3), r3.a); W(r3.b, d2["A"]); g.gnd(d2["K"])
    note(g, 110, 144, "Yeşil LED: 3,3 V var")
    return g


# ====================================================================== page: MCU
def page_mcu():
    g = new_page("islemci", "İşlemci", "islemci.kicad_sch", "İşlemci (STM32G431RBT6)",
                 "PWM üretir, akım / gerilim / BEMF ölçer, kumanda girişlerini okur",
                 "İŞLEMCİ  ·  STM32G431RBT6")
    P, W = g.part, g.wire
    u = P("U1", 112, 78, refat=(-12, -37.2, "l"), valat=(4.5, 37.5, "l"))

    # ---- signals that continue on other pages
    right = [("PA0", "BUS_SENSE", "input"), ("PA1", "OPU_P", "input"), ("PA2", "OPU_OUT", "output"),
             ("PA3", "OPU_N", "bidirectional"), ("PA4", "BEMF_U", "input"), ("PA5", "OPV_N", "bidirectional"),
             ("PA6", "OPV_OUT", "output"), ("PA7", "OPV_P", "input"), ("PA8", "PWM_UH", "output"),
             ("PA9", "PWM_VH", "output"), ("PA10", "PWM_WH", "output"), ("PA12", "PWM_VL", "output"),
             ("PB0", "OPW_P", "input"), ("PB1", "OPW_OUT", "output"), ("PB2", "OPW_N", "bidirectional"),
             ("PB5", "BEMF_DIV", "output"), ("PB7", "BRAKE", "output"), ("PB11", "BEMF_W", "input"), ("PB12", "POT_ADC", "input"),
             ("PB14", "NTC_ADC", "input"), ("PB15", "PWM_WL", "output")]
    for pin, net, shape in right:
        x, y = u[pin]
        W((x, y), (x + 4, y)); g.glabel(net, (x + 4, y), 0, shape)
    for pin, net, shape in [("PC4", "BEMF_V", "input"), ("PC10", "START", "input"), ("PC11", "DIR", "input"),
                            ("PC13", "PWM_UL", "output")]:
        x, y = u[pin]
        W((x, y), (x - 4, y)); g.glabel(net, (x - 4, y), 180, shape)

    # ---- supply and decoupling
    head(g, 30, 16.5, "Besleme süzme kondansatörleri (her VDD bacağının yanında)")
    yt = 24
    g.pwr("+3V3", (36, yt))
    fb = P("FB1", 130, yt, 90)
    W((36, yt), fb.a)
    for i, x in enumerate((44, 56, 68, 80, 92)):
        c = P(f"C{17+i}", x, 29); W((x, yt), c.a); g.gnd(c.b)
    W((112, yt), (112, 36)); W((108, 36), (116, 36))
    for x in (108, 110, 112, 114, 116):
        W((x, 36), (x, 40))
    W(fb.b, (164, yt))
    for ref, x in (("C22", 142), ("C23", 153)):
        c = P(ref, x, 29); W((x, yt), c.a); g.gnd(c.b)
    g.flag((159, yt))
    g.pwr("+3.3VA", (164, yt))
    note(g, 124, 18.2, "Analog besleme süzgeci")
    W(u["VDDA"], (118, 35)); g.power("+3.3VA", (118, 35))
    W(u["VREF+"], (94, 44)); g.pwr("+3.3VA", (94, 44))
    W(u["VSS"], (112, 116)); g.gnd((112, 116))
    W(u["VSSA"], (114, 116), (112, 116))

    # ---- reset, crystal, status LED
    c26 = P("C26", 20, 53, lab="l")
    W(u["PG10"], (20, 48), c26.a); g.gnd(c26.b)
    g.label("NRST", (84, 48))
    y1 = P("Y1", 40, 60, refat=(10, -3.0, "l"), valat=(10, -1.2, "l"))
    c24 = P("C24", 32, 65); c25 = P("C25", 48, 65)
    W(u["PF0"], (32, 52), (32, 60), y1["1"]); W((32, 60), c24.a)
    W(u["PF1"], (48, 54), (48, 60), y1["3"]); W((48, 60), c25.a)
    W(c24.b, (32, 70)); W(c25.b, (48, 70)); W(y1["4"], (40, 70))
    W(y1["2"], (26, 56), (26, 70), (48, 70)); g.gnd((40, 70))
    note(g, 12, 60.5, "8 MHz\nkristal")
    r11 = P("R11", 78, 74, 270, lab="b"); d3 = P("D3", 68, 74)
    W(u["PC6"], r11.a); W(r11.b, d3["A"]); W(d3["K"], (62, 74)); g.gnd((62, 74))
    note(g, 46, 76.5, "DURUM LED'i")

    # ---- SWD, UART, BOOT0, fault LED
    W(u["PA13"], (152, 70)); g.label("SWDIO", (145.5, 70))
    W(u["PA14"], (152, 72)); g.label("SWCLK", (145.5, 72))
    j6 = P("J6", 192, 50, refat=(0, -7.6, "c"), valat=(0, 7.8, "c"))
    W(j6["1"], (176, 46)); g.pwr("+3V3", (176, 46))
    W(j6["3"], (176, 50)); g.gnd((176, 50), 6)
    for pin, net in (("2", "SWCLK"), ("4", "SWDIO"), ("5", "NRST")):
        x, y = j6[pin]
        W((x, y), (x - 8, y)); g.label(net, (x - 7.5, y))
    g.box(168, 37, 200, 60)
    note(g, 169, 34.6, "Programlama / hata ayıklama (ST-Link)")
    j5 = P("J5", 192, 84, refat=(0, -5, "c"), valat=(0, 7.2, "c"))
    W(u["PB3"], j5["2"]); W(u["PB4"], j5["3"])
    W(j5["1"], (184, 82)); g.pwr("+3V3", (184, 82))
    W(j5["4"], (184, 88)); g.gnd((184, 88))
    note(g, 198, 83, "Seri port\n(3,3 V)")
    r10 = P("R10", 203, 94, 90, lab="t")
    W(u["PB8"], r10.a); W(r10.b, (208, 94)); g.gnd((208, 94))
    note(g, 188, 99.5, "BOOT0 = 0: normal açılış")
    r12 = P("R12", 159, 98, 90); d4 = P("D4", 168, 98, 180)
    W(u["PB10"], r12.a); W(r12.b, d4["A"]); W(d4["K"], (175, 98)); g.gnd((175, 98))
    note(g, 178, 100.5, "HATA LED'i")

    # ---- explanation
    head(g, 10, 104, "Bacakların görevleri")
    rows = [("PWM_UH / VH / WH", "üst MOSFET'lerin sürme sinyali (TIM1)"),
            ("PWM_UL / VL / WL", "alt MOSFET'lerin sürme sinyali"),
            ("OPx_P / N / OUT", "faz akımı ölçümü: işlemcinin içindeki 3 op-amp"),
            ("BEMF_U / V / W", "faz gerilimleri: sensörsüz konum algılama"),
            ("BEMF_DIV", "BEMF bölücüsünü açar / kapatır"),
            ("BUS_SENSE", "bara (40 V) gerilimi ölçümü"),
            ("POT_ADC", "hız potansiyometresi"),
            ("START, DIR", "çalıştır / durdur ve yön girişleri"),
            ("NTC_ADC", "MOSFET bölgesinin sıcaklığı"),
            ("SWDIO, SWCLK, NRST", "programlama bağlantısı (J6)")]
    note(g, 10, 108, "\n".join(a for a, _ in rows))
    note(g, 34, 108, "\n".join(b for _, b in rows))
    note(g, 10, 130, "Bacak ataması ST B-G431B-ESC1 kartı ile aynıdır (ST Motor Control SDK ile uyumlu).\n"
                     "Çarpı işaretli bacaklar kullanılmıyor.")
    return g


# ====================================================================== pages: one motor phase each
def page_phase(k):
    ph = "UVW"[k]
    g = new_page("faz_" + ph.lower(), "Faz " + ph, f"faz_{ph.lower()}.kicad_sch", f"Faz {ph}: kapı sürücü, yarım köprü, ölçümler",
                 "PWM -> sürücü -> yarım köprü -> motor ucu;  akım ve BEMF ölçümü",
                 f"FAZ {ph}  ·  KAPI SÜRÜCÜ, YARIM KÖPRÜ VE ÖLÇÜMLER")
    P, W = g.part, g.wire
    r = lambda n: f"R{30 + 10 * k + n}"          # R30.. / R40.. / R50..
    c = lambda n: f"C{40 + 10 * k + n}"
    s = lambda n: f"R{13 + 4 * k + n}"           # current-sense network
    hi, lo = f"PWM_{ph}H", f"PWM_{ph}L"

    # ---- gate driver
    head(g, 24, 20.5, "A · Kapı sürücü")
    u4 = P(f"U{4+k}", 70, 46, refat=(-4, -11.2, "l"), valat=(-4, 11.2, "l"))
    W((30, 48), u4["HI"]); g.glabel(hi, (30, 48), 180, "input")
    W(u4["LI"], (54, 50), (54, 60), (30, 60)); g.glabel(lo, (30, 60), 180, "input")
    r35 = P(r(5), 36, 53); W((36, 48), r35.a); g.gnd(r35.b, 0)
    r36 = P(r(6), 46, 65); W((46, 60), r36.a); g.gnd(r36.b)
    W(u4["VSS"], (58, 52)); g.gnd((58, 52))
    yt = 30
    c41 = P(c(1), 36, 35, lab="l"); W((36, yt), c41.a); g.gnd(c41.b, 0)
    c42 = P(c(2), 44, 35); W((44, yt), c42.a); g.gnd(c42.b, 0)
    r30 = P(r(0), 66, yt, 90)
    W((36, yt), r30.a); g.pwr("+12V", (52, yt))
    W(u4["VDD"], (58, 40), (58, yt))
    d5 = P(f"D{5+k}", 77, yt, 180)
    W(r30.b, d5["A"])
    c40 = P(c(0), 88, 43)
    W(d5["K"], (88, yt), c40.a); W(u4["HB"], (88, 40))
    g.label(f"BST_{ph}", (81, yt))
    W(c40.b, (88, 50))
    note(g, 60, 21.6, "Bootstrap: üst MOSFET'in kapısı için\nfaz geriliminin 12 V üstünü üretir")

    # ---- half bridge
    head(g, 104, 20.5, "B · Yarım köprü")
    q1 = P(f"Q{2*k+1}", 116, 48, refat=(4, -1, "l"), valat=(4, 1, "l"))
    q2 = P(f"Q{2*k+2}", 116, 72, refat=(4, -1, "l"), valat=(4, 1, "l"))
    r31 = P(r(1), 99, 48, 90, lab="t"); r33 = P(r(3), 99, 72, 90, lab="t")
    W(u4["HO"], r31.a); W(r31.b, q1["G"]); g.label(f"GH{ph}", (90, 48))
    W(u4["LO"], (80, 52), (80, 72), r33.a); W(r33.b, q2["G"]); g.label(f"GL{ph}", (82, 72))
    r32 = P(r(2), 108, 53, lab="l"); r34 = P(r(4), 108, 77, lab="l")
    yp = 60
    W((108, 48), r32.a); W(r32.b, (108, yp))
    W((108, 72), r34.a); W(r34.b, (108, 84), (118, 84))
    W(u4["HS"], (92, 50), (92, yp), (210, yp))
    W(q1["S"], (118, yp), q2["D"])
    W(q1["D"], (118, yt), (144, yt)); g.pwr("VBUS", (118, yt))
    c43 = P(c(3), 131, 35); W((131, yt), c43.a); g.gnd(c43.b, 0)
    c44 = P(c(4), 144, 35); W((144, yt), c44.a); g.gnd(c44.b, 0)
    g.label(f"PH_{ph}", (122, yp))
    j2 = P(f"J{2+k}", 214, yp, refat=(0, -3.4, "c"), valat=(0, 6.0, "c"))
    W(j2["1"], j2["2"])
    note(g, 128, 44, "Üst MOSFET: faz ucunu\n+40 V'a bağlar")
    note(g, 128, 68, "Alt MOSFET: faz ucunu\nşönt üzerinden GND'ye bağlar")
    # RC snubber, pads only
    r39 = P(r(9), 159, 66, lab="l"); c45 = P(c(5), 159, 75, lab="l")
    W((159, yp), r39.a); W(r39.b, c45.a); g.gnd(c45.b, 0)
    g.label(f"SNB_{ph}", (159, 70), 0)
    note(g, 161.5, 62.4, "Snubber:\nTAKILMAZ\n(boş yer)", 1.1)

    # ---- shunt and current-sense network
    head(g, 122, 87.5, "C · Faz akımı ölçümü")
    r37 = P(r(7), 118, 101, lab="l")
    W(q2["S"], r37.a)
    ypp, yn = 96, 112
    nt1 = P(f"NT{2*k+1}", 127, ypp, lab="b"); nt2 = P(f"NT{2*k+2}", 127, yn, lab="b")
    W((118, ypp), nt1.a); g.label(f"SH_{ph}", (119, ypp))
    W(r37.b, (118, yn), nt2.a)
    W((118, 106), (112, 106)); g.gnd((112, 106))
    # the 1 k input resistor is split in two (2 x 499 ohm) with a low-leakage clamp diode in the middle
    r13 = P(s(0), 139, ypp, 90, lab="b"); r15 = P(s(2), 139, yn, 90, lab="b")
    r25 = P(f"R{25+k}", 153, ypp, 90, lab="b")
    W(nt1.b, r13.a); W(nt2.b, r15.a)
    g.label(f"IS{ph}_P", (130, ypp)); g.label(f"IS{ph}_N", (130, yn))
    W(r13.b, r25.a)
    d18 = P(f"D{18+k}", 146, 102, 180, refat=(0, 3.0, "c"), valat=(0, 4.8, "c"))
    W(d18["3"], (146, ypp))
    W(d18["1"], (d18["1"][0], 104)); g.gnd((d18["1"][0], 104), 0)
    W(d18["2"], (d18["2"][0], 104)); g.gnd((d18["2"][0], 104), 0)
    W(r25.b, (174, ypp)); g.glabel(f"OP{ph}_P", (174, ypp), 0, "output")
    W(r15.b, (174, yn)); g.glabel(f"OP{ph}_N", (174, yn), 0, "bidirectional")
    r14 = P(s(1), 160, 89); W(r14.b, (160, ypp)); g.pwr("+3.3VA", r14.a, 1)
    c27 = P(f"C{27+4*k}", 167, 101); W((167, ypp), c27.a); g.gnd(c27.b, 0)
    r16 = P(s(3), 160, 120, 270, lab="t"); c28 = P(f"C{28+4*k}", 160, 126, 270, lab="b")
    W((152, yn), (152, 120), r16.b); W((154, 120), (154, 126), c28.b)
    W(c28.a, (166, 126), (166, 120)); W(r16.a, (174, 120)); g.glabel(f"OP{ph}_OUT", (174, 120), 0, "input")
    # the amplifier itself is inside the processor: drawn here (graphics only) so that the stage can be read as a whole
    pin = {"U": ("PA1", "PA3", "PA2", "ADC1_IN3"), "V": ("PA7", "PA5", "PA6", "ADC2_IN3"), "W": ("PB0", "PB2", "PB1", "ADC1_IN12")}[ph]
    comp = ("COMP1", "COMP2", "COMP4")[k]
    g.box(172, 89.5, 222, 129.5)
    g.text(173.5, 91.2, f"İşlemcinin içinde (U1): OPAMP{k+1}", size=1.3, bold=True, color=BLUE)
    g.line((193, 93), (193, 115), (205, 104), (193, 93), width=0.3, color=BLUE)
    g.line((190, ypp), (193, ypp), color=BLUE); g.line((190, yn), (193, yn), color=BLUE)
    g.text(194, ypp, "+", size=1.9, bold=True, just=("left",), color=BLUE)
    g.text(194, yn, "–", size=1.9, bold=True, just=("left",), color=BLUE)
    g.line((205, 104), (209, 104), (209, 120), (190, 120), color=BLUE)
    g.arrow((209, 104), (213, 104), color=BLUE, width=0.25)
    g.text(213.6, 104, pin[3], size=1.25, bold=True, just=("left",), color=BLUE)
    note(g, 213.6, 105.6, "(ADC)", 1.1)
    note(g, 190.2, ypp - 2.6, pin[0], 1.0); note(g, 190.2, yn - 2.6, pin[1], 1.0); note(g, 190.2, 117.4, pin[2], 1.0)
    note(g, 173.5, 122.2, f"(+) bacağı aynı zamanda {comp} girişidir: akım\neşiği aşılınca PWM donanımca kesilir\n(aşırı akım koruması)", 1.2)
    note(g, 122, 116.5, "Kelvin bağlantı: iki ölçüm ucu\nşönt pedlerinin iç kenarından\nalınır, kartta yan yana gider")
    note(g, 121, 100.6, f"D{18+k} + 2 x 499 Ω: şönt\nkoparsa (+) girişini\n±1,25 V'ta tutar\n(işlemci korunur)", 1.1)
    head(g, 84, 131.6, "Akım ölçümü hesabı")
    note(g, 84, 135.4, "Op-amp çıkışı = 1,647 V + 40,2 mV/A × I\n"
                       "(I > 0: akım alt MOSFET'ten şönt üzerinden GND'ye akarken)\n"
                       "Kazanç = 40k2/(998+40k2) × (1 + 19k6/1k) = 20,1\n"
                       "Ölçek = 2 mΩ × 20,1 = 40,2 mV/A\n"
                       "Sıfır = 3,3 V × 998/(998+40k2) × 20,6 = 1,647 V\n"
                       "Aralık = ±38,6 A (çıkış 0,1 … 3,2 V arasında doğrusal)\n"
                       f"{s(1)}: sıfır akımı aralığın ortasına taşır -> iki yönlü ölçüm\n"
                       f"C{27+4*k}, C{28+4*k}: ≈350 kHz süzgeç. Ölçüm alt MOSFET iletimdeyken alınır.", 1.25)

    # ---- back-EMF divider
    head(g, 152, 43, "D · Faz gerilimi (BEMF) ölçümü")
    note(g, 152, 47, "39k / 2k2 bölücü: 40 V -> 2,1 V\nBAT54S diyotlar girişi 0 ... 3,3 V aralığında tutar")
    r38 = P(r(8), 170, 67); r60 = P(f"R{60+k}", 170, 79)
    W((170, yp), r38.a); W(r38.b, r60.a)
    yb = 74
    c70 = P(f"C{70+k}", 181, 79); W((181, yb), c70.a); g.gnd(c70.b, 0)
    d8 = P(f"D{8+k}", 196, 68, refat=(0, -5.4, "c"), valat=(0, -3.6, "c"))
    W(d8["COM"], (196, yb)); W(d8["A"], (188, 68)); g.gnd((188, 68))
    W(d8["K"], (204, 68)); g.pwr("+3V3", (204, 68))
    W((170, yb), (206, yb)); g.glabel(f"BEMF_{ph}", (206, yb), 0, "output")
    W(r60.b, (170, 86), (186, 86)); g.glabel("BEMF_DIV", (186, 86), 0, "input")

    # ---- explanation
    head(g, 10, 92, "Nasıl çalışır?")
    note(g, 10, 96,
         f"1. İşlemci {hi} ve {lo} sinyallerini üretir (3,3 V).\n"
         f"   Sürücü entegresi bunları MOSFET kapıları için 12 V'a çevirir.\n"
         "   Girişlerdeki 10k dirençler, işlemci resetteyken\n"
         "   köprünün kapalı kalmasını sağlar.\n\n"
         "2. Üst MOSFET iletimdeyken faz ucu +40 V olur,\n"
         "   alt MOSFET iletimdeyken GND olur. İkisi aynı anda\n"
         "   iletime sokulmaz (yazılım ölü zaman ekler).\n\n"
         "3. Alt MOSFET'in altındaki 2 mΩ şönt direnç üzerindeki\n"
         "   gerilim faz akımını verir (C bölümü).\n\n"
         "4. Faz gerilimi bölünerek işlemciye verilir (D bölümü);\n"
         "   yazılım buradan rotorun konumunu bulur (sensörsüz)."
         + ("" if k == 0 else "\n\nBu sayfa Faz U sayfası ile aynı devredir."))
    return g


# ====================================================================== page: control inputs
def page_control():
    g = new_page("kumanda", "Kumanda", "kumanda.kicad_sch", "Kumanda girişleri, sıcaklık ölçümü ve fren devresi",
                 "Hız potansiyometresi, START / YÖN girişleri, buton, kart sıcaklığı (NTC), fren devresi",
                 "KUMANDA GİRİŞLERİ, SICAKLIK ÖLÇÜMÜ VE FREN DEVRESİ")
    P, W = g.part, g.wire

    # ---- speed pot
    head(g, 20, 22, "A · Hız ayarı (10k potansiyometre)")
    j7 = P("J7", 36, 40, mirror="y", refat=(0, -5, "c"), valat=(0, 5.2, "c"))
    r69 = P("R69", 54, 32, 90)
    d13 = P("D13", 66, 32)
    W(j7["1"], (44, 38), (44, 32), r69.a); W(r69.b, d13["K"])
    W(d13["A"], (74, 32)); g.pwr("+3V3", (74, 32), 3)
    W(j7["3"], (46, 42)); g.gnd((46, 42), 4)
    r64 = P("R64", 64, 40, 90)
    W(j7["2"], r64.a)
    c74 = P("C74", 76, 45)
    d14 = P("D14", 92, 34, refat=(0, -5.4, "c"), valat=(0, -3.6, "c"))
    W(r64.b, (108, 40)); W((76, 40), c74.a); g.gnd(c74.b)
    W(d14["COM"], (92, 40)); W(d14["A"], (84, 34)); g.gnd((84, 34))
    W(d14["K"], (100, 34)); g.pwr("+3V3", (100, 34))
    g.glabel("POT_ADC", (108, 40), 0, "output")
    note(g, 20, 48.5, "1: pot üst ucu  (yaklaşık 3,0 V)\n2: orta uç     (0 ... 3,0 V)\n3: GND          (pot alt ucu)")
    note(g, 112, 24, "D13 + R69: pot beslemesi. Klemens GND'ye kısa\ndevre edilse de, yanlışlıkla +24 V verilse de\nkart zarar görmez.\nR64 + C74: gürültü süzgeci.\nD14: ADC girişini 0 ... 3,3 V aralığında tutar.")

    # ---- start / direction
    head(g, 20, 64, "B · Çalıştır / durdur ve yön girişleri")
    j8 = P("J8", 36, 80, mirror="y", refat=(0, -5, "c"), valat=(0, 7.6, "c"))
    W(j8["1"], (44, 78), (44, 72), (50, 72)); g.gnd((50, 72), 1)
    W(j8["4"], (44, 84)); g.gnd((44, 84), 4)
    for k, (sig, y, pin) in enumerate((("START", 80, "2"), ("DIR", 110, "3"))):
        cin = P(f"C{77+k}", 56, y + 5)
        dd = P(f"D{11+k}", 66, y)
        rp = P(f"R{65+2*k}", 76, y - 7, lab="l"); g.pwr("+3V3", rp.a, 1)
        rs = P(f"R{66+2*k}", 96, y, 90)
        cf = P(f"C{75+k}", 108, y + 5)
        if k == 0:
            W(j8[pin], dd["K"])
            sw = P("SW1", 86, 88, 270, refat=(3.4, -1, "l"), valat=(3.4, 1, "l"))
            W((86, 80), sw["1"]); g.gnd(sw["2"], 1)
        else:
            W(j8[pin], (48, 82), (48, y), dd["K"])
        W((56, y), cin.a); g.gnd(cin.b)
        W(dd["A"], rs.a); W(rp.b, (76, y))
        W(rs.b, (120, y)); W((108, y), cf.a); g.gnd(cf.b)
        g.glabel(sig, (120, y), 0, "output")
    note(g, 14, 90, "1: GND\n2: START (GND'ye\n    bağlanınca aktif)\n3: YÖN\n4: GND")
    note(g, 56, 124, "Anahtar / kuru kontak girişi GND'ye bağlayınca giriş aktif olur (R65, R67: +3,3 V'a çekme).\n"
                     "D11, D12: klemense yanlışlıkla +24 V verilirse akımı keser; girişler +30 V'a kadar zarar görmez.\n"
                     "C77, C78: klemens ucunda statik elektrik (ESD) ve parazit süzme.   R66+C75, R68+C76: 1 ms süzgeç.\n"
                     "SW1: kart üstündeki START butonu.")

    # ---- brake chopper (drawn on this page for space; it hangs on the DC bus of page 2)
    head(g, 156, 22, "D · Fren devresi")
    note(g, 156, 24.6, "Motor frenlerken bara gerilimi yükselir. 50 V'u geçince işlemcinin\n"
                       "karşılaştırıcısı (COMP3, çıkışı PB7) Q8'i açar; enerji R80 ve R81'de\n"
                       "ısıya döner. İşlemci resetteyken R84 freni kapalı tutar.")
    u8 = P("U8", 176, 48, refat=(0, -9.9, "c"), valat=(-4, 11.2, "l"))
    q8 = P("Q8", 200, 60, refat=(4, -1, "l"), valat=(4, 1, "l"))
    c81 = P("C81", 156, 41, lab="l"); c82 = P("C82", 163, 41)
    W((156, 36), (182, 36)); W((156, 36), c81.a); g.gnd(c81.b); W((163, 36), c82.a); g.gnd(c82.b)
    W(u8["VDD"], (170, 36)); W(u8["HB"], (182, 36)); g.pwr("+12V", (176, 36))
    W(u8["HI"], (166, 50)); g.gnd((166, 50), 1)
    W(u8["LI"], (168, 52), (168, 60), (158, 60)); g.glabel("BRAKE", (158, 60), 180, "input")
    r84 = P("R84", 163, 65); W((163, 60), r84.a); g.gnd(r84.b)
    g.gnd(u8["VSS"])
    W(u8["HS"], (188, 52)); g.gnd((188, 52), 1)
    r82 = P("R82", 190, 60, 90, lab="t")
    W(u8["LO"], (184, 54), (184, 60), r82.a); W(r82.b, q8["G"])
    r83 = P("R83", 194, 65); W((194, 60), r83.a); g.gnd(r83.b)
    r80 = P("R80", 199, 45, 180); r81 = P("R81", 207, 45, 180); d21 = P("D21", 215, 45, 270)     # pin 1 of both is the switched end
    W((199, 38), (215, 38)); W((199, 38), r80.b); W((207, 38), r81.b); W((215, 38), d21["K"]); g.pwr("VBUS", (211, 38))
    W(r80.a, (199, 52)); W(r81.a, (207, 52)); W(d21["A"], (215, 52)); W((199, 52), (215, 52))
    W((202, 52), q8["D"]); g.label("BRK_SW", (208, 52))
    g.gnd(q8["S"])
    note(g, 166, 73.2, "R80, R81: 7 W tel sargılı direnç, yatay takılır (gövde karttan 4 mm yüksekte)")

    # ---- heatsink temperature
    head(g, 158, 78, "C · Sıcaklık ölçümü (NTC)")
    th = P("TH1", 174, 95); g.pwr("+3V3", th.a, 1)
    r63 = P("R63", 174, 109)
    W(th.b, r63.a); g.gnd(r63.b)
    c73 = P("C73", 186, 109)
    W((174, 102), (186, 102), c73.a); g.gnd(c73.b)
    W((186, 102), (198, 102)); g.glabel("NTC_ADC", (198, 102), 0, "output")
    note(g, 158, 118, "NTC, kart üzerinde MOSFET'lerin yanındadır.\nIsındıkça direnci düşer, NTC_ADC gerilimi yükselir:\n25 °C -> 1,06 V      80 °C -> ~2,4 V\nYazılım aşırı sıcaklıkta motoru durdurur.")
    return g


# ====================================================================== root page: block diagram
def sheet_symbol(root, pg, x, y, w, h, lines):
    root.items.append(S("sheet", S("at", mm(x), mm(y)), S("size", mm(w), mm(h)), S("fields_autoplaced"),
                        stroke(0.3, "solid", BLUE), S("fill", S("color", *PAPER)), S("uuid", pg.uuid),
                        S("property", "Sheetname", pg.name, S("at", mm(x), mm(y - 0.6), 0),
                          font(1.9, bold=True, justify=["left", "bottom"])),
                        S("property", "Sheetfile", pg.fname, S("at", mm(x), mm(y + h + 0.5), 0),
                          font(1.0, justify=["left", "top"])),
                        S("instances", S("project", D.PROJECT, S("path", "/" + ROOT_UUID, S("page", str(pg.number)))))))
    root.text(x + 1.5, y + 1.5, f"Sayfa {pg.number}", size=1.5, bold=True, color=BLUE)
    root.text(x + 1.5, y + 4.6, lines, size=1.3, color=GREY)


def page_root(root, pages):
    guc, mcu, fu, fv, fw, kum = pages
    root.text(10, 9.5, "500 W SENSÖRSÜZ BLDC MOTOR SÜRÜCÜ  ·  GENEL BAKIŞ", size=2.6, bold=True, color=BLUE)
    sheet_symbol(root, guc, 22, 34, 44, 32, "J1: 40 V DC giriş (sigorta kartın dışında), TVS\nters besleme koruması (ideal diyot)\nbara kondansatörleri (VBUS)\n12 V düşürücü (LM5017)\n3,3 V regülatör")
    sheet_symbol(root, kum, 22, 88, 44, 32, "J7: hız potansiyometresi\nJ8: START / YÖN girişleri\nSW1: START butonu\nNTC: MOSFET bölgesi sıcaklığı\nFren devresi (Q8, R80, R81)")
    sheet_symbol(root, mcu, 92, 30, 44, 96, "STM32G431RBT6\n\nPWM üretir,\nakımları ve gerilimleri ölçer,\nkumandayı okur\n\nKristal, reset\nJ6: programlama (SWD)\nJ5: seri port (UART)\nDURUM / HATA LED'leri")
    ys = {"U": 28, "V": 65, "W": 102}
    for pg, ph, j in ((fu, "U", 2), (fv, "V", 3), (fw, "W", 4)):
        y = ys[ph]
        sheet_symbol(root, pg, 166, y, 40, 26, f"LM5109B kapı sürücü\n2 x MOSFET (yarım köprü)\nşönt: faz akımı ölçümü\nBEMF bölücü\nJ{j}: motor {ph} ucu")
        root.arrow((136, y + 6), (166, y + 6), color=BLUE)
        root.text(138, y + 2.6, f"PWM_{ph}H, PWM_{ph}L, BEMF_DIV", size=1.15, color=BLUE)
        root.arrow((166, y + 17), (136, y + 17), color=BLUE)
        root.text(138, y + 11.8, f"akım: OP{ph}_P, OP{ph}_N, OP{ph}_OUT\nfaz gerilimi: BEMF_{ph}", size=1.15, color=BLUE)
        root.arrow((216, y + 8), (206, y + 8), color=RED)
    # power
    root.arrow((10.5, 50), (22, 50), color=RED)
    root.text(10.6, 47.2, "40 V DC", size=1.2, color=RED)
    root.line((44, 34), (44, 20), (216, 20), (216, 110), width=0.4, color=RED)
    root.text(64, 16.4, "VBUS (+40 V bara)  ve  +12 V (kapı sürücü beslemesi)", size=1.3, color=RED)
    root.arrow((66, 44), (92, 44), color=RED)
    root.text(68, 40.8, "+3V3 (işlemci beslemesi)", size=1.15, color=RED)
    root.arrow((66, 56), (92, 56), color=BLUE)
    root.text(68, 52.8, "BUS_SENSE (bara gerilimi)", size=1.15, color=BLUE)
    root.arrow((66, 104), (92, 104), color=BLUE)
    root.text(68, 98.4, "POT_ADC, START, DIR,\nNTC_ADC", size=1.15, color=BLUE)
    root.text(10, 131, "Bu şema nasıl okunur?", size=1.8, bold=True, color=BLUE)
    root.text(10, 135,
              "• Bu sayfa kartın blok şemasıdır; her kutu bir şema sayfasıdır (KiCad'de kutuya çift tıklayınca o sayfa açılır).\n"
              "• Sayfaların içinde parçalar gerçek tellerle bağlıdır. Bir sayfadan diğerine geçen sinyaller bayrak biçimli\n"
              "   etiketlerle gösterilir (ör. PWM_UH): aynı adı taşıyan etiketler birbirine bağlıdır.\n"
              "   Etiketin yanındaki (s. 4) gibi yazı, sinyalin devam ettiği sayfanın numarasıdır.\n"
              "• Besleme simgeleri (VBUS, +12V, +3V3, +3.3VA, GND) bütün sayfalarda ortaktır.\n"
              "• Faz U, Faz V ve Faz W sayfaları aynı devrenin üç kopyasıdır; birini anlamak yeterlidir.\n"
              "• Mavi oklar sinyal, kırmızı oklar güç akışını gösterir.", size=1.4, color=GREY)


BUILDERS = [page_power, page_mcu, lambda: page_phase(0), lambda: page_phase(1), lambda: page_phase(2), page_control]


def build():
    """Draw every page; returns {page key: wire segments}."""
    root = Page("root", "Genel bakış", D.PROJECT + ".kicad_sch", D.TITLE, "Genel bakış: sayfalar ve aralarındaki sinyaller")
    page_root(root, [b() for b in BUILDERS])
    return {pg.key: pg.finish() for pg in PAGES}


def kicad_netlist():
    """(ref, pin) -> net name as KiCad itself computes it from the written schematic"""
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "sch.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, OUT], check=True, stdout=subprocess.DEVNULL)
        root = parse(open(out).read())
    got = {}
    for net in find(first(root, "nets"), "net"):
        name = first(net, "name")[1]
        for nd in find(net, "node"):
            got[(first(nd, "ref")[1], first(nd, "pin")[1])] = name
    return got


def net_names():
    """design net -> the name KiCad gives it; stops if the schematic does not match design.py pin for pin"""
    got = kicad_netlist()
    names, errs = {}, []
    for p in D.PARTS:
        for num, net in resolve_pins(p, symbol_pins(load_symbol(p["sym"]))).items():
            k = got.get((p["ref"], num))
            if k is None:
                errs.append(f"{p['ref']}.{num} ({net}) is not connected in the KiCad netlist")
            elif names.setdefault(net, k) != k:
                errs.append(f"{p['ref']}.{num}: {net} is split ({names[net]} / {k})")
    back = collections.defaultdict(set)
    for net, k in names.items():
        back[k].add(net)
    errs += [f"KiCad net {k} joins {sorted(v)}" for k, v in back.items() if len(v) > 1]
    extra = [k for k in got if not k[0].startswith("#") and (k[0] not in BYREF)]
    errs += [f"unexpected pin {k}" for k in extra]
    if errs:
        raise SystemExit("schematic does not match design.py:\n  " + "\n  ".join(errs))
    return names


def symbol_path(ref):
    """path that links a footprint to its schematic symbol"""
    if not WHERE:
        build()
    return "/" + WHERE[ref].uuid + "/" + uid("sym", ref)


def sheets():
    """[uuid, name] of every sheet, for the project file"""
    if not PAGES:
        build()
    return [[pg.uuid, "" if pg.root else pg.name] for pg in PAGES]


if __name__ == "__main__":
    segs = build()
    errs = check(segs)
    if errs and "--draft" not in sys.argv:
        raise SystemExit("drawing does not match design.py:\n  " + "\n  ".join(errs))
    for e in errs:
        print("  !", e)
    for pg in PAGES:
        pg.write()
    if "--draft" not in sys.argv:
        names = net_names()
        print(f"wrote {len(PAGES)} schematic pages - {len(D.PARTS)} parts, {len(names)} nets, checked against KiCad's netlist")

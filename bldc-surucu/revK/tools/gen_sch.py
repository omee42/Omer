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
POWER = {"GND": "power:GND", "VBUS": "power:VBUS", "AVDD": "power:+3V3"}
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



# ====================================================================== helpers
def hop(g, p, x):
    """horizontal wire from p to x; returns the end point"""
    q = (x, p[1]); g.wire(p, q); return q


def vop(g, p, y):
    q = (p[0], y); g.wire(p, q); return q


# ====================================================================== page: supply input and DC bus
def page_power():
    g = new_page("guc", "Güç", "guc.kicad_sch", "Güç girişi ve DC bara",
                 "40 V giriş -> ideal diyot -> bara (VBUS); sigorta kartın dışındadır",
                 "GÜÇ GİRİŞİ VE DC BARA")
    P, W = g.part, g.wire
    head(g, 10, 16, "40 V giriş, ters besleme koruması ve DC bara (VBUS)")
    yr, yg, yp = 34, 66, 61            # + rail, GND rail, floating ground of the ideal-diode controller
    j1 = P("J1", 22, yr + 2, 180, refat=(0, -5.2, "c"), valat=(0, 3.4, "c"))
    g.label("VIN", (28, yr))
    g.flag((33, yr))
    W(j1["1"], (30, yr + 2), (30, yg), (214, yg))
    q7 = P("Q7", 96, 42, mirror="x", refat=(4.4, -1, "l"), valat=(4.4, 1, "l"))
    W(j1["2"], (98, yr), q7["S"])
    c80 = P("C80", 44, yr + 6, lab="l"); W((44, yr), c80.a); g.gnd(c80.b)
    u7 = P("U7", 80, 50, refat=(-4.2, -7.4, "l"), valat=(-4.2, -9.4, "l"))
    W(u7["GATE"], q7["G"])
    W(u7["IN"], (70, 48), (70, yr))
    W(q7["D"], (98, 50))
    W(u7["OUT"], (98, 48), (104, 48), (104, yr), (214, yr))
    r70 = P("R70", 93, 50, 270, lab="b")
    W(u7["VS"], r70.b); W(r70.a, (98, 50))
    c79 = P("C79", 88, 56, lab="r")
    W((88, 50), c79.a); W(c79.b, (88, yp))
    W(u7["GND"], (80, yp))
    W(u7["OFF"], (72, 52), (72, yp))
    d15 = P("D15", 60, 47, 270)
    W((60, yr), d15["K"]); W(d15["A"], (60, yp))
    d16 = P("D16", 52, yp, lab="t")
    W(d16["A"], (88, yp)); W(d16["K"], (46, yp), (46, yg))
    g.label("RP_GND", (62, yp))
    d1 = P("D1", 112, 50, 270)
    W((112, yr), d1["K"]); W(d1["A"], (112, yg))
    d17 = P("D17", 126, 50, 270)
    W((126, yr), d17["K"]); W(d17["A"], (126, yg))
    for i, x in enumerate((142, 156, 170, 184)):
        c = P(f"C{i+1}", x, 50)
        W((x, yr), c.a); W(c.b, (x, yg))
    tp1 = P("TP1", 198, yr, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))
    tp2 = P("TP2", 198, yg, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))
    tp10 = P("TP10", 206, yg, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))
    g.flag((208, yr))
    g.pwr("VBUS", (214, yr))
    g.flag((210, yg))
    g.gnd((214, yg))
    note(g, 15, yr + 7.5, "+40 V DC\n(üst uç +)")
    note(g, 14, 22, "KARTTA SİGORTA YOKTUR:\nbesleme hattına 20 A, en az 60 V DC\nanmalı sigorta konmalıdır.")
    note(g, 54, 22, "İdeal diyot (ters besleme koruması): doğru bağlantıda Q7\n"
                    "1,5 mΩ'luk bir iletkendir. + ve - ters bağlanırsa U7 kapıyı\n"
                    "sürmez, Q7 keser ve kart enerjilenmez. D15/D16 U7'yi korur.")
    note(g, 106, yg + 4, "D1 (TVS): gerilim sıçramalarını kırpar.\nD17: ters beslemede barayı -0,3 V'ta tutar.")
    note(g, 146, yg + 4, "Bara kondansatörleri 4 x 1000 µF:\nmotorun darbeli akımını karşılar.\nBesleme girişinin hemen yanındadırlar.")
    note(g, 14, 84, "Çalışma gerilimi 36 - 48 V DC (anma 40 V). Denetleyici 60 V'a kadar çalışır; bara 55 V'u\n"
                    "geçerse motoru durdurur (ayar). MOSFET'ler ve bara kondansatörleri 100 V / 63 V'luktur.")
    return g


# ====================================================================== page: controller
def page_controller():
    g = new_page("denetleyici", "Denetleyici", "denetleyici.kicad_sch", "Denetleyici: MCF8329HS (sensörsüz FOC + kapı sürücü)",
                 "Yazılım gerektirmez: ayarlar I2C ile (J5) bir kez yüklenir ve entegrenin belleğinde kalır",
                 "DENETLEYİCİ  ·  MCF8329HS")
    P, W = g.part, g.wire
    u = P("U1", 112, 82, refat=(-12, -29.6, "l"), valat=(-5, -29.6, "l"))
    # ---- left pins: short wire + label
    for pin, net, kind in (("PVDD", "PVDD", "l"), ("VREG", "VREG", "l"), ("GCTRL", "GCTRL", "l"), ("AVDD", "AVDD", "l"),
                           ("DVDD", "DVDD", "l"), ("SPEED/WAKE", "SPEED_WAKE", "input"), ("SPEED_ANA", "SPEED_ANA", "input"),
                           ("DIR", "DIR", "input"), ("BRAKE", "BRAKE", "passive"), ("DRVOFF", "DRVOFF", "input"),
                           ("SDA", "SDA", "bidirectional"), ("SCL", "SCL", "input"), ("FG", "FG", "output"),
                           ("nFAULT", "NFAULT", "output")):
        e = hop(g, u[pin], 92)
        if kind == "l":
            g.label(net, e, 180)
        else:
            g.glabel(net, e, 180, kind)
    e = hop(g, u["EXT_CLK"], 86); g.gnd(e)
    b = u["DGND"]
    W(b, (b[0], b[1] + 2)); W(u["GND"], (u["GND"][0], b[1] + 2)); W(u["AGND"], (u["AGND"][0], b[1] + 2))
    W(u["EP"], (u["EP"][0], b[1] + 2)); W((b[0], b[1] + 2), (u["EP"][0], b[1] + 2)); g.gnd((u["AGND"][0], b[1] + 2))
    # ---- right pins
    for ph, x in D.IC_PH.items():
        e = hop(g, u[f"BST{x}"], 132); g.label(f"BST_{ph}", e)
        e = hop(g, u[f"GH{x}"], 132); g.glabel(f"GH_{ph}", e, 0, "output")
        e = hop(g, u[f"SH{x}"], 132); g.glabel(f"SH_{ph}", e, 0, "passive")
        e = hop(g, u[f"GL{x}"], 132); g.glabel(f"GL_{ph}", e, 0, "output")
    e = hop(g, u["LSS"], 132); g.glabel("LSS", e, 0, "passive")
    # charge pump capacitor
    c92 = P("C92", 138, 51, lab="r")
    W(u["CPH"], (132, u["CPH"][1]), (132, 48), c92.a); W(u["CPL"], (134, u["CPL"][1]), (134, 54), c92.b)
    # gate supply
    e = hop(g, u["GVDD"], 150); g.label("GVDD", (136, e[1]))
    c93 = P("C93", 150, e[1] + 5, lab="r"); W(e, c93.a); g.gnd(c93.b)
    tp4 = P("TP4", 158, e[1], refat=(0, -4.4, "c"), valat=(0, -2.8, "c")); W(e, tp4["1"])
    # shunt amplifier inputs
    sp, sn = u["SP"], u["SN"]
    r35 = P("R35", 142, sp[1], 270, lab="t"); W(sp, r35.b); e = hop(g, r35.a, 150); g.glabel("ISP", e, 0, "input")
    r36 = P("R36", 142, sn[1] + 6, 270, lab="b"); W(sn, (130, sn[1]), (130, sn[1] + 6), r36.b)
    e = hop(g, r36.a, 150); g.glabel("ISN", e, 0, "input")
    c38 = P("C38", 134, sp[1] + 4, lab="l"); W((134, sp[1]), c38.a); W(c38.b, (134, sn[1] + 6))
    note(g, 164, sp[1] - 3.4, "Akım ölçüm girişleri: şöntün Kelvin uçlarından\nçift hat olarak gelir (bkz. Köprü sayfası).\nC38 takılmaz (yeri var).")
    # ---- bootstrap capacitors
    head(g, 170, 62, "Bootstrap kondansatörleri")
    for k, ph in enumerate("UVW"):
        y = 68 + 7 * k
        c = P(f"C{40+10*k}", 190, y, 90, lab="t")
        e = hop(g, c.a, 180); g.label(f"BST_{ph}", e, 180)
        e = hop(g, c.b, 198); g.glabel(f"SH_{ph}", e, 0, "passive")
    # ---- supply of the controller pin
    head(g, 14, 16, "A · Entegrenin beslemesi (PVDD)")
    r90 = P("R90", 28, 26, 90, lab="t"); g.pwr("VBUS", hop(g, r90.a, 20)); e = hop(g, r90.b, 62); g.label("PVDD", (54, 26))
    c91 = P("C91", 38, 32, lab="l"); W((38, 26), c91.a); g.gnd(c91.b)
    c90 = P("C90", 46, 32, lab="r"); W((46, 26), c90.a); g.gnd(c90.b)
    d22 = P("D22", 58, 32, 270); W((58, 26), d22["K"]); g.gnd(d22["A"])
    note(g, 14, 42, "R90 + C90/C91: hızlı sıçramaları bacağa ulaştırmaz.\nD22: bacak gerilimini sınırlar (bacağın sınırı 65 V).")
    # ---- digital core supply through Q9
    head(g, 14, 50, "B · Sayısal besleme (VREG), dış MOSFET ile")
    r91 = P("R91", 28, 58, 90, lab="t"); g.pwr("VBUS", hop(g, r91.a, 20))
    q9 = P("Q9", 46, 70, refat=(4.6, -1, "l"), valat=(4.6, 1, "l"))
    W(r91.b, (q9["D"][0], 58), q9["D"])
    c99 = P("C99", 58, 64, lab="r"); W((q9["D"][0], 58), (58, 58), c99.a); g.gnd(c99.b)
    e = hop(g, q9["G"], 28); g.label("GCTRL", e, 180)
    c100 = P("C100", 34, q9["G"][1] + 5, lab="l"); W((34, q9["G"][1]), c100.a); g.gnd(c100.b)
    s_ = vop(g, q9["S"], 80); e = hop(g, s_, 66); g.label("VREG", (56, 80))
    c97 = P("C97", 62, 86, lab="r"); W((62, 80), c97.a); g.gnd(c97.b)
    note(g, 14, 92.5, "Entegre, sayısal bölümünün akımını (yaklaşık 20 mA) Q9 üzerinden alır:\n48 V'taki ısı (yaklaşık 0,9 W) entegrede değil Q9 ve R91'de kalır.")
    # ---- AVDD / DVDD
    head(g, 14, 101, "C · 3,3 V (AVDD), 1,5 V (DVDD), kullanılmayan BRAKE girişi")
    W((20, 109), (44, 109)); g.label("AVDD", (20, 109), 180); g.pwr("AVDD", (30, 109)); g.flag((26, 109))
    c94 = P("C94", 36, 115, lab="r"); W((36, 109), c94.a); g.gnd(c94.b)
    tp3 = P("TP3", 44, 109, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))
    W((56, 109), (62, 109)); g.label("DVDD", (56, 109), 180)
    c96 = P("C96", 62, 115, lab="r"); W((62, 109), c96.a); g.gnd(c96.b)
    r96 = P("R96", 84, 115, lab="r"); W((76, 109), (90, 109)); g.glabel("BRAKE", (76, 109), 180, "passive"); W((84, 109), r96.a); g.gnd(r96.b)
    tp9 = P("TP9", 90, 109, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))
    # ---- pull-ups, LEDs
    head(g, 14, 124.5, "D · Çekme dirençleri ve LED'ler")
    W((20, 131), (84, 131)); g.pwr("AVDD", (62, 131))
    for i, (ref, net) in enumerate((("R92", "FG"), ("R93", "NFAULT"), ("R94", "SDA"), ("R95", "SCL"))):
        x = 26 + 8 * i
        r = P(ref, x, 137, lab="r"); W((x, 131), r.a)
        e = vop(g, r.b, 143 + 2.5 * i)
        e2 = hop(g, e, 56); g.glabel(net, e2, 0, "bidirectional" if net == "SDA" else "passive")
    r3 = P("R3", 72, 137, lab="r"); W((72, 131), r3.a)
    d2 = P("D2", 72, 145, 90, lab="r"); W(r3.b, d2["A"]); g.gnd(d2["K"])
    r12 = P("R12", 84, 137, lab="r"); W((84, 131), r12.a)
    d4 = P("D4", 84, 145, 90, lab="r"); W(r12.b, d4["A"]); e = vop(g, d4["K"], 152); e = hop(g, e, 90); g.glabel("NFAULT", e, 0, "passive")
    tp6 = P("TP6", 104, 138, refat=(0, -4.4, "c"), valat=(0, -2.8, "c")); e = hop(g, tp6["1"], 110); g.glabel("FG", e, 0, "passive")
    tp7 = P("TP7", 104, 147, refat=(0, -4.4, "c"), valat=(0, -2.8, "c")); e = hop(g, tp7["1"], 110); g.glabel("NFAULT", e, 0, "passive")
    # ---- I2C header
    head(g, 170, 110, "Ayar bağlantısı (I2C)")
    j5 = P("J5", 176, 122, 180, refat=(0, -8.6, "c"), valat=(0, 4.6, "c"))
    p1, p4 = j5["1"], j5["4"]
    W(p1, (184, p1[1]), (184, p1[1] + 5), (204, p1[1] + 5), (204, p1[1] + 2)); g.pwr("AVDD", (204, p1[1] + 2))
    e = hop(g, j5["2"], 188); g.glabel("SDA", e, 0, "bidirectional")
    e = hop(g, j5["3"], 188); g.glabel("SCL", e, 0, "output")
    W(p4, (184, p4[1]), (184, p4[1] - 3), (204, p4[1] - 3)); g.gnd((204, p4[1] - 3))
    note(g, 20, 151.5, "J5: ayar yükleme ve hata okuma (I2C, 3,3 V).   D2 yeşil: 3,3 V var.   D4 kırmızı: hata.   TP6: devir darbeleri (FG).")
    note(g, 170, 86, "Entegre kartta 180° döndürülmüş durur; bu yüzden\nmotor ucu U = entegrenin C fazı, V = B, W = A.\nYön DIR girişiyle (YÖN kontağı) seçilir.")
    return g


# ====================================================================== page: bridge
def page_bridge():
    g = new_page("kopru", "Köprü", "kopru.kicad_sch", "Üç yarım köprü ve akım ölçüm şöntü",
                 "6 x 100 V MOSFET (5 x 6 mm), her fazda seramik bara kondansatörleri, tek şönt",
                 "ÜÇ YARIM KÖPRÜ VE AKIM ÖLÇÜMÜ")
    P, W = g.part, g.wire
    yv, yl = 24, 118                 # VBUS rail, low-side source bus
    W((12, yv), (196, yv)); g.pwr("VBUS", (36, yv))
    W((44, yl), (188, yl)); g.label("LSS", (150, yl))
    for k, ph in enumerate("UVW"):
        x0 = 12 + 60 * k
        rb, cb = 30 + 10 * k, 40 + 10 * k
        head(g, x0, 17.5, f"Faz {ph}")
        for i, ref in enumerate((f"C{cb+3}", f"C{cb+6}", f"C{cb+4}")):
            c = P(ref, x0 + 9.5 * i, 31, lab="r"); W((c.a[0], yv), c.a); g.gnd(c.b)
        qh = P(f"Q{2*k+1}", x0 + 30, 46, refat=(5, -1, "l"), valat=(5, 1, "l"))
        ql = P(f"Q{2*k+2}", x0 + 30, 88, refat=(5, -1, "l"), valat=(5, 1, "l"))
        xs = qh["D"][0]
        W((xs, yv), qh["D"]); W(qh["S"], ql["D"]); W(ql["S"], (xs, yl))
        # gates
        for q, yq, r1, r2, sig, ylow in ((qh, 46, rb + 1, rb + 2, f"GH_{ph}", 60), (ql, 88, rb + 3, rb + 4, f"GL_{ph}", 102)):
            r = P(f"R{r1}", x0 + 14, yq, 90, lab="t")
            e = hop(g, r.a, x0 + 8); g.glabel(sig, e, 180, "input")
            W(r.b, q["G"])
            rr = P(f"R{r2}", x0 + 22, yq + 6, lab="l"); W((x0 + 22, yq), rr.a); W(rr.b, (x0 + 22, ylow), (xs, ylow))
        # switch node: Kelvin tap, snubber, motor terminal
        nt = P(f"NT{k+1}", x0 + 42, 66, refat=(0, -2.2, "c"), valat=(0, 2.4, "c"))
        W((xs, 66), nt["1"]); e = hop(g, nt["2"], x0 + 48); g.glabel(f"SH_{ph}", e, 0, "passive")
        g.label(f"PH_{ph}", (xs + 1, 72))
        W((xs, 72), (x0 + 42, 72))
        rs = P(f"R{rb+9}", x0 + 42, 78, lab="r"); W((x0 + 42, 72), rs.a)
        cs = P(f"C{cb+5}", x0 + 42, 88, lab="r"); W(rs.b, cs.a); g.gnd(cs.b)
        j = P(f"J{2+k}", x0 + 54, 73, refat=(1, -4, "c"), valat=(1, 5.4, "c"))
        W((x0 + 42, 72), (x0 + 48, 72), (x0 + 48, j["1"][1]), j["1"]); W((x0 + 48, 72), (x0 + 48, j["2"][1]), j["2"])
    # single shunt with Kelvin taps
    r37 = P("R37", 188, yl + 6, lab="l"); W((188, yl), r37.a); g.gnd(r37.b, 1)
    nt4 = P("NT4", 196, r37.a[1], refat=(0, -2.2, "c"), valat=(0, 2.2, "c")); W(r37.a, nt4["1"])
    e = hop(g, nt4["2"], 202); g.glabel("ISP", e, 0, "output")
    nt5 = P("NT5", 196, r37.b[1], refat=(0, -2.2, "c"), valat=(0, 2.2, "c")); W(r37.b, nt5["1"])
    e = hop(g, nt5["2"], 202); g.glabel("ISN", e, 0, "output")
    W((176, yl), (176, yl - 4)); g.glabel("LSS", (176, yl - 4), 0, "passive")
    note(g, 12, 124, "Her fazda: üst MOSFET bara ile motor ucu arasında, alt MOSFET motor ucu ile ortak alt bara (LSS) arasında.\n"
                     "Kapı dirençleri (10 Ω) MOSFET'in hemen yanında; 100 kΩ dirençler entegre enerjisizken kapıyı kapalı tutar.\n"
                     "NT1-NT3: anahtarlama düğümünün Kelvin ucu (entegrenin SHx bacağına). R39/C45 ... snubber yerleri takılmaz.\n"
                     "R37 (2 mΩ): üç fazın alt kol akımı tek şöntten geçer; NT4/NT5 Kelvin uçlarıdır.")
    return g


# ====================================================================== page: control inputs
def clamp(g, ref, x, y):
    """rail-to-rail clamp diode pair hanging below the signal line at (x + 4, y)"""
    d = g.part(ref, x, y + 10, 90, refat=(-3.4, -1, "r"), valat=(-3.4, 1, "r"))
    g.wire((x + 4, y), d["3"]); g.pwr("AVDD", d["2"], 0); g.gnd(d["1"])
    return d


def page_control():
    g = new_page("kumanda", "Kumanda", "kumanda.kicad_sch", "Kumanda girişleri: hız potu, START, YÖN, termik anahtar",
                 "Her klemens ucu GND'ye kısa devreye ve yanlışlıkla uygulanan +30 V'a dayanır",
                 "KUMANDA GİRİŞLERİ")
    P, W = g.part, g.wire
    head(g, 12, 18, "A · Pot ve kontak beslemesi (korumalı)")
    d13 = P("D13", 30, 28, 180, lab="tb"); g.pwr("AVDD", hop(g, d13["A"], 22), 0)
    e = hop(g, d13["K"], 44); g.label("POT_VS", e)
    note(g, 56, 25.5, "D13: uca yanlışlıkla gerilim verilirse 3,3 V hattına geri akım gitmez.")

    def inp(sig_y, pin, rser, rpd, cf, dref, glab, tp=None):
        """terminal pin -> series resistor -> pull-down, filter capacitor, clamp -> controller"""
        r = P(rser, 40, sig_y, 90, lab="t"); W(pin, (30, pin[1]), (30, sig_y), r.a)
        e = hop(g, r.b, 96); g.glabel(glab, e, 0, "output")
        rp = P(rpd, 54, sig_y + 6, lab="l"); W((54, sig_y), rp.a); g.gnd(rp.b)
        c = P(cf, 62, sig_y + 6, lab="l"); W((62, sig_y), c.a); g.gnd(c.b)
        clamp(g, dref, 72, sig_y)
        if tp:
            P(tp, 86, sig_y, refat=(0, -4.4, "c"), valat=(0, -2.8, "c"))

    head(g, 12, 38, "B · Hız potansiyometresi (J7, 10 kΩ)")
    j7 = P("J7", 20, 66, 180, refat=(0, -7.4, "c"), valat=(0, 4.6, "c"))
    e = hop(g, j7["3"], 27); g.gnd(e, 0)
    inp(46, j7["2"], "R64", "R65", "C74", "D14", "SPEED_ANA", "TP8")
    r69 = P("R69", 40, j7["1"][1], 270, lab="b"); W(j7["1"], r69.b); e = hop(g, r69.a, 50); g.label("POT_VS", e)
    note(g, 114, 62, "Pot orta ucu 0 - 3 V verir: 0 V = dur, 3 V = en yüksek devir.\n"
                     "R64 + D14: uca +30 V gelse de entegre bacağı 4,2 V'u geçmez.\nR65: pot ucu koparsa hız komutu sıfıra iner.")

    head(g, 12, 82, "C · START ve YÖN kontakları (J8)")
    j8 = P("J8", 20, 112, 180, refat=(0, -9.4, "c"), valat=(0, 5.2, "c"))
    e = hop(g, j8["4"], 27); g.gnd(e, 0)
    inp(90, j8["3"], "R60", "R61", "C76", "D12", "DIR")
    # START: its line runs below the terminal
    r67 = P("R67", 40, 124, 90, lab="t"); W(j8["2"], (28, j8["2"][1]), (28, 124), r67.a)
    e = hop(g, r67.b, 96); g.glabel("SPEED_WAKE", e, 0, "output")
    r68 = P("R68", 54, 130, lab="l"); W((54, 124), r68.a); g.gnd(r68.b)
    c75 = P("C75", 62, 130, lab="l"); W((62, 124), c75.a); g.gnd(c75.b)
    clamp(g, "D11", 72, 124)
    r66 = P("R66", 40, 146, 270, lab="b"); W(j8["1"], (26, j8["1"][1]), (26, 146), r66.b)
    e = hop(g, r66.a, 50); g.label("POT_VS", e)
    note(g, 114, 98, "Kontaklar J8'in 1 numaralı ucuna (V+, yaklaşık 3 V) bağlanır:\n"
                     "START kapalı = motor çalışır (hız pot ile), açık = durur (bekleme).\n"
                     "YÖN kapalı / açık = dönüş yönü.\n"
                     "Her girişte seri direnç, çekme direnci, süzgeç ve kıskaç diyodu vardır.")

    head(g, 124, 18, "D · Soğutucu termik anahtarı (J9) -> DRVOFF")
    j9 = P("J9", 132, 34, 180, refat=(0, -5.4, "c"), valat=(0, 3.6, "c"))
    e = hop(g, j9["2"], 139); g.gnd(e, 0)
    r100 = P("R100", 160, j9["1"][1], 90, lab="t"); W(j9["1"], r100.a)
    y = j9["1"][1]
    r99 = P("R99", 146, y + 6, lab="l"); W((146, y), r99.a); g.gnd(r99.b)
    e = hop(g, r100.b, 190); g.glabel("DRVOFF", e, 0, "output")
    r98 = P("R98", 170, y - 6, lab="r"); W(r98.b, (170, y)); g.pwr("AVDD", r98.a)
    c101 = P("C101", 180, y + 6, lab="r"); W((180, y), c101.a); g.gnd(c101.b)
    note(g, 124, 50, "DRVOFF yüksek = bütün MOSFET'ler kapalı (entegrenin çekirdeğinden bağımsız yol).\n"
                     "Soğutucuya normalde kapalı bir termik anahtar (ör. 90 °C) takılır: açılınca ya da\n"
                     "kablosu koparsa R98 girişi yükseğe çeker ve sürücü kapanır.\n"
                     "Anahtar takılmadıysa R99 (0 Ω) girişi GND'de tutar; anahtar takılınca R99 SÖKÜLÜR.")
    return g


# ====================================================================== page: brake chopper (not populated)
def page_brake():
    g = new_page("fren", "Fren", "fren.kicad_sch", "Fren devresi (yalnız yerleri var, parçalar takılmaz)",
                 "Entegrenin aktif frenlemesi yetmezse takılır; denetleyiciden bağımsız çalışır",
                 "FREN DEVRESİ  ·  PARÇALARI TAKILMAZ")
    P, W = g.part, g.wire
    yv = 26
    W((20, yv), (150, yv)); g.pwr("VBUS", (20, yv))
    # bus divider
    r1 = P("R1", 30, 34, lab="l"); W((30, yv), r1.a)
    r2 = P("R2", 30, 50, lab="l"); W(r1.b, r2.a); g.gnd(r2.b)
    c5 = P("C5", 38, 50, lab="r"); W((30, 44), (38, 44), c5.a); g.gnd(c5.b)
    r89 = P("R89", 50, 44, 90, lab="b"); W((38, 44), r89.a)
    g.label("BRK_DIV", (39, 44))
    # comparator
    u10 = P("U10", 72, 46, refat=(2, -6.4, "l"), valat=(2, 6.2, "l"))
    W(r89.b, u10["+"])
    e = hop(g, u10["-"], 60); g.label("BRK_REF", e, 180)
    e = vop(g, u10["V+"], 38); g.label("BRK_12", e)
    g.gnd(u10["V-"])
    r88 = P("R88", 72, 32, 90, lab="t"); W((58, 44), (58, 32), r88.a); W(r88.b, (84, 32), (84, 46))
    out = hop(g, u10["4"], 96)
    r87 = P("R87", 90, 38, lab="r"); W(r87.b, (90, 46)); e = vop(g, r87.a, 33); g.label("BRK_12", e)
    r82 = P("R82", 102, 46, 90, lab="t"); W(out, r82.a)
    q8 = P("Q8", 118, 46, refat=(4.6, -1, "l"), valat=(4.6, 1, "l"))
    W(r82.b, q8["G"])
    r83 = P("R83", 110, 52, lab="l"); W((110, 46), r83.a); g.gnd(r83.b)
    g.gnd(q8["S"], 4)
    # brake resistors and freewheel diode
    ysw = 38
    r80 = P("R80", 114, 32, 180, lab="l"); W((114, yv), r80.b); W(r80.a, (114, ysw))
    r81 = P("R81", 126, 32, 180, lab="r"); W((126, yv), r81.b); W(r81.a, (126, ysw))
    d21 = P("D21", 138, 32, 270); W((138, yv), d21["K"]); W(d21["A"], (138, ysw))
    W((114, ysw), (138, ysw)); W(q8["D"], (q8["D"][0], ysw)); g.label("BRK_SW", (127, ysw))
    # 12 V supply and reference
    head(g, 20, 76, "12 V besleme ve 2,495 V referans")
    W((20, 84), (40, 84)); g.pwr("VBUS", (20, 84))
    r85 = P("R85", 46, 84, 90, lab="t"); W((40, 84), r85.a); e = hop(g, r85.b, 96); g.label("BRK_12", (90, 84))
    d23 = P("D23", 56, 90, 270); W((56, 84), d23["K"]); g.gnd(d23["A"])
    c83 = P("C83", 70, 90, lab="r"); W((70, 84), c83.a); g.gnd(c83.b)
    c82 = P("C82", 84, 90, lab="r"); W((84, 84), c82.a); g.gnd(c82.b)
    r86 = P("R86", 104, 84, 90, lab="t"); W(e, r86.a); e = hop(g, r86.b, 126); g.label("BRK_REF", (118, 84))
    u9 = P("U9", 114, 92, 90, refat=(3.2, -1, "l"), valat=(3.2, 1, "l"))
    W((114, 84), u9["K"]); g.gnd(u9["A"]); W(u9["REF"], (110, 92), (110, 84))
    note(g, 20, 106, "Bu sayfadaki parçaların hiçbiri takılmaz; kartta yalnız yerleri vardır.\n\n"
                     "Entegre motoru enerjiyi baraya basmadan frenler (aktif frenleme). Gerçek makinede duruş yeterince hızlı\n"
                     "olmazsa bu devre takılır: bara 50 V'u geçince U10, Q8'i açar ve enerji R80 || R81'de (4,1 Ω) ısıya döner;\n"
                     "bara 49,5 V'un altına inince kapanır. Eşik: 2,495 V x (39k + 2k05) / 2k05 = 49,96 V.\n"
                     "Devre denetleyiciden bağımsızdır ve kendi 12 V'unu baradan alır.")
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
    guc, den, kop, kum, fren = pages
    root.text(10, 9.5, "500 W SENSÖRSÜZ BLDC MOTOR SÜRÜCÜ (REV K)  ·  GENEL BAKIŞ", size=2.6, bold=True, color=BLUE)
    sheet_symbol(root, guc, 20, 30, 46, 30, "J1: 40 V DC giriş\n(sigorta kartın dışında)\nters besleme koruması\nTVS, bara kondansatörleri")
    sheet_symbol(root, kum, 20, 84, 46, 30, "J7: hız potansiyometresi\nJ8: START / YÖN kontakları\nJ9: soğutucu termik anahtarı")
    sheet_symbol(root, den, 94, 46, 46, 62, "MCF8329HS\n\nsensörsüz FOC kontrol\n(yazılım gerekmez)\n3 fazlı kapı sürücü\nakım ölçümü, korumalar\n\nJ5: ayar bağlantısı (I2C)\nLED'ler, test noktaları")
    sheet_symbol(root, kop, 168, 46, 46, 62, "3 yarım köprü\n6 x 100 V MOSFET\n\ntek şönt (2 mΩ)\n\nJ2, J3, J4: motor\nU, V, W uçları")
    sheet_symbol(root, fren, 94, 120, 40, 16, "Fren devresi\n(parçaları takılmaz)")
    root.arrow((10.5, 44), (20, 44), color=RED)
    root.text(10.6, 41.2, "40 V DC", size=1.2, color=RED)
    root.line((43, 30), (43, 22), (191, 22), (191, 46), width=0.4, color=RED)
    root.arrow((191, 40), (191, 46), color=RED)
    root.arrow((117, 22), (117, 46), color=RED)
    root.text(60, 18.4, "VBUS (+40 V bara)", size=1.3, color=RED)
    root.arrow((66, 98), (94, 98), color=BLUE)
    root.text(68, 92.6, "SPEED_ANA, SPEED_WAKE,\nDIR, DRVOFF", size=1.15, color=BLUE)
    root.arrow((140, 62), (168, 62), color=BLUE)
    root.text(142, 58.8, "kapılar: GH_x, GL_x", size=1.15, color=BLUE)
    root.arrow((168, 80), (140, 80), color=BLUE)
    root.text(142, 73.6, "faz gerilimi: SH_x\nakım: ISP, ISN, LSS", size=1.15, color=BLUE)
    root.arrow((224, 76), (214, 76), color=RED, both=True)
    root.text(216, 72.6, "motor", size=1.2, color=RED)
    root.text(10, 128, "Bu şema nasıl okunur?", size=1.8, bold=True, color=BLUE)
    root.text(10, 138.5,
              "• Bu sayfa kartın blok şemasıdır; her kutu bir şema sayfasıdır\n  (KiCad'de kutuya çift tıklayınca o sayfa açılır).\n"
              "• Bir sayfadan diğerine geçen sinyaller bayrak biçimli etiketlerle gösterilir:\n  aynı adı taşıyan etiketler birbirine bağlıdır.\n"
              "• Besleme simgeleri (VBUS, AVDD, GND) bütün sayfalarda ortaktır.\n  Mavi oklar sinyal, kırmızı oklar güç akışını gösterir.",
              size=1.4, color=GREY)


BUILDERS = [page_power, page_controller, page_bridge, page_control, page_brake]


def build():
    """Draw every page; returns {page key: wire segments}."""
    root = Page("root", "Genel bakış", D.PROJECT + ".kicad_sch", "500 W Sensörsüz BLDC Motor Sürücü (MCF8329HS)", "Genel bakış: sayfalar ve aralarındaki sinyaller")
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

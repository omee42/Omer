#!/usr/bin/env python3
"""Generate the KiCad schematic from design.py (label-connected, one A2 sheet)."""
import math, os, sys, uuid

sys.path.insert(0, os.path.dirname(__file__))
from sexpr import Sym, dump, load_symbol, symbol_pins, find, first
import design as D

OUT = os.path.join(os.path.dirname(__file__), "..", "kicad", D.PROJECT + ".kicad_sch")
NS = uuid.UUID("6f1d2c1e-5a55-4a57-9d0b-b1dc0500a000")
ROOT_UUID = str(uuid.uuid5(NS, "root"))
POWER = {"GND": "power:GND", "+3V3": "power:+3V3", "+12V": "power:+12V", "+3.3VA": "power:+3.3VA",
         "VBUS": "power:VBUS"}
STUB = 2.54


def uid(*a):
    return str(uuid.uuid5(NS, "/".join(str(x) for x in a)))


def S(*a):
    return [Sym(a[0])] + list(a[1:])


def snap(v):
    return round(round(v / 1.27) * 1.27, 4)


def xf(px, py, rot):
    """library point (y up) -> sheet offset (y down) for a symbol rotated by rot degrees"""
    x, y = px, -py
    t = math.radians(rot)
    c, s = round(math.cos(t)), round(math.sin(t))
    return (x * c + y * s, -x * s + y * c)


def font(size=1.27, bold=False, justify=None, hide=False):
    f = S("font", S("size", size, size))
    if bold:
        f.append(Sym("bold"))
    e = S("effects", f)
    if justify:
        e.append(S("justify", *[Sym(j) for j in justify]))
    if hide:
        e.append(Sym("hide"))
    return e


items = []
lib_defs = {}
pwr_count = [0]
pwr_seen = []


def lib(libid):
    if libid not in lib_defs:
        lib_defs[libid] = load_symbol(libid)
    return lib_defs[libid]


def prop(name, value, x, y, ang=0, hide=False, justify=None, size=1.27):
    return S("property", name, value, S("at", round(x, 3), round(y, 3), ang), font(size, justify=justify, hide=hide))


def place_symbol(libid, ref, value, x, y, rot, footprint="", fields=None, key=None, is_power=False):
    sd = lib(libid)
    pins = symbol_pins(sd)
    key = key or ref
    horiz = rot in (90, 270)
    fa = 90 if horiz else 0          # field text angle that renders horizontally
    sym = S("symbol", S("lib_id", libid), S("at", x, y, rot), S("unit", 1),
            S("in_bom", Sym("no" if is_power else "yes")), S("on_board", Sym("no" if is_power else "yes")),
            S("dnp", Sym("no")), S("uuid", uid("sym", key)))
    name = libid.split(":")[1]
    if is_power:
        tall = value != "GND"
        sym.append(prop("Reference", ref, x, y, 0, hide=True))
        near = any(v == value and abs(px - x) < 9 and abs(py - y) < 1 for (v, px, py) in pwr_seen)
        pwr_seen.append((value, x, y))
        sym.append(prop("Value", value, x, y - 3.6 if tall else y + 3.9, 0,
                        hide=(value in ("GND", "PWR_FLAG") or near)))
    elif name in ("R", "C", "C_Polarized", "L", "Fuse", "FerriteBead", "Thermistor_NTC", "D", "D_Zener", "LED",
                  "NetTie_2", "SW_Push", "D_TVS"):
        dy = 3.0 if name in ("C", "C_Polarized", "D", "D_Zener", "LED", "SW_Push", "D_TVS") else 2.4
        if name in ("Thermistor_NTC", "FerriteBead"):
            dy = 4.2
        sym.append(prop("Reference", ref, x, y - dy, fa if name not in ("D", "D_Zener", "LED", "NetTie_2", "SW_Push", "D_TVS") else 0))
        sym.append(prop("Value", value, x, y + dy + 0.3, fa if name not in ("D", "D_Zener", "LED", "NetTie_2", "SW_Push", "D_TVS") else 0))
    else:
        offs = [xf(p["x"], p["y"], rot) for p in pins] or [(0, 0)]
        ys = [o[1] for o in offs]
        xs = [o[0] for o in offs]
        top = y + min(ys) - 5.0
        bot = y + max(ys) + 5.0
        if name.startswith("Q_"):
            sym.append(prop("Reference", ref, x + 5.5, y - 1.3, 0, justify=["left"]))
            sym.append(prop("Value", value, x + 5.5, y + 1.3, 0, justify=["left"]))
        elif name.startswith(("Screw_Terminal", "Conn_")):
            sym.append(prop("Reference", ref, x, top + 1.5, 0))
            sym.append(prop("Value", value, x, bot - 1.5, 0))
        elif name == "Crystal_GND24" or name == "BAT54S":
            dyr = 5.0 if name == "BAT54S" else -6.5
            sym.append(prop("Reference", ref, x + 6, y + dyr, 0, justify=["left"]))
            sym.append(prop("Value", value, x + 6, y + dyr + 2.2, 0, justify=["left"]))
        else:
            left = x + min(xs) + 2.54
            sym.append(prop("Reference", ref, left, top + 1.0, 0, justify=["left"], size=1.6))
            if any(p["angle"] == 90 for p in pins):      # pins on the bottom edge: keep the value clear of them
                sym.append(prop("Value", value, left - 1.0, bot - 1.5, 0, justify=["right"], size=1.6))
            else:
                sym.append(prop("Value", value, left, bot - 0.5, 0, justify=["left"], size=1.6))
    sym.append(prop("Footprint", footprint, x, y, 0, hide=True))
    sym.append(prop("Datasheet", "~", x, y, 0, hide=True))
    for k, v in (fields or {}).items():
        sym.append(prop({"mpn": "MPN", "note": "Not", "tol": "Tolerans"}.get(k, k), v, x, y, 0, hide=True))
    for p in sorted(set(pp["number"] for pp in pins)):
        sym.append(S("pin", p, S("uuid", uid("pin", key, p))))
    sym.append(S("instances", S("project", D.PROJECT,
                               S("path", "/" + ROOT_UUID, S("reference", ref), S("unit", 1)))))
    items.append(sym)
    return pins


def wire(x1, y1, x2, y2):
    items.append(S("wire", S("pts", S("xy", x1, y1), S("xy", x2, y2)),
                   S("stroke", S("width", 0), S("type", Sym("default"))), S("uuid", uid("w", x1, y1, x2, y2))))


def label(net, x, y, dx, dy):
    if dx < 0:
        ang, just = 180, ["right", "bottom"]
    elif dx > 0:
        ang, just = 0, ["left", "bottom"]
    elif dy < 0:
        ang, just = 90, ["left", "bottom"]
    else:
        ang, just = 270, ["right", "bottom"]
    items.append(S("label", net, S("at", x, y, ang), font(1.27, justify=just), S("uuid", uid("l", net, x, y))))


def power(net, x, y):
    pwr_count[0] += 1
    ref = f"#PWR{pwr_count[0]:03d}"
    place_symbol(POWER[net], ref, net, x, y, 0, key=ref, is_power=True)


def connect(net, x, y, dx, dy, stub=STUB):
    """stub wire from a pin end + power symbol or label"""
    ex, ey = round(x + dx * stub, 4), round(y + dy * stub, 4)
    wire(x, y, ex, ey)
    if net in POWER:
        power(net, ex, ey)
    else:
        label(net, ex, ey, dx, dy)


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


def build():
    netmap = {}     # (ref, pin) -> net
    for name, (title, bx, by, bw, bh) in D.BLOCKS.items():
        items.append(S("rectangle", S("start", bx, by), S("end", bx + bw, by + bh),
                       S("stroke", S("width", 0.25), S("type", Sym("dash"))), S("fill", S("type", Sym("none"))),
                       S("uuid", uid("rect", name))))
        items.append(S("text", title, S("at", bx + 2, by + 5.2, 0), font(2.2, bold=True, justify=["left", "bottom"]),
                       S("uuid", uid("title", name))))
    for part in D.PARTS:
        blk, sx, sy, rot = part["sch"]
        _, bx, by, _, _ = D.BLOCKS[blk]
        x, y = snap(bx + sx), snap(by + sy)
        pins = place_symbol(part["sym"], part["ref"], part["value"], x, y, rot, part["fp"], part["fields"])
        nets = resolve_pins(part, pins)
        ncs = set(D.NC_PINS.get(part["ref"], []))
        done = set()
        for p in pins:
            ox, oy = xf(p["x"], p["y"], rot)
            px, py = round(x + ox, 4), round(y + oy, 4)
            if (px, py) in done:        # stacked pins (e.g. several VSS) share one stub
                if p["number"] in nets:
                    netmap[(part["ref"], p["number"])] = nets[p["number"]]
                continue
            a = math.radians(p["angle"])
            ddx, ddy = xf(-round(math.cos(a)), -round(math.sin(a)), rot)
            if p["number"] in nets:
                net = nets[p["number"]]
                netmap[(part["ref"], p["number"])] = net
                conn = part["sym"].split(":")[1].startswith(("Conn_", "Screw_Terminal"))
                connect(net, px, py, int(round(ddx)), int(round(ddy)),
                        stub=17.78 if (conn and net in POWER) else STUB)
                done.add((px, py))
            elif p["name"] in ncs:
                items.append(S("no_connect", S("at", px, py), S("uuid", uid("nc", part["ref"], p["number"]))))
            else:
                raise SystemExit(f"{part['ref']} pin {p['number']} ({p['name']}) has no net and is not in NC_PINS")
    # power flags (nets fed through passives / connectors)
    _, bx, by, _, _ = D.BLOCKS["PWR"]
    fx = snap(bx + 150)
    for i, net in enumerate(["VBUS", "+12V", "+3.3VA", "GND"]):
        x, y = snap(fx + i * 10.16), snap(by + 52)
        pwr_count[0] += 1
        ref = f"#FLG{i+1:02d}"
        place_symbol("power:PWR_FLAG", ref, "PWR_FLAG", x, y, 0, key=ref, is_power=True)
        if net == "GND":
            wire(x, y, x, y + 2.54); power(net, x, y + 2.54)
        else:
            wire(x, y, x - 3.81, y); power(net, x - 3.81, y)
    pwr_count[0] += 1
    x, y = snap(fx - 12.7), snap(by + 52)
    place_symbol("power:PWR_FLAG", "#FLG05", "PWR_FLAG", x, y, 0, key="#FLG05", is_power=True)
    wire(x, y, x, y + 2.54)
    label("VIN", x, y + 2.54, 0, 1)
    for t in D.NOTES:
        blk, tx, ty, txt = t
        _, bx, by, _, _ = D.BLOCKS[blk]
        items.append(S("text", txt, S("at", bx + tx, by + ty, 0), font(1.5, justify=["left", "top"]),
                       S("uuid", uid("note", blk, tx, ty))))
    return netmap


def write(netmap):
    root = S("kicad_sch", S("version", 20230121), S("generator", Sym("eeschema")), S("uuid", ROOT_UUID),
             S("paper", "A2"),
             S("title_block", S("title", D.TITLE), S("date", D.DATE), S("rev", D.REV),
               S("company", "omee42"),
               S("comment", 1, "Giriş 40 VDC (20-55 V), sürekli 15 A faz akımı, tepe 30 A"),
               S("comment", 2, "Sensörsüz (BEMF) - 3 şönt akım ölçümü - STM32G431RBT6")),
             S("lib_symbols", *lib_defs.values()))
    root.extend(items)
    root.append(S("sheet_instances", S("path", "/", S("page", "1"))))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(dump(root) + "\n")
    return OUT


if __name__ == "__main__":
    nm = build()
    print("wrote", write(nm), "-", len(D.PARTS), "parts,", len(set(nm.values())), "nets")

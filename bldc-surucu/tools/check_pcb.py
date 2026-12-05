#!/usr/bin/python3
"""Compare the finished PCB with the schematic and with design.py - run after every change of the board.

  * every pad carries exactly the net KiCad derives for that symbol pin from the schematic (names included)
  * every part of design.py is on the board once, with the designed footprint and value, linked to its symbol
  * every printed legend at a terminal (+40V, GND, U/V/W, POT, START ...) stands next to the pad that carries that net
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

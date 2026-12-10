#!/usr/bin/python3
"""Test of the checker itself: wiring faults are injected into design.py's part list one at a time (in memory only)
and section 4 of check_design.py has to notice every one of them.     usage: test_check.py     exit code 1 if one escapes"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D
import check_design as C

ORIG = copy.deepcopy(D.PARTS)

def part(ref):
    return next(p for p in D.PARTS if p["ref"] == ref)

def swap(ref, a, b):
    p = part(ref)["pins"]; p[a], p[b] = p[b], p[a]

def swapnet(r1, k1, r2, k2):
    p1, p2 = part(r1)["pins"], part(r2)["pins"]; p1[k1], p2[k2] = p2[k2], p1[k1]

def setp(ref, k, net):
    part(ref)["pins"][k] = net

def keys(ref):
    return list(part(ref)["pins"])

def add_clamp():
    q = copy.deepcopy(part("D17")); q["ref"] = "D99"; q["pins"] = {"K": "VIN_F", "A": "GND"}; D.PARTS.append(q)

def mcu_swap(n1, n2):
    p = part("U1")["pins"]
    k1 = next(k for k, v in p.items() if v == n1); k2 = next(k for k, v in p.items() if v == n2)
    p[k1], p[k2] = p[k2], p[k1]

TESTS = [
    ("TVS D1 ters", lambda: swap("D1", *keys("D1")[:2])),
    ("U fazı sürücüde HI/LI yer değiştirmiş", lambda: swap("U4", "HI", "LI")),
    ("Q1 akaç/kaynak yer değiştirmiş", lambda: swap("Q1", "D", "S")),
    ("C1 kutbu ters", lambda: swap("C1", "1", "2")),
    ("U ve V fazı üst PWM çapraz", lambda: swapnet("U4", "HI", "U5", "HI")),
    ("bara bölücüsü R1/R2 yer değiştirmiş", lambda: (swap("R1", "1", "2"), swapnet("R1", "1", "R2", "2"))),
    ("giriş klemensi J1 uçları ters", lambda: swap("J1", "1", "2")),
    ("BEMF kıskacı D8 ters", lambda: swap("D8", "A", "K")),
    ("START diyodu D11 ters", lambda: swap("D11", *keys("D11")[:2])),
    ("3,3 V regülatör giriş/çıkış ters", lambda: swap("U3", "VI", "VO")),
    ("durum LED'i D3 ters", lambda: swap("D3", *keys("D3")[:2])),
    ("U fazı op-amp girişleri ters (işlemcide)", lambda: mcu_swap("OPU_P", "OPU_N")),
    ("SWCLK / SWDIO ters (J6)", lambda: swap("J6", "2", "4")),
    ("W fazı alt MOSFET şönte değil GND'ye", lambda: setp("Q6", "S", "GND")),
    ("Q7 kaynak/akaç ters (gövde diyodu ters)", lambda: swap("Q7", "S", "D")),
    ("D15 ters", lambda: swap("D15", "K", "A")),
    ("D16 ters", lambda: swap("D16", "K", "A")),
    ("D17 ters", lambda: swap("D17", "K", "A")),
    ("U7 IN/OUT ters", lambda: swap("U7", "IN", "OUT")),
    ("U7 GND doğrudan kart GND'sinde", lambda: (setp("U7", "GND", "GND"), setp("U7", "OFF", "GND"))),
    ("U7 OFF bacağı beslemede (devre kapalı)", lambda: setp("U7", "OFF", "RP_VS")),
    ("Q7 kapısı GND'de", lambda: setp("Q7", "G", "GND")),
    ("girişe GND'den kıskaç diyodu eklenmiş", add_clamp),
    ("V fazı kıskaç diyodu sıradan diyotla değiştirilmiş (BAV99)", lambda: part("D19").__setitem__("value", "BAV99")),
    ("U fazı kıskaç diyodu işlemci bacağına doğrudan bağlı (direncin ortasında değil)", lambda: setp("D18", "3", "OPU_P")),
    ("W fazı kıskaç diyodunun bir ucu GND'de değil", lambda: setp("D20", "2", "+3V3")),
    ("sigorta Q7'den sonra (F1 VIN_F-VBUS arası)", lambda: (setp("F1", "1", "VIN_F"), setp("F1", "2", "VBUS"), setp("J1", "2", "VIN_F"))),
    ("fren diyodu D21 ters", lambda: swap("D21", "K", "A")),
    ("fren MOSFET'i Q8 akaç/kaynak yer değiştirmiş", lambda: swap("Q8", "D", "S")),
    ("fren direnci R81 doğrudan bara ile GND arasında", lambda: setp("R81", "2", "GND")),
    ("fren sürücüsü U8 girişi karşılaştırıcı çıkışı olmayan bacakta (PB6)",
     lambda: (part("U1")["pins"].pop("PB7"), setp("U1", "PB6", "BRAKE"))),
    ("fren sürücüsünde HI/LI yer değiştirmiş (üst çıkış kullanılmış)", lambda: swap("U8", "HI", "LI")),
    ("fren kapısının GND direnci R83 yok (beslemeye bağlı)", lambda: setp("R83", "2", "+12V")),
]
caught = 0
for name, mut in TESTS:
    D.PARTS[:] = copy.deepcopy(ORIG)
    mut()
    C.BY = {p["ref"]: p for p in D.PARTS}
    C.out, C.fails, C.warns = [], [], []
    try:
        C.function()
        hit = bool(C.fails)
    except Exception as e:
        hit = True; C.fails = [f"exception {type(e).__name__}: {e}"]
    caught += hit
    print(("YAKALANDI " if hit else "KAÇTI     ") + name + (": " + C.fails[0][:90] if hit else ""))
print(f"{caught} / {len(TESTS)}")
# the untouched design must pass
D.PARTS[:] = copy.deepcopy(ORIG); C.BY = {p["ref"]: p for p in D.PARTS}; C.out, C.fails, C.warns = [], [], []
C.function(); print("değişmemiş tasarım:", len(C.fails), "hata")
sys.exit(0 if caught == len(TESTS) and not C.fails else 1)

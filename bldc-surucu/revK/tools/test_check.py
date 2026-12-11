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
    q = copy.deepcopy(part("D17")); q["ref"] = "D99"; q["pins"] = {"K": "VIN", "A": "GND"}; D.PARTS.append(q)

TESTS = [
    ("bara TVS'i D1 ters", lambda: swap("D1", "K", "A")),
    ("PVDD TVS'i D22 ters", lambda: swap("D22", "K", "A")),
    ("C1 kutbu ters", lambda: swap("C1", "1", "2")),
    ("giriş klemensi J1 uçları ters", lambda: swap("J1", "1", "2")),
    ("giriş klemensi doğrudan baraya bağlı (Q7 atlanmış)", lambda: setp("J1", "2", "VBUS")),
    ("Q7 kaynak/akaç ters (gövde diyodu ters)", lambda: swap("Q7", "S", "D")),
    ("Q7 kapısı GND'de", lambda: setp("Q7", "G", "GND")),
    ("U7 IN/OUT ters", lambda: swap("U7", "IN", "OUT")),
    ("U7 GND doğrudan kart GND'sinde", lambda: (setp("U7", "GND", "GND"), setp("U7", "OFF", "GND"))),
    ("U7 OFF bacağı beslemede (devre kapalı)", lambda: setp("U7", "OFF", "RP_VS")),
    ("D15 ters", lambda: swap("D15", "K", "A")),
    ("D16 ters", lambda: swap("D16", "K", "A")),
    ("D17 ters", lambda: swap("D17", "K", "A")),
    ("girişe GND'den kıskaç diyodu eklenmiş", add_clamp),
    ("Q1 akaç/kaynak yer değiştirmiş", lambda: swap("Q1", "D", "S")),
    ("Q2 kaynağı şönt barasına değil GND'ye", lambda: setp("Q2", "S", "GND")),
    ("U fazında üst/alt kapı hatları çapraz (GH <-> GL)", lambda: swapnet("R31", "1", "R33", "1")),
    ("U ve V fazı üst kapı hatları çapraz", lambda: swapnet("R31", "1", "R41", "1")),
    ("bootstrap kondansatörü C40 yanlış faza (SH_V)", lambda: setp("C40", "2", "SH_V")),
    ("bootstrap kondansatörü C50 GND'ye", lambda: setp("C50", "2", "GND")),
    ("faz dönüşü SH_W faz düğümüne bağlı değil (NT3 yanlış ağda)", lambda: setp("NT3", "1", "PH_V")),
    ("entegrede SP / SN ters", lambda: swap("U1", "SP", "SN")),
    ("şönt GND yerine baraya", lambda: setp("R37", "2", "VBUS")),
    ("LSS bacağı GND'ye bağlı (şöntün yanlış ucu)", lambda: setp("U1", "LSS", "GND")),
    ("ölçüm ucu NT4 şöntün GND ucunda", lambda: setp("NT4", "1", "GND")),
    ("yük pompası kondansatörü C92 CPH-GND arasında", lambda: setp("C92", "2", "GND")),
    ("GVDD kondansatörü C93 AVDD'ye", lambda: setp("C93", "1", "AVDD")),
    ("AVDD kondansatörü yok (C94 DVDD'de)", lambda: setp("C94", "1", "DVDD")),
    ("PVDD bacağı doğrudan barada (R90 atlanmış)", lambda: setp("U1", "PVDD", "VBUS")),
    ("Q9 akaç/kaynak ters", lambda: swap("Q9", "D", "S")),
    ("Q9 kapısı VREG'de (GCTRL boşta)", lambda: setp("Q9", "G", "VREG")),
    ("Q9 akacı dirençsiz doğrudan barada", lambda: setp("Q9", "D", "VBUS")),
    ("EXT_CLK boşta bırakılmış", lambda: setp("U1", "EXT_CLK", "NC_EXTCLK")),
    ("BRAKE bacağı AVDD'ye çekili (motor hep frende)", lambda: setp("R96", "2", "AVDD")),
    ("DRVOFF çekme direnci yok (R98 GND'de)", lambda: setp("R98", "1", "GND")),
    ("termik köprü R99 AVDD'ye", lambda: setp("R99", "2", "AVDD")),
    ("hız girişi kıskacı D14 ters (1 <-> 2)", lambda: swap("D14", "1", "2")),
    ("START kıskacı D11 hız girişinde", lambda: setp("D11", "3", "SPEED_ANA")),
    ("pot besleme diyodu D13 ters", lambda: swap("D13", "K", "A")),
    ("pot klemensi J7: orta uç ile GND yer değiştirmiş", lambda: swap("J7", "2", "3")),
    ("kumanda klemensi J8: START ile DIR yer değiştirmiş", lambda: swap("J8", "2", "3")),
    ("I2C: SDA / SCL konnektörde ters", lambda: swap("J5", *[k for k in keys("J5") if part("J5")["pins"][k] in ("SDA", "SCL")])),
    ("nFAULT çekme direnci GND'ye", lambda: setp("R93", next(k for k in keys("R93") if part("R93")["pins"][k] == "AVDD"), "GND")),
    ("hata LED'i D4 ters", lambda: swap("D4", "1", "2")),
    ("güç LED'i D2 ters", lambda: swap("D2", "1", "2")),
    ("fren diyodu D21 ters", lambda: swap("D21", "K", "A")),
    ("fren MOSFET'i Q8 akaç/kaynak yer değiştirmiş", lambda: swap("Q8", "D", "S")),
    ("fren direnci R81 doğrudan bara ile GND arasında", lambda: setp("R81", "1", "GND")),
    ("fren karşılaştırıcısı U10 girişleri ters", lambda: swap("U10", "+", "-")),
    ("fren referansı U9 ters (K <-> A)", lambda: swap("U9", "K", "A")),
    ("fren kapısının GND direnci R83 beslemede", lambda: setp("R83", next(k for k in keys("R83") if part("R83")["pins"][k] == "GND"), "BRK_12")),
    ("fren zeneri D23 ters", lambda: swap("D23", "K", "A")),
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

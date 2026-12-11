#!/usr/bin/python3
"""Electrical design review of design.py (Rev K) - run before every release.

Four groups of checks, all computed from the part values and connections in design.py:
  1. rule check of the net list (pin types: undriven inputs, clashing outputs, unpowered ICs, dangling nets)
  2. stress on every capacitor and resistor against its rating (voltage, power), with derating
  3. the design equations of each functional block against the limits of the part's data sheet
  4. function: is every part wired the way the operating principle needs it

Limits marked [DS] were read from the manufacturer's data sheet (document named next to the value).
Usage: check_design.py [report file]      exit code 1 if a check fails
"""
import math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D
import sexpr

# ---------------------------------------------------------------- operating conditions
V_NOM = 40.0        # nominal supply
V_SUP_MAX = 48.0    # highest continuous supply (= TVS stand-off voltage); no-load transformer voltage must stay below
V_OV = 54.0         # controller setting MAX_VM_MOTOR = Eh: bridge off above this  [TI SLLSG20A table 8-20]
V_FAULT = 58.9      # bus cannot stay above this: TVS breakdown maximum at 1 mA  [DS Vishay SMCJ, 88394]
V_SURGE = 77.4      # TVS clamping voltage at 19.4 A, 10/1000 us              [DS Vishay SMCJ, 88394]
V_REV_HOT = 2 * V_SUP_MAX   # supply reconnected reversed while the bus capacitors are still fully charged
V_FIELD = 30.0      # wrong voltage a user may put on a control terminal (24 V system + 25 %)
T_AMB = 60.0        # air temperature inside the enclosure, deg C
I_PHASE = 15.0      # continuous phase current (rms), A
I_PEAK = 30.0       # short-time phase current, A
F_PWM = 20e3
P_SHAFT, EFF = 500.0, 0.85
V_GVDD = 12.5       # gate supply of the controller (11.8 ... 13.5 V)  [TI SLLSG20A 6.5]
V_AVDD = (3.2, 3.3, 3.4)

BY = {p["ref"]: p for p in D.PARTS}
out, fails, warns = [], [], []


def say(s=""):
    out.append(s)


def check(ok, text, limit="", warn=False):
    tag = "TAMAM " if ok else ("UYARI " if warn else "HATA  ")
    say(f"  [{tag}] {text}" + (f"   (sınır: {limit})" if limit else ""))
    if not ok:
        (warns if warn else fails).append(text)


def val(ref):
    """numeric value of a resistor / capacitor: 39k 2k2 4R7 2m 100n 2u2/100V 0R"""
    s = BY[ref]["value"].split("/")[0].replace("uF", "u")
    m = re.fullmatch(r"(\d+)([RkMmunp]?)(\d*)", s)
    if not m:
        raise SystemExit(f"cannot read the value of {ref}: {s}")
    mult = {"R": 1, "": 1, "k": 1e3, "M": 1e6, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12}[m.group(2)]
    return float(m.group(1) + "." + (m.group(3) or "0")) * mult


def net(ref, pin):
    return BY[ref]["pins"].get(pin)


def nets_of(ref):
    return [BY[ref]["pins"]["1"], BY[ref]["pins"]["2"]]


def fitted(p):
    return "dnp" not in p["fields"] and "pad" not in p["fields"]


# ---------------------------------------------------------------- 1. net list rule check
def erc():
    say("1. BAĞLANTI LİSTESİ KURAL DENETİMİ (bacak tiplerine göre)")
    nets, loose = {}, []
    for p in D.PARTS:
        pins = sexpr.symbol_pins(sexpr.load_symbol(p["sym"]))
        named = {}
        for key, n in p["pins"].items():
            hits = [q for q in pins if q["name"] == key] or [q for q in pins if q["number"] == key]
            for q in hits:
                named[q["number"]] = (n, q)
        for num, (n, q) in named.items():
            nets.setdefault(n, []).append((p["ref"], num, q["name"], q["etype"]))
        loose += [f"{p['ref']}.{q['name']}" for q in pins if q["number"] not in named
                  and q["name"] not in D.NC_PINS.get(p["ref"], []) and q["etype"] != "no_connect"]
    check(not loose, "bütün bacaklar bağlı" + (f" - boşta kalan: {loose}" if loose else ""))
    # nets that are fed through a passive part or a connector; what feeds each one is stated here on purpose
    fed = {"VIN": "J1 klemensi", "VBUS": "Q7 ideal diyot (ters besleme koruması)", "GND": "J1 klemensi",
           "RP_VS": "R70 (VBUS'tan)", "RP_GND": "D16 (U7'nin GND'si; ters beslemede D15 ile girişi izler)",
           "PVDD": "R90 (VBUS'tan)", "VREG": "Q9 (GCTRL ile sürülen dış MOSFET)",
           "BRK_12": "R85 + D23 (fren devresi, takılmaz)"}
    single = [n for n, pp in nets.items() if len(pp) < 2]
    check(not single, "tek bacaklı (bir yere gitmeyen) bağlantı yok" + (f": {single}" if single else ""))
    drivers = ("output", "power_out", "bidirectional", "tri_state", "passive", "open_collector", "open_emitter")
    bad_in, bad_out, bad_pwr = [], [], []
    for n, pp in sorted(nets.items()):
        types = [t for (_, _, _, t) in pp]
        if types.count("output") + types.count("power_out") > 1:
            bad_out.append((n, [f"{r}.{nm}" for (r, _, nm, t) in pp if t in ("output", "power_out")]))
        if "input" in types and not any(t in drivers for t in types):
            bad_in.append(n)
        if "power_in" in types and "power_out" not in types and n not in fed:
            bad_pwr.append((n, [f"{r}.{nm}" for (r, _, nm, t) in pp if t == "power_in"]))
    check(not bad_out, "hiçbir bağlantıda iki çıkış birbirine karşı sürmüyor" + (f": {bad_out}" if bad_out else ""))
    check(not bad_in, "her girişi süren bir kaynak var" + (f" - sürülmeyen: {bad_in}" if bad_in else ""))
    check(not bad_pwr, "her besleme bacağının kaynağı belli" + (f" - kaynaksız: {bad_pwr}" if bad_pwr else ""))
    for n, src in fed.items():
        check(n in nets, f"besleme hattı {n}: kaynağı {src}, {len(nets.get(n, []))} bacak")
    # every supply pin of the controller has its capacitor close by (placement from design.py)
    caps = [p for p in D.PARTS if p["sym"] == "Device:C" and fitted(p)]
    u1 = BY["U1"]
    for n, lim in (("PVDD", 8.0), ("AVDD", 8.0), ("DVDD", 8.0), ("VREG", 8.0), ("GVDD", 10.0), ("CPH", 12.0)):
        near = [c for c in caps if n in c["pins"].values() and
                math.hypot(c["pcb"][0] - u1["pcb"][0], c["pcb"][1] - u1["pcb"][1]) < lim]
        check(bool(near), f"U1 {n}: {lim:.0f} mm içinde {len(near)} seramik kondansatör ({', '.join(c['ref'] for c in near)})")
    say(f"  {len(D.PARTS)} parça, {len(nets)} bağlantı incelendi")
    return nets


# ---------------------------------------------------------------- 2. component stress
def vnet(n):
    """(highest continuous voltage, highest fault voltage) of a net against GND"""
    if n in ("GND", "LSS", "ISP", "ISN", "SP", "SN"):
        return (0.2, 0.5)
    if n in ("VIN", "VBUS", "RP_VS", "BRK_SW", "PVDD", "VREG_D", "CPL") or n.startswith(("PH_", "SNB_", "SH_")):
        return (V_SUP_MAX, V_FAULT)
    if n == "RP_GND":
        return (0.5, 0.5)
    if n == "RP_G":                         # charge pump: 14 V above the source at most  [TI SNVS629F]
        return (V_SUP_MAX + 14, V_FAULT + 14)
    if n.startswith(("BST_", "GH")) or n == "CPH":
        return (V_SUP_MAX + 13.5, V_FAULT + 13.5)
    if n in ("GVDD", "BRK_12", "BRK_G", "BRK_GD") or n.startswith("GL"):
        return (13.5, 13.5)
    if n in ("START_T", "DIR_T", "POT_REF", "POT_IN", "CTL_V"):
        return (3.3, V_FIELD)
    if n in ("GCTRL", "VREG"):
        return (6.5, 6.5)                   # [TI SLLSG20A: VGCTRL 4.9 ... 6.5 V]
    if n == "BRK_DIV" or n == "BRK_P":
        k = val("R2") / (val("R1") + val("R2"))
        return (V_SUP_MAX * k, V_FAULT * k)
    if n == "DVDD":
        return (1.6, 1.6)
    return (3.6, 3.6)


def vdiff(a, b):
    """voltage across a two-pin part between nets a and b: (continuous, fault)"""
    pair = {a, b}
    if "GND" in pair:
        return vnet((pair - {"GND"}).pop() if len(pair) > 1 else "GND")
    if pair == {"RP_VS", "RP_GND"}:         # U7 supply capacitor: bus (+) against the reversed input in the worst case
        return (V_SUP_MAX, V_REV_HOT)
    if pair == {"CPH", "CPL"}:              # charge pump flying capacitor: about the bus voltage  [TI: "PVDD-rated"]
        return (V_SUP_MAX, V_FAULT)
    for hi, lo, v in (("BST_", "SH_", 13.5), ("GH", "PH_", 13.5), ("GH", "GH", 13.5), ("GL", "LSS", 13.5), ("GL", "GL", 13.5),
                      ("SP", "SN", 0.2), ("ISP", "SP", 0.01), ("ISN", "SN", 0.01), ("BRK_P", "BRK_GD", 13.5),
                      ("BRK_12", "BRK_GD", 13.5), ("BRK_12", "BRK_REF", 13.5), ("BRK_DIV", "BRK_P", 0.1),
                      ("BRK_GD", "BRK_G", 13.5), ("DRVOFF_T", "DRVOFF", 3.6)):
        if (a.startswith(hi) and b.startswith(lo)) or (b.startswith(hi) and a.startswith(lo)):
            return (v, v)
    va, vb = vnet(a), vnet(b)
    return (max(va[0], vb[0]), max(va[1], vb[1]))


RPACK = {"R_0603_1608Metric": (0.100, 75), "R_0805_2012Metric": (0.125, 150), "R_1206_3216Metric": (0.25, 200),
         "R_2512_6332Metric": (1.0, 200)}


def stress():
    say()
    say("2. PARÇA ZORLANMALARI")
    say(f"  Koşullar: besleme sürekli en çok {V_SUP_MAX:.0f} V, arıza anında bara en çok {V_FAULT} V (TVS), "
        f"darbe {V_SURGE} V; kumanda klemensine yanlış gerilim {V_FIELD:.0f} V")
    worst = []
    for p in D.PARTS:
        if p["sym"] not in ("Device:C", "Device:C_Polarized"):
            continue
        vr = float(p["fields"]["vr"])
        cont, fault = vdiff(*nets_of(p["ref"]))
        ok = cont <= 0.8 * vr + 1e-9 and fault <= vr + 1e-9
        worst.append((cont / vr, p["ref"], p["value"], vr, cont, fault, ok))
    worst.sort(reverse=True)
    bad = [w for w in worst if not w[6]]
    check(not bad, f"{len(worst)} kondansatörün tamamında sürekli gerilim <= anma geriliminin %80'i ve arıza gerilimi <= anma gerilimi"
          + ("".join(f"\n      {r} {v}: sürekli {c:.1f} V, arıza {f:.1f} V, anma {vr:.0f} V" for (_, r, v, vr, c, f, _) in bad)))
    say("      en çok zorlananlar: " + "; ".join(f"{r} ({v}) %{100*u:.0f}" for (u, r, v, *_x) in worst[:5]))
    surge_caps = [p["ref"] for p in D.PARTS if p["sym"] == "Device:C" and "VBUS" in p["pins"].values()
                  and float(p["fields"]["vr"]) < V_SURGE]
    check(not surge_caps, f"baradaki seramiklerin anma gerilimi darbe geriliminin ({V_SURGE} V) üstünde")
    check(1.25 * 63 >= V_SURGE, f"63 V elektrolitiklerin darbe dayanımı 1,25 x 63 = {1.25*63:.1f} V >= {V_SURGE} V (kısa süreli)")

    res = []
    i_core = 0.020                       # digital core current through Q9 / R91  [TI SLLSG20A: IPVDD 30 mA - 12 mA, rounded up]
    for p in D.PARTS:
        if p["sym"] != "Device:R" or p["ref"] in ("R37", "R80", "R81") or val(p["ref"]) == 0:
            continue
        fp = p["fp"].split(":")[1]
        pmax, vmax = RPACK[fp]
        r = val(p["ref"])
        a, b = nets_of(p["ref"])
        cont, fault = vdiff(a, b)
        ref = p["ref"]
        if a.startswith(("GH", "GL")) and b.startswith(("GH", "GL")):      # gate resistor: gate charge energy only
            cont = fault = math.sqrt(62e-9 * V_GVDD * F_PWM * r)
        if {a, b} == {"BRK_GD", "BRK_G"}:                                    # brake gate resistor: gate charge, <= 2 kHz
            cont = fault = math.sqrt(20.7e-9 * 12.6 * 2e3 * r)
        if a.startswith("SNB_") or b.startswith("SNB_"):                     # snubber resistor (pads only): C x V2 x f
            cs = [q for q in D.PARTS if q["sym"] == "Device:C" and {a, b} & set(q["pins"].values()) - {"GND"} and "dnp" in q["fields"]]
            cont = fault = math.sqrt(val(cs[0]["ref"]) * V_FAULT ** 2 * F_PWM * r)
        if ref == "R70":                # carries only the supply current of U7: 0.3 mA, about 3.5 mA with reversed input
            cont, fault = 0.3e-3 * r, 4e-3 * r
        if ref == "R90":                # controller supply current: 30 mA at most
            cont = fault = 0.030 * r
        if ref == "R91":                # digital core current; fault: Q9 shorted, VREG clamps near 6 V -> not a design case
            cont, fault = i_core * r, 0.030 * r
        if ref in ("R64", "R67", "R60"):   # terminal wrongly at +30 V, clamp holds the far end at AVDD + 0.9 V
            cont, fault = 3.3, V_FIELD - 3.3
        if ref in ("R69", "R66"):       # terminal shorted to GND / wrongly at +30 V behind the blocking diode
            cont, fault = 3.0, 3.0
        if ref in ("R65", "R68", "R61", "R92", "R93", "R94", "R95", "R96", "R98", "R100", "R3", "R12"):
            cont = fault = 3.6
        if ref == "R85":                # zener supply of the brake comparator
            cont, fault = V_SUP_MAX - 12, V_FAULT - 12
        if ref == "R1":
            k = val("R1") / (val("R1") + val("R2"))
            cont, fault = V_SUP_MAX * k, V_FAULT * k
        if ref in ("R86", "R87"):
            cont = fault = 12.6
        pc, pf = cont ** 2 / r, fault ** 2 / r
        res.append((pf / pmax, ref, p["value"], fp[2:6], pc, pf, pmax, fault, vmax))
    res.sort(reverse=True)
    badp = [x for x in res if x[5] > 0.6 * x[6]]
    badv = [x for x in res if x[7] > 0.8 * x[8]]
    check(not badp, f"{len(res)} direncin tamamında güç <= anma gücünün %60'ı (arıza koşulunda bile)"
          + "".join(f"\n      {x[1]} {x[2]} {x[3]}: {1000*x[5]:.0f} mW / {1000*x[6]:.0f} mW" for x in badp))
    check(not badv, "dirençlerin tamamında gerilim <= kılıf çalışma geriliminin %80'i"
          + "".join(f"\n      {x[1]} {x[2]} {x[3]}: {x[7]:.0f} V / {x[8]} V" for x in badv))
    say("      en çok ısınanlar: " + "; ".join(f"{x[1]} ({x[2]}, {x[3]}) {1000*x[5]:.0f} mW = %{100*x[0]:.0f}" for x in res[:5]))
    rs = val("R37")
    p15, p30 = I_PHASE ** 2 * rs, I_PEAK ** 2 * rs
    check(p30 <= 0.6 * 3.0 + 1e-9, f"şönt {1000*rs:.0f} mOhm (tek şönt, bara dönüş akımı): {I_PHASE:.0f} A'de en çok {p15:.2f} W, "
          f"{I_PEAK:.0f} A tepe {p30:.2f} W", "3 W'lık eşdeğer parçanın %60'ı = 1,8 W; asıl parça 5 W")


# ---------------------------------------------------------------- 3. design equations
def blocks():
    say()
    say("3. DEVRE HESAPLARI")
    # ---- 3.1 controller supply pin
    say("  3.1 Denetleyici besleme bacağı (PVDD)  [TI SLLSG20A: çalışma 4,5-60 V, mutlak 65 V, 40 ms için 70 V]")
    r90, c90 = val("R90"), val("C90")
    check(V_SUP_MAX <= 60 and V_OV <= 60, f"besleme en çok {V_SUP_MAX:.0f} V, aşırı gerilim ayarı {V_OV:.0f} V", "çalışma sınırı 60 V")
    check(V_FAULT <= 65, f"bara TVS'in kırılma geriliminde ({V_FAULT} V) kalırsa bile bacak sınırının altında", "65 V")
    check(53.3 > V_OV - 1.0, f"D22 / D1 kırılma gerilimi en az 53,3 V: {V_OV:.0f} V ayarına kadar akım çekmezler (en çok 1 mA)", "53,3 V")
    tau = r90 * c90
    drop = 0.030 * r90
    check(tau >= 10e-6 and drop <= 0.10, f"R90 x C90 = {1e6*tau:.0f} µs süzgeç (anahtarlama sıçramaları bacağa ulaşmaz); "
          f"R90 üstünde en çok {1000*drop:.0f} mV düşer (üst MOSFET VDS ölçümüne hatası)", ">= 10 µs, <= 100 mV")
    say("      Bara 65 V'u aşacak kadar uzun bir darbe (TVS'in 19 A'deki 77 V'u) bacağı da aşar: buna karşı asıl koruma")
    say(f"      denetleyicinin {V_OV:.0f} V'ta köprüyü kapatması ve 4 x 1000 µF'ın barayı yavaş yükseltmesidir (48 -> 65 V için 3,8 J).")
    # ---- 3.2 controller dissipation
    say("  3.2 Denetleyicinin ısısı  [TI SLLSG20A: IPVDD 12 mA (VREG dışarıdan) / 30 mA (AVDD'den), RθJA 37,7 °C/W]")
    qg, n_fet = 62e-9, 6                       # CSD19532Q5B total gate charge, maximum  [TI SLPS414B]
    i_gate = n_fet * qg * F_PWM
    p_ext = V_SUP_MAX * (0.012 + i_gate)
    p_int = V_SUP_MAX * (0.030 + i_gate)
    tj = T_AMB + 37.7 * p_ext
    check(tj <= 125, f"Q9 ile: {V_SUP_MAX:.0f} V x ({12:.0f} mA + kapı {1000*i_gate:.1f} mA) = {p_ext:.2f} W -> jonksiyon {tj:.0f} °C "
          f"({T_AMB:.0f} °C ortam)", "150 °C - 25 °C pay")
    say(f"      Q9 olmasaydı: {p_int:.2f} W -> {T_AMB + 37.7 * p_int:.0f} °C (sınırın üstünde): dış MOSFET bu yüzden şart")
    # ---- 3.3 external regulator MOSFET
    say("  3.3 Sayısal besleme: Q9 CSD18534Q5A + R91  [TI SLLSG20A 10.2.1; TI CSD18534Q5A: VGS(th) 1,5-2,3 V, Crss 6,5 pF, IGSS 100 nA]")
    r91, cg = val("R91"), val("C100")
    i_core = 0.018
    vth_min, vth_max, crss, igss = 1.5, 2.3, 6.5e-12, 100e-9
    vd = V_SUP_MAX - i_core * r91
    e18 = vth_max + vd * crss / (crss + cg) + 1.3 * igss * 1e6
    e19 = 6.5 - vth_min
    e20 = vd * crss / (crss + cg) + 1.3 * igss * 1e6
    check(e18 < 2.5, f"denklem 18: {vth_max} + {vd:.0f} V x Crss / (Crss + C100) + 1,3 x IGSS x 1 MΩ = {e18:.3f} V", "< 2,5 V")
    check(e19 < 5.5, f"denklem 19: VGCTRL(en çok) - VGS(th)(en az) = {e19:.1f} V = VREG'in en yüksek değeri", "< 5,5 V")
    check(e20 < 0.5, f"denklem 20: {e20:.3f} V", "< 0,5 V")
    p_r = i_core ** 2 * r91
    p_q = (vd - 4.0) * i_core
    check(p_r <= 0.6 and p_q <= 1.0, f"R91 {1000*p_r:.0f} mW, Q9 {p_q:.2f} W ({i_core*1000:.0f} mA) -> Q9 jonksiyonu "
          f"{T_AMB + 50 * p_q:.0f} °C (50 °C/W)", "R91 1 W'ın %60'ı; Q9 150 °C")
    v_min = 4.0 + 0.5 + 0.030 * r91
    check(v_min <= 30, f"bu düzen bara {v_min:.0f} V'un üstündeyken çalışır", "çalışma alt sınırı 36 V")
    check(V_FAULT <= 60, f"Q9 akaç gerilimi: akım yokken bara gerilimi, en çok {V_FAULT} V", "60 V; C99 + R91 hızlı sıçramaları süzer")
    # ---- 3.4 gate drive
    say("  3.4 Kapı sürme: MCF8329HS (1 A / 2 A) + CSD19532Q5B  [TI SLPS414B: Qg 62 nC, Qgd 8,7 nC, Crss 18 pF, VGS(th) >= 2,2 V]")
    rg = val("R31")
    i_on = (V_GVDD - 4.5) / (rg + 12.0)          # plateau about 4.5 V; driver pull-up about 12 Ohm at 1 A
    t_sw = 8.7e-9 / i_on
    dvdt = V_SUP_MAX / t_sw
    v_ind = 18e-12 * dvdt * (rg + 6.0)            # Miller current into the gate resistor + pull-down of the driver
    check(t_sw <= 100e-9, f"kapı direnci {rg:.0f} Ω: anahtarlama süresi ≈ {1e9*t_sw:.0f} ns, dV/dt ≈ {dvdt/1e9:.1f} V/ns", "<= 100 ns")
    check(v_ind < 2.2 * 0.6, f"karşı kolun kapısında dV/dt ile oluşan gerilim ≈ {v_ind:.2f} V", "eşik geriliminin %60'ı = 1,3 V")
    cb = val("C40")
    check(cb >= qg / 0.2 and val("C93") >= 10 * cb, f"bootstrap {1e6*cb:.0f} µF: kapı yükünde düşüş {1000*qg/cb:.0f} mV; "
          f"GVDD kondansatörü {1e6*val('C93'):.0f} µF = bootstrap'ın {val('C93')/cb:.0f} katı", ">= 10 kat [veri sayfası]")
    check(1000 * i_gate <= 15, f"kapıların ortalama akımı {1000*i_gate:.1f} mA ({F_PWM/1e3:.0f} kHz)")
    # ---- 3.5 current sensing
    say("  3.5 Akım ölçümü: tek şönt, entegre yükselteç  [TI SLLSG20A: kazanç 5/10/20/40, tam ölçek 1,5 V / (R x kazanç)]")
    rs, gain = val("R37"), 20
    i_fs = 1.5 / (rs * gain)
    check(i_fs >= 1.2 * I_PEAK, f"kazanç {gain}: tam ölçek ±{i_fs:.1f} A", f"{I_PEAK:.0f} A tepe akımın 1,2 katı")
    check(I_PEAK * rs <= 1.0, f"şönt gerilimi {I_PEAK:.0f} A'de {1000*I_PEAK*rs:.0f} mV", "SP / SN bacak sınırı ±1 V")
    # ---- 3.6 MOSFET heat
    say("  3.6 MOSFET ısısı ve soğutucu  [TI SLPS414B: RDS(on) 4,9 mΩ en çok, RθJC 0,8 °C/W, Qrr 249 nC]")
    rds_hot = 4.9e-3 * 1.7
    p_cond = I_PHASE ** 2 * rds_hot / 2            # sine current: each MOSFET of a leg carries it half the time
    i_avg = I_PHASE * math.sqrt(2) * 2 / math.pi
    p_sw = 0.5 * V_SUP_MAX * i_avg * 2 * t_sw * F_PWM / 2
    p_dt = 0.9 * i_avg * 2 * 200e-9 * F_PWM / 2
    p_rr = 249e-9 * V_SUP_MAX * F_PWM / 2
    p_fet = p_cond + p_sw + p_dt + p_rr
    n_via = 20
    r_via = 1.6e-3 / (385 * math.pi * (0.2e-3 ** 2 - 0.175e-3 ** 2))
    r_path = 0.8 + 2.0 + r_via / n_via + 0.6       # junction-case + spreading in the top copper + vias + insulating pad
    t_bar = 110 - p_fet * r_path
    r_hs = (t_bar - T_AMB) / (6 * p_fet)
    say(f"      MOSFET başına: iletim {p_cond:.2f} W + anahtarlama {p_sw:.2f} W + ölü zaman {p_dt:.2f} W + ters toparlanma {p_rr:.2f} W "
        f"= {p_fet:.2f} W; 6 adet {6*p_fet:.1f} W")
    say(f"      ısı yolu: jonksiyon -> ped 0,8 + bakırda yayılma 2,0 + {n_via} geçiş deliği {r_via/n_via:.1f} + yalıtkan ped 0,6 "
        f"= {r_path:.1f} °C/W -> jonksiyon, soğutucu çubuğundan {p_fet*r_path:.0f} °C sıcak")
    check(r_hs >= 2.0, f"gereken soğutucu: <= {r_hs:.1f} °C/W (jonksiyon 110 °C, ortam {T_AMB:.0f} °C)", "soğutucu gereksinimi")
    # ---- 3.7 bus and TVS
    say("  3.7 Bara ve TVS  [Vishay SMCJ48A 88394; Panasonic FS 1000 µF / 63 V: 2,99 A rms]")
    i_in = P_SHAFT / EFF / V_NOM
    i_in_low = P_SHAFT / EFF / 36.0
    i_rip = 0.6 * I_PHASE
    check(i_rip <= 0.8 * 4 * 2.99, f"bara kondansatörlerinin dalgalanma akımı ≈ {i_rip:.1f} A rms", f"4 x 2,99 A'in %80'i = {0.8*4*2.99:.1f} A")
    check(48.0 >= V_SUP_MAX and 53.3 > V_SUP_MAX, f"TVS çalışma gerilimi 48 V >= en yüksek besleme {V_SUP_MAX:.0f} V")
    check(V_SURGE <= 100, f"TVS kırpma gerilimi {V_SURGE} V", "100 V'luk MOSFET'ler ve bara seramikleri")
    say(f"      giriş akımı 500 W milde: {i_in:.1f} A (40 V), {i_in_low:.1f} A (36 V)")
    say("      KARTTA SİGORTA YOKTUR: besleme hattına 20 A, >= 60 V DC anmalı, kesme kapasitesi >= 1 kA sigorta konmalıdır.")
    check(24.0 >= i_in_low * 1.2, f"giriş klemensi MKDS 3 (24 A) >= {i_in_low:.1f} A x 1,2")
    # ---- 3.8 reverse polarity protection
    say("  3.8 Ters besleme koruması - ideal diyot LM5050-1 + IPT015N10N5  [TI SNVS629F, Infineon Rev 2.4]")
    rq = 1.5e-3 * 2.3
    p_q7 = i_in_low ** 2 * rq
    check(T_AMB + 50 * p_q7 <= 125, f"Q7 ısısı: {i_in_low:.1f} A'de en çok {p_q7:.2f} W -> jonksiyon {T_AMB + 50*p_q7:.0f} °C (50 °C/W kart bakırı)", "150 °C - 25 °C pay")
    check(V_REV_HOT <= 100, f"ters besleme, bara kondansatörleri {V_SUP_MAX:.0f} V doluyken: Q7, U7, C79, D15-D17 üzerinde {V_REV_HOT:.0f} V", "100 V")
    # ---- 3.9 control inputs
    say("  3.9 Kumanda girişleri  [TI SLLSG20A: VIH 2,2 V, VIL 0,8 V, analog tam ölçek 3,0 V, bacak sınırı 6 V]")
    vf = 0.30
    r_s, r_pd = val("R67"), val("R68")
    v_hi = (V_AVDD[0] - vf - 0.02) * r_pd / (val("R66") + r_s + r_pd)
    check(v_hi >= 2.2 + 0.2, f"START / YÖN kapalıyken bacak gerilimi en az {v_hi:.2f} V", "VIH 2,2 V + 0,2 V pay")
    i_f = (V_FIELD - V_AVDD[1] - 0.9) / val("R64")
    i_load = V_AVDD[0] / val("R3") + V_AVDD[0] / 12e3
    check(i_f <= 0.9 * i_load * 2 and V_AVDD[2] + 0.9 <= 6.0, f"uca +{V_FIELD:.0f} V gelirse kıskaçtan AVDD'ye {1000*i_f:.2f} mA akar "
          f"(AVDD'nin kendi yükü ≈ {1000*i_load:.1f} mA + entegre); bacak en çok {V_AVDD[2] + 0.9:.1f} V", "6 V")
    v_top = V_AVDD[1] - vf - 0.3e-3 * val("R69")
    check(2.7 <= v_top <= 3.05, f"pot üst ucu ≈ {v_top:.2f} V: en yüksek komut tam ölçeğin %{100*v_top/3.0:.0f}'i", "2,7 ... 3,05 V")
    err = (2500 + val("R64")) / val("R65")
    check(err <= 0.03, f"R65 (pot kopma güvenliği) komutu en çok %{100*err:.1f} düşürür", "%3")
    v_lo = V_AVDD[2] * val("R100") / (val("R98") + val("R100"))
    check(v_lo <= 0.8 - 0.3, f"DRVOFF: termik anahtar kapalıyken {v_lo:.2f} V, açıkken {V_AVDD[1]} V", "VIL 0,8 V - 0,3 V pay")
    # ---- 3.10 brake chopper (not populated)
    say("  3.10 Fren devresi (takılmaz; takılırsa)  [TI TL431B: 2,495 V %0,5; TI TL331: giriş kayması 9 mV; Vishay 28730, 63826]")
    ratio = (val("R1") + val("R2")) / val("R2")
    v_on = 2.495 * ratio
    rsrc = val("R1") * val("R2") / (val("R1") + val("R2")) + val("R89")
    hyst = 12.0 * rsrc / val("R88") * ratio
    tol = 0.005 + 0.002 + 0.009 / 2.495
    on_min, on_max = v_on * (1 - tol), v_on * (1 + tol) + 2.5 * rsrc / val("R88") * ratio
    off_min = on_min - hyst
    check(off_min >= V_SUP_MAX + 0.3, f"fren {v_on:.2f} V'ta açılır ({on_min:.1f} ... {on_max:.1f} V), en erken {off_min:.1f} V'ta kapanır "
          f"(histerezis {hyst:.2f} V)", f"besleme en çok {V_SUP_MAX:.0f} V: fren beslemede açık kalmamalı")
    check(on_max <= V_OV - 1.0, f"fren eşiği denetleyicinin {V_OV:.0f} V aşırı gerilim ayarının altında")
    rb = 1 / (1 / val("R80") + 1 / val("R81"))
    check(v_on ** 2 / rb >= P_SHAFT / EFF, f"fren gücü {v_on:.0f} V'ta {v_on**2/rb:.0f} W ({v_on/rb:.1f} A)", f"motorun elektrik gücü {P_SHAFT/EFF:.0f} W")
    f_max = (v_on / rb) / (4 * 4e-3 * hyst)
    check(f_max <= 2500, f"fren anahtarlama frekansı en çok ≈ {f_max:.0f} Hz (4000 µF, histerezis {hyst:.2f} V)", "2,5 kHz (Q8 anahtarlama kaybı)")
    check(12.6 / val("R87") <= 6e-3, f"R87 üstünden karşılaştırıcı çıkışına {1000*12.6/val('R87'):.1f} mA", "TL331 çıkışı en az 6 mA çeker")


# ---------------------------------------------------------------- 4. function
U1_PINS = {   # pin name -> package pin number  [TI SLLSG20A table 5-1, checked against the EVM schematic SLVUDK0]
    "DGND": "1", "VREG": "2", "GCTRL": "3", "GND": "4", "PVDD": "5", "CPL": "6", "CPH": "7", "GVDD": "8",
    "BSTA": "9", "SHA": "10", "GHA": "11", "GLA": "12", "BSTB": "13", "SHB": "14", "GHB": "15", "GLB": "16",
    "BSTC": "17", "SHC": "18", "GHC": "19", "GLC": "20", "LSS": "21", "SP": "22", "SN": "23", "DRVOFF": "24",
    "AGND": "25", "AVDD": "26", "SPEED/WAKE": "27", "FG": "28", "SDA": "29", "SCL": "30", "DIR": "31",
    "EXT_CLK": "32", "SPEED_ANA": "33", "BRAKE": "34", "nFAULT": "35", "DVDD": "36", "EP": "37"}
OTHER_PINS = {"U7": {"VS": "1", "GND": "2", "OFF": "3", "IN": "4", "GATE": "5", "OUT": "6"},       # LM5050-1 TSOT-6
              "U10": {"-": "1", "V-": "2", "+": "3", "~": "4", "V+": "5"},                          # TL331 DBV
              "U9": {"K": "1", "REF": "2", "A": "3"}}                                               # TL431 DBZ


def link(a, b, kind):
    """references of the two-pin parts of a kind (R, C, D ...) connected between nets a and b"""
    return [p["ref"] for p in D.PARTS if p["ref"].startswith(kind) and len(p["pins"]) == 2
            and set(p["pins"].values()) == {a, b}]


def function():
    say()
    say("4. ÇALIŞMA MANTIĞI - DEVRE UYUMU")
    pins = {q["name"]: q["number"] for q in sexpr.symbol_pins(sexpr.load_symbol(BY["U1"]["sym"]))}
    bad = {k: (pins.get(k), v) for k, v in U1_PINS.items() if pins.get(k) != v}
    check(not bad and len(pins) == 37, "U1 simgesinin 37 bacağı veri sayfasındaki bacak numaralarıyla aynı" + (f": {bad}" if bad else ""))
    for ref, tab in OTHER_PINS.items():
        ps = {q["name"]: q["number"] for q in sexpr.symbol_pins(sexpr.load_symbol(BY[ref]["sym"]))}
        check(all(ps.get(k) == v for k, v in tab.items()), f"{ref} ({BY[ref]['value']}) bacak numaraları veri sayfasıyla aynı")
    fets = sexpr.symbol_pins(sexpr.load_symbol(D.NFET8))
    check({(q["name"], q["number"]) for q in fets} == {("S", "1"), ("S", "2"), ("S", "3"), ("G", "4"), ("D", "5")},
          "5 x 6 mm MOSFET simgesi: 1-3 kaynak, 4 kapı, 5 akaç (TI Q5A / Q5B ve Infineon TDSON-8 ile aynı)")
    # power path
    ok = (net("J1", "2") == "VIN" and net("J1", "1") == "GND" and net("Q7", "S") == "VIN" and net("Q7", "D") == "VBUS"
          and net("D1", "K") == "VBUS" and net("D1", "A") == "GND" and all(net(f"C{i}", "1") == "VBUS" for i in range(1, 5)))
    check(ok, "güç yolu: J1(+) -> Q7 (kaynak girişte, akaç barada) -> VBUS; TVS katodu barada; 4 bara kondansatörünün (+) ucu barada")
    ok = (net("U7", "IN") == "VIN" and net("U7", "OUT") == "VBUS" and net("U7", "GATE") == net("Q7", "G") and net("U7", "OFF") == net("U7", "GND")
          and net("D16", "A") == net("U7", "GND") and net("D16", "K") == "GND" and net("D15", "K") == "VIN" and net("D17", "K") == "VBUS")
    check(ok, "ideal diyot: U7 girişi Q7 kaynağında, çıkışı barada, kapıyı U7 sürer; U7'nin GND'si D16 üzerinden; D15, D17 yerinde")
    front = sorted(p["ref"] for p in D.PARTS if "VIN" in p["pins"].values())
    check(front == ["C80", "D15", "J1", "Q7", "U7"], f"ters beslemede akım yolu yok: girişte yalnız {front} var (kutuplu parça yok)")
    # controller supplies
    ok = (link("VBUS", "PVDD", "R") == ["R90"] and sorted(link("PVDD", "GND", "C")) == ["C90", "C91"] and net("D22", "K") == "PVDD"
          and BY["U1"]["pins"]["PVDD"] == "PVDD" and net("D22", "A") == "GND"
          and link("CPH", "CPL", "C") == ["C92"] and link("GVDD", "GND", "C") == ["C93"] and link("AVDD", "GND", "C") == ["C94"]
          and link("DVDD", "GND", "C") == ["C96"] and link("VREG", "GND", "C") == ["C97"])
    check(ok, "denetleyici beslemeleri: PVDD (R90, C90, C91, D22), yük pompası C92, GVDD C93, AVDD C94, DVDD C96, VREG C97")
    ok = (net("Q9", "G") == "GCTRL" and net("Q9", "S") == "VREG" and net("Q9", "D") == "VREG_D" and link("VBUS", "VREG_D", "R") == ["R91"]
          and link("GCTRL", "GND", "C") == ["C100"] and not [p for p in D.PARTS if p["sym"] == "Device:R" and "GCTRL" in p["pins"].values()])
    check(ok, "VREG: Q9 kapısı GCTRL'de (başka yük yok - bacak > 1 MΩ ister), kaynağı VREG'de, akacı R91 üzerinden barada")
    check(all(BY["U1"]["pins"][k] == "GND" for k in ("DGND", "GND", "AGND", "EP", "EXT_CLK")),
          "denetleyicinin üç toprak bacağı ve açık pedi GND'de; kullanılmayan EXT_CLK girişi GND'de")
    # bridge
    for k, ph in enumerate("UVW"):
        x = D.IC_PH[ph]
        qh, ql = f"Q{2*k+1}", f"Q{2*k+2}"
        rb, cb = 30 + 10 * k, 40 + 10 * k
        u = BY["U1"]["pins"]
        ok = (net(qh, "D") == "VBUS" and net(qh, "S") == f"PH_{ph}" and net(ql, "D") == f"PH_{ph}" and net(ql, "S") == "LSS"
              and net(f"J{2+k}", "1") == f"PH_{ph}" and net(f"J{2+k}", "2") == f"PH_{ph}")
        check(ok, f"faz {ph}: {qh} bara ile motor ucu arasında, {ql} motor ucu ile alt bara (LSS) arasında; klemens fazda")
        ok = (u[f"GH{x}"] == f"GH_{ph}" and link(f"GH_{ph}", net(qh, "G"), "R") == [f"R{rb+1}"]
              and u[f"GL{x}"] == f"GL_{ph}" and link(f"GL_{ph}", net(ql, "G"), "R") == [f"R{rb+3}"]
              and link(net(qh, "G"), f"PH_{ph}", "R") == [f"R{rb+2}"] and link(net(ql, "G"), "LSS", "R") == [f"R{rb+4}"])
        check(ok, f"faz {ph}: kapılar denetleyicinin {x} fazından birer dirençle sürülür; kapı-kaynak dirençleri yerinde")
        ok = (u[f"SH{x}"] == f"SH_{ph}" and BY[f"NT{k+1}"]["pins"] == {"1": f"PH_{ph}", "2": f"SH_{ph}"}
              and u[f"BST{x}"] == f"BST_{ph}" and link(f"BST_{ph}", f"SH_{ph}", "C") == [f"C{cb}"])
        check(ok, f"faz {ph}: SH{x} bacağı anahtarlama düğümüne Kelvin ucuyla (NT{k+1}) bağlı; bootstrap kondansatörü BST{x}-SH{x} arasında")
        ok = sorted(link("VBUS", "GND", "C")).count(f"C{cb+3}") == 1 and f"C{cb+6}" in link("VBUS", "GND", "C") and f"C{cb+4}" in link("VBUS", "GND", "C")
        check(ok, f"faz {ph}: baraya 2 x 2,2 µF + 100 nF seramik (C{cb+3}, C{cb+6}, C{cb+4})")
    # single shunt
    ok = (BY["R37"]["pins"] == {"1": "LSS", "2": "GND"} and BY["NT4"]["pins"] == {"1": "LSS", "2": "ISP"}
          and BY["NT5"]["pins"] == {"1": "GND", "2": "ISN"} and link("ISP", "SP", "R") == ["R35"] and link("ISN", "SN", "R") == ["R36"]
          and BY["U1"]["pins"]["SP"] == "SP" and BY["U1"]["pins"]["SN"] == "SN" and BY["U1"]["pins"]["LSS"] == "LSS")
    check(ok, "akım ölçümü: şönt alt bara ile GND arasında; SP şöntün alt bara ucuna, SN GND ucuna Kelvin uçlarıyla bağlı; LSS bacağı alt barada")
    # control inputs
    ok = (net("D13", "A") == "AVDD" and net("D13", "K") == "POT_VS" and link("POT_VS", "POT_REF", "R") == ["R69"]
          and link("POT_IN", "SPEED_ANA", "R") == ["R64"] and BY["U1"]["pins"]["SPEED_ANA"] == "SPEED_ANA"
          and link("SPEED_ANA", "GND", "R") == ["R65"] and BY["D14"]["pins"] == {"1": "GND", "2": "AVDD", "3": "SPEED_ANA"})
    check(ok, "hız girişi: pot üst ucu D13 + R69 üzerinden, orta uç R64 ile SPEED_ANA'ya; R65 kopma güvenliği; D14 kıskaç")
    ok = (link("START_T", "SPEED_WAKE", "R") == ["R67"] and link("SPEED_WAKE", "GND", "R") == ["R68"] and link("DIR_T", "DIR", "R") == ["R60"]
          and link("DIR", "GND", "R") == ["R61"] and link("POT_VS", "CTL_V", "R") == ["R66"]
          and BY["D11"]["pins"]["3"] == "SPEED_WAKE" and BY["D12"]["pins"]["3"] == "DIR")
    check(ok, "START -> SPEED/WAKE, YÖN -> DIR: seri direnç, çekme direnci (açıkken düşük = dur), kıskaç; kontak beslemesi R66 üzerinden")
    ok = (BY["J7"]["pins"] == {"1": "POT_REF", "2": "POT_IN", "3": "GND"}
          and BY["J8"]["pins"] == {"1": "CTL_V", "2": "START_T", "3": "DIR_T", "4": "GND"}
          and BY["J5"]["pins"] == {"1": "AVDD", "2": "SDA", "3": "SCL", "4": "GND"}
          and BY["U1"]["pins"]["SDA"] == "SDA" and BY["U1"]["pins"]["SCL"] == "SCL")
    check(ok, "klemens sıraları: J7 = pot üst ucu / orta uç / GND, J8 = V+ / START / YÖN / GND, J5 = 3V3 / SDA / SCL / GND")
    ok = (BY["D2"]["pins"] == {"1": "GND", "2": "LED_PWR"} and link("AVDD", "LED_PWR", "R") == ["R3"]
          and BY["D4"]["pins"] == {"1": "NFAULT", "2": "LED_FLT"} and link("AVDD", "LED_FLT", "R") == ["R12"])
    check(ok, "LED'ler: güç LED'i AVDD -> R3 -> anot, katot GND; hata LED'i AVDD -> R12 -> anot, katot nFAULT")
    ok = (link("AVDD", "DRVOFF", "R") == ["R98"] and link("DRVOFF_T", "DRVOFF", "R") == ["R100"] and link("DRVOFF_T", "GND", "R") == ["R99"]
          and net("J9", "1") == "DRVOFF_T" and net("J9", "2") == "GND")
    check(ok, "DRVOFF: R98 yukarı çeker (anahtar açılınca ya da kablo kopunca sürücü kapanır), R99 anahtar yokken GND'ye bağlar")
    ok = (link("AVDD", "FG", "R") == ["R92"] and link("AVDD", "NFAULT", "R") == ["R93"] and link("AVDD", "SDA", "R") == ["R94"]
          and link("AVDD", "SCL", "R") == ["R95"] and link("BRAKE", "GND", "R") == ["R96"] and net("D4", "1") == "NFAULT")
    check(ok, "FG, nFAULT, SDA, SCL çekme dirençleri AVDD'ye; BRAKE 10 kΩ ile GND'de; hata LED'i nFAULT düşükken yanar")
    # brake chopper wiring (pads only)
    ok = (sorted(link("VBUS", "BRK_SW", "R")) == ["R80", "R81"] and net("D21", "K") == "VBUS" and net("D21", "A") == "BRK_SW"
          and net("Q8", "D") == "BRK_SW" and net("Q8", "S") == "GND" and net("U10", "+") == "BRK_P" and net("U10", "-") == "BRK_REF"
          and net("U9", "K") == "BRK_REF" and net("U9", "REF") == "BRK_REF" and link("BRK_P", "BRK_GD", "R") == ["R88"]
          and link("BRK_12", "BRK_GD", "R") == ["R87"] and link("BRK_GD", "BRK_G", "R") == ["R82"] and net("Q8", "G") == "BRK_G"
          and link("BRK_G", "GND", "R") == ["R83"] and link("VBUS", "BRK_DIV", "R") == ["R1"] and link("BRK_DIV", "GND", "R") == ["R2"]
          and link("BRK_DIV", "BRK_P", "R") == ["R89"] and link("VBUS", "BRK_12", "R") == ["R85"] and net("D23", "K") == "BRK_12"
          and net("D23", "A") == "GND" and link("BRK_12", "BRK_REF", "R") == ["R86"] and net("U9", "A") == "GND"
          and net("U10", "V+") == "BRK_12" and net("U10", "V-") == "GND" and net("U10", "~") == "BRK_GD")
    check(ok, "fren devresi (takılmaz): bara yükselince karşılaştırıcının + girişi referansı geçer, çıkış serbest kalır, R87 kapıyı açar; "
              "R88 pozitif geri besleme (histerezis); D21 dirençlere ters paralel")
    dnp = sorted(p["ref"] for p in D.PARTS if "dnp" in p["fields"])
    brake = [r for r in dnp if BY[r]["fields"]["dnp"] == D.DNP_BRK]
    check(len(brake) == 19 and not [p for p in D.PARTS if fitted(p) and any(n.startswith("BRK_") for n in p["pins"].values())],
          f"fren devresinin {len(brake)} parçasının tamamı 'takılmaz' işaretli; takılan hiçbir parça fren ağlarına bağlı değil")


def main():
    say(f"TASARIM DENETİM RAPORU - {D.TITLE}  (Rev {D.REV}, {D.DATE})")
    say()
    erc()
    stress()
    blocks()
    function()
    say()
    say(f"SONUÇ: {len(fails)} hata, {len(warns)} uyarı")
    text = "\n".join(out) + "\n"
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

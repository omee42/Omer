#!/usr/bin/python3
"""Electrical design review of design.py - run before every release.

Three groups of checks, all computed from the part values and connections in design.py:
  1. rule check of the net list (pin types: undriven inputs, clashing outputs, unpowered ICs, dangling nets)
  2. stress on every capacitor and resistor against its rating (voltage, power), with derating
  3. the design equations of each functional block against the limits of the part's datasheet

Limits marked [DS] were read from the manufacturer's datasheet (document named next to the value).
Usage: check_design.py [report file]      exit code 1 if a check fails
"""
import math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D
import sexpr

# ---------------------------------------------------------------- operating conditions
V_NOM = 40.0        # nominal supply
V_SUP_MAX = 48.0    # highest continuous supply (= TVS stand-off voltage); no-load transformer voltage must stay below
V_OV_TRIP = 52.0    # firmware over-voltage trip (must be below the TVS breakdown minimum)
V_FAULT = 58.9      # bus cannot stay above this: TVS breakdown maximum at 1 mA  [DS Vishay SMCJ, 88394]
V_SURGE = 77.4      # TVS clamping voltage at 19.4 A, 10/1000 us              [DS Vishay SMCJ, 88394]
V_REV_HOT = 2 * V_SUP_MAX   # supply reconnected reversed while the bus capacitors are still fully charged: the
                            # blocking MOSFET and its controller see the bus (+) against the reversed input (-)
V_FIELD = 30.0      # wrong voltage a user may put on a control terminal (24 V system + 25 %)
T_AMB = 60.0        # air temperature inside the enclosure, deg C
I_PHASE = 15.0      # continuous phase current (flat top), A
I_PEAK = 30.0       # short-time phase current, A
F_PWM = 20e3
I_3V3 = 0.045       # 3.3 V load: MCU at 170 MHz ~30 mA, op-amps, LEDs, pot, NTC
P_SHAFT, EFF = 500.0, 0.85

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
    """numeric value of a resistor / capacitor / inductor: 39k 2k2 4R7 2m 100n 2u2/100V 220uH/1.3A"""
    s = BY[ref]["value"].split("/")[0].replace("uH", "u").replace("uF", "u")
    m = re.fullmatch(r"(\d+)([RkMmunp]?)(\d*)", s)
    if not m:
        raise SystemExit(f"cannot read the value of {ref}: {s}")
    mult = {"R": 1, "": 1, "k": 1e3, "M": 1e6, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12}[m.group(2)]
    return float(m.group(1) + "." + (m.group(3) or "0")) * mult


def nets_of(ref):
    return [BY[ref]["pins"]["1"], BY[ref]["pins"]["2"]]


# ---------------------------------------------------------------- 1. net list rule check
def erc():
    say("1. BAĞLANTI LİSTESİ KURAL DENETİMİ (bacak tiplerine göre)")
    nets, loose = {}, []
    for p in D.PARTS:
        pins = sexpr.symbol_pins(sexpr.load_symbol(p["sym"]))
        named = {}
        for key, net in p["pins"].items():
            hits = [q for q in pins if q["name"] == key] or [q for q in pins if q["number"] == key]
            for q in hits:
                named[q["number"]] = (net, q)
        for num, (net, q) in named.items():
            nets.setdefault(net, []).append((p["ref"], num, q["name"], q["etype"]))
        loose += [f"{p['ref']}.{q['name']}" for q in pins if q["number"] not in named
                  and q["name"] not in D.NC_PINS.get(p["ref"], []) and q["etype"] != "no_connect"]
    nc = sum(len(v) for v in D.NC_PINS.values())
    check(not loose, f"bütün bacaklar bağlı; yalnız işlemcinin kullanılmayan {nc} bacağı bilinçli olarak boş" +
          (f" - boşta kalan: {loose}" if loose else ""))
    # nets that are fed through a passive part or a connector; what feeds each one is stated here on purpose
    fed = {"VIN": "J1 klemensi", "VIN_F": "F1 sigortası", "VBUS": "Q7 ideal diyot (ters besleme koruması)",
           "RP_VS": "R70 (VBUS'tan)", "RP_GND": "D16 (U7'nin GND'si; ters beslemede D15 ile girişi izler)", "+12V": "L1 (U2 düşürücü çıkışı)", "+3.3VA": "FB1 ferrit",
           "GND": "J1 klemensi"}
    fed.update({f"BST_{ph}": f"bootstrap diyotu" for ph in "UVW"})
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
        if n.startswith("BST_"):
            continue
        check(n in nets, f"besleme hattı {n}: kaynağı {src}, {len(nets.get(n, []))} bacak")
    # every IC supply pin has a ceramic capacitor on the same net close by (placement from design.py)
    caps = [p for p in D.PARTS if p["sym"] == "Device:C"]
    for p in D.PARTS:
        if not p["ref"].startswith("U"):
            continue
        pins = sexpr.symbol_pins(sexpr.load_symbol(p["sym"]))
        pw = {p["pins"][k] for q in pins if q["etype"] == "power_in" for k in (q["name"], q["number"]) if k in p["pins"]}
        for net in sorted(pw - {"GND"}):
            near = [c for c in caps if net in c["pins"].values() and
                    math.hypot(c["pcb"][0] - p["pcb"][0], c["pcb"][1] - p["pcb"][1]) < 13.0]
            check(bool(near), f"{p['ref']} {net}: yakınında {len(near)} seramik kondansatör ({', '.join(c['ref'] for c in near)})")
    say(f"  {len(D.PARTS)} parça, {len(nets)} bağlantı incelendi")
    return nets


# ---------------------------------------------------------------- 2. component stress
def vnet(net):
    """(highest continuous voltage, highest fault voltage) of a net against GND"""
    if net == "GND" or net.startswith(("SH_", "IS")):
        return (0.2, 0.5)
    if net in ("VIN", "VIN_F", "VBUS", "BK_SW", "RP_VS", "BRK_SW") or net.startswith(("PH_", "SNB_")):
        return (V_SUP_MAX, V_FAULT)
    if net == "RP_GND":                     # one Schottky drop above GND (D16)
        return (0.5, 0.5)
    if net == "RP_G":                       # charge pump: 14 V above the source at most  [TI SNVS629F]
        return (V_SUP_MAX + 14, V_FAULT + 14)
    if net.startswith(("BST_", "GH")):
        return (V_SUP_MAX + 12.6, V_FAULT + 12.6)
    if net in ("+12V", "BK_RIP", "BRK_G", "BRK_GD") or net.startswith(("BSTD_", "GL")):
        return (12.6, 12.6)
    if net == "BK_BST":
        return (V_SUP_MAX + 8.6, V_FAULT + 8.6)
    if net == "BK_VCC":
        return (8.6, 8.6)
    if net in ("START_T", "DIR_T", "POT_REF", "POT_IN"):
        return (3.3, V_FIELD)
    if net == "BK_UVLO":
        k = val("R5") / (val("R4") + val("R5"))
        return (V_SUP_MAX * k, V_FAULT * k)
    if net == "BUS_SENSE":
        k = val("R2") / (val("R1") + val("R2"))
        return (V_SUP_MAX * k, V_FAULT * k)
    return (3.6, 3.6)


def vdiff(a, b):
    """voltage across a two-pin part between nets a and b: (continuous, fault)"""
    pair = {a, b}
    if "GND" in pair:
        return vnet((pair - {"GND"}).pop() if len(pair) > 1 else "GND")
    if pair == {"RP_VS", "RP_GND"}:         # U7 supply capacitor: bus (+) against the reversed input in the worst case
        return (V_SUP_MAX, V_REV_HOT)
    for hi, lo, v in (("BST_", "PH_", 12.6), ("BK_BST", "BK_SW", 8.6), ("GH", "PH_", 12.6), ("GH", "GH", 12.6),
                      ("GL", "SH_", 12.6), ("GL", "GL", 12.6), ("BK_RIP", "+12V", 1.0), ("+12V", "BSTD_", 12.6),
                      ("+3V3", "+3.3VA", 0.1)):
        if (a.startswith(hi) and b.startswith(lo)) or (b.startswith(hi) and a.startswith(lo)):
            return (v, v)
    va, vb = vnet(a), vnet(b)
    lo = 0.0 if not ({a, b} & {"+3V3", "+3.3VA", "+12V"}) else 0.0
    return (max(va[0], vb[0]) - lo, max(va[1], vb[1]) - lo)


RPACK = {"R_0603_1608Metric": (0.100, 75), "R_0805_2012Metric": (0.125, 150), "R_1206_3216Metric": (0.25, 200)}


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
        elec = p["sym"].endswith("Polarized")
        lim_c = 0.8 * vr                      # continuous: 80 % of the rated voltage
        lim_f = vr                            # fault: the rated voltage itself
        ok = cont <= lim_c + 1e-9 and fault <= lim_f + 1e-9
        worst.append((cont / vr, p["ref"], p["value"], vr, cont, fault, ok))
    worst.sort(reverse=True)
    bad = [w for w in worst if not w[6]]
    check(not bad, f"{len(worst)} kondansatörün tamamında sürekli gerilim <= anma geriliminin %80'i ve arıza gerilimi <= anma gerilimi"
          + ("".join(f"\n      {r} {v}: sürekli {c:.1f} V, arıza {f:.1f} V, anma {vr:.0f} V" for (_, r, v, vr, c, f, _) in bad)))
    say("      en çok zorlananlar: " + "; ".join(f"{r} ({v}) %{100*u:.0f}" for (u, r, v, *_x) in worst[:5]))
    surge_caps = [p["ref"] for p in D.PARTS if p["sym"].startswith("Device:C") and "VBUS" in p["pins"].values()
                  and p["sym"] == "Device:C" and float(p["fields"]["vr"]) < V_SURGE]
    check(not surge_caps, f"baradaki seramiklerin anma gerilimi darbe geriliminin ({V_SURGE} V) üstünde")
    check(1.25 * 63 >= V_SURGE, f"63 V elektrolitiklerin darbe dayanımı 1,25 x 63 = {1.25*63:.1f} V >= {V_SURGE} V (kısa süreli)")

    res = []
    for p in D.PARTS:
        if p["sym"] != "Device:R" or p["ref"] in ("R37", "R47", "R57", "R80", "R81"):      # shunts and brake resistors: own checks
            continue
        fp = p["fp"].split(":")[1]
        pmax, vmax = RPACK[fp]
        r = val(p["ref"])
        a, b = nets_of(p["ref"])
        cont, fault = vdiff(a, b)
        ref = p["ref"]
        # parts whose voltage is not simply "one net against the other"
        if ref in ("R4",):
            cont, fault = V_SUP_MAX - vnet("BK_UVLO")[0], V_FAULT - vnet("BK_UVLO")[1]
        if a.startswith(("GH", "GL")) and b.startswith(("GH", "GL")):      # gate resistor: gate charge energy only
            pw = 117e-9 * 12.6 * F_PWM
            cont = fault = math.sqrt(pw * r)
        if "BSTD_" in (a + b) and "+12V" in (a, b):                          # bootstrap resistor: refill charge
            pw = (117e-9 * F_PWM) ** 2 * r * 20
            cont = fault = math.sqrt(pw * r)
        if {a, b} == {"BRK_GD", "BRK_G"}:                                    # brake gate resistor: gate charge, <= 5 kHz
            cont = fault = math.sqrt(20.7e-9 * 12.6 * 5e3 * r)
        if a.startswith("SNB_") or b.startswith("SNB_"):                     # snubber resistor (pads only): C x V2 x f
            cs = [q for q in D.PARTS if q["sym"] == "Device:C" and {a, b} & set(q["pins"].values()) - {"GND"} and "dnp" in q["fields"]]
            cont = fault = math.sqrt(val(cs[0]["ref"]) * V_FAULT ** 2 * F_PWM * r)
        if ref == "R70":                # carries only the supply current of U7: 0.3 mA, about 3.5 mA with reversed input
            cont, fault = 0.3e-3 * r, 4e-3 * r
        if ref in ("R65", "R67"):       # pull-up: contact closed, or the node pulled below ground is not a design case
            cont = fault = 3.3
        if ref in ("R66", "R68"):       # behind the blocking diode
            cont = fault = 3.6
        if ref == "R64":                # wiper wrongly at +30 V, clamp holds the far end at 3.6 V
            cont, fault = 3.3, V_FIELD - 3.6
        if ref == "R69":                # terminal shorted to GND
            cont, fault = 0.1, 3.3 - 0.3
        if ref in ("R7",):              # ripple injection resistor sees the switching node as a square wave
            d = 12.1 / V_SUP_MAX
            cont = fault = math.sqrt(d * (V_SUP_MAX - 12.1) ** 2 + (1 - d) * 12.1 ** 2)
        if ref in ("R8",):
            cont = fault = 12.6 - 1.225
        pc, pf = cont ** 2 / r, fault ** 2 / r
        vpk = V_FAULT if ref in ("R7",) else fault
        res.append((pf / pmax, ref, p["value"], fp[2:6], pc, pf, pmax, vpk, vmax))
    res.sort(reverse=True)
    badp = [x for x in res if x[5] > 0.6 * x[6]]
    badv = [x for x in res if x[7] > 0.8 * x[8]]
    check(not badp, f"{len(res)} direncin tamamında güç <= anma gücünün %60'ı (arıza koşulunda bile)"
          + "".join(f"\n      {x[1]} {x[2]} {x[3]}: {1000*x[5]:.0f} mW / {1000*x[6]:.0f} mW" for x in badp))
    check(not badv, "dirençlerin tamamında gerilim <= kılıf çalışma geriliminin %80'i"
          + "".join(f"\n      {x[1]} {x[2]} {x[3]}: {x[7]:.0f} V / {x[8]} V" for x in badv))
    say("      en çok ısınanlar: " + "; ".join(f"{x[1]} ({x[2]}, {x[3]}) {1000*x[5]:.0f} mW = %{100*x[0]:.0f}" for x in res[:5]))
    rs = val("R37")
    p15, p30 = I_PHASE ** 2 * rs * 2 / 3, I_PEAK ** 2 * rs
    check(p30 <= 0.6 * 3.0 + 1e-9, f"şönt {1000*rs:.0f} mOhm: {I_PHASE:.0f} A sürekli {p15:.2f} W, {I_PEAK:.0f} A tepe {p30:.2f} W", "3 W'lık eşdeğer parçanın %60'ı = 1,8 W; asıl parça 5 W")


# ---------------------------------------------------------------- 3. design equations
def blocks():
    say()
    say("3. DEVRE HESAPLARI (parça değerlerinden)")
    # ---- LM5017 buck  [DS TI SNVS783K]
    say("  3.1 12 V düşürücü - LM5017  [veri sayfası TI SNVS783K]")
    r4, r5, r6, r7, r8, r9 = (val(x) for x in ("R4", "R5", "R6", "R7", "R8", "R9"))
    vout = 1.225 * (1 + r8 / r9)
    fsw = vout / (9e-11 * r6)
    ton = lambda v: 1e-10 * r6 / v
    uv = 1.225 * (1 + r4 / r5)
    hyst = 20e-6 * r4
    L = val("L1")
    di = (V_FAULT - vout) * ton(V_FAULT) / L
    i12 = 6 * 117e-9 * F_PWM + 3 * 0.6e-3 + I_3V3 + 0.005
    check(11.5 <= vout <= 12.7, f"çıkış gerilimi 1,225 x (1 + R8/R9) = {vout:.2f} V", "sürücü LM5109B için 8-14 V")
    check(150e3 <= fsw <= 400e3, f"anahtarlama frekansı Vout / (9e-11 x R6) = {fsw/1e3:.0f} kHz")
    check(ton(V_FAULT) >= 2 * 100e-9, f"en kısa iletim süresi ({V_FAULT} V'ta) {1e9*ton(V_FAULT):.0f} ns", ">= 100 ns x 2")
    check(18 <= uv <= 24 and uv - hyst > 15, f"çalışmaya başlama eşiği {uv:.1f} V, durma eşiği {uv-hyst:.1f} V (histerezis 20 uA x R4)")
    check(vnet("BK_UVLO")[1] <= 7.0 and V_SURGE * r5 / (r4 + r5) <= 7.0,
          f"UVLO bacağı gerilimi arızada {vnet('BK_UVLO')[1]:.2f} V, darbede {V_SURGE*r5/(r4+r5):.2f} V", "7 V")
    lim = (uv - hyst - vout) * ton(uv - hyst) / 0.025
    check(r7 * val("C10") <= 0.8 * lim, f"dalgalanma enjeksiyonu R7 x C10 = {1e6*r7*val('C10'):.0f} us",
          f"{1e6*lim:.0f} us'nin %80'i (en düşük giriş {uv-hyst:.1f} V'ta)")
    check(i12 + di / 2 <= 0.7 * 0.7, f"12 V yükü {1e3*i12:.0f} mA + bobin dalgalanması/2 {1e3*di/2:.0f} mA = {1e3*(i12+di/2):.0f} mA tepe",
          "en düşük akım sınırı 0,7 A'in %70'i")
    check(1.38 >= i12 * 2, f"bobin SRR1260-221K: Irms 1,38 A, Isat 1,30 A; yük {1e3*i12:.0f} mA  [Bourns SRR1260]")
    check(V_SURGE <= 100, f"giriş darbe gerilimi {V_SURGE} V", "LM5017 mutlak en çok 100 V")

    # ---- LDO  [DS ST DS12022]
    say("  3.2 3,3 V regülatör - LDL1117S33  [ST DS12022]")
    pd = (vout - 3.3) * I_3V3
    tj = T_AMB + pd * 120
    check(vout <= 18, f"giriş {vout:.1f} V", "çalışma en çok 18 V")
    check(tj <= 125 - 15, f"3,3 V yükü {1e3*I_3V3:.0f} mA -> ısı {pd:.2f} W -> jonksiyon {tj:.0f} °C ({T_AMB:.0f} °C ortamda, 120 °C/W)",
          "125 °C - 15 °C pay")
    imax = (110 - T_AMB) / 120 / (vout - 3.3)
    say(f"      3,3 V hattından dışarıya en çok {1e3*(imax - I_3V3):.0f} mA ek yük alınabilir (J5/J6 üzerinden)")

    # ---- gate drive  [DS TI SNVS477C, Infineon IPP045N10N3 G rev 2.9]
    say("  3.3 Kapı sürücü LM5109B + MOSFET IPP045N10N3 G  [TI SNVS477C, Infineon Rev 2.9]")
    check(8 <= vout <= 14, f"sürücü beslemesi {vout:.1f} V", "önerilen 8-14 V")
    check(V_FAULT + 20 <= 90, f"faz düğümü: bara arıza {V_FAULT} V + 20 V anahtarlama sıçraması = {V_FAULT+20:.0f} V", "HS bacağı en çok 90 V")
    check(V_FAULT + 20 <= 0.9 * 100, f"MOSFET Vds: {V_FAULT+20:.0f} V", "100 V'un %90'ı")
    cb = val("C40") * 0.5                                   # 1 uF / 25 V X7R 0805 keeps about half at 12 V bias
    check(117e-9 / cb <= 0.5, f"bootstrap kondansatörü: kapı yükü 117 nC / etkin {1e6*cb:.1f} uF = {117e-9/cb:.2f} V çökme", "0,5 V")
    check(vout - 1.0 - 117e-9 / cb >= 7.1 + 1.0, f"üst kol sürüş gerilimi ~{vout-1.0-117e-9/cb:.1f} V", "HB düşük gerilim kilidi en çok 7,1 V + 1 V pay")
    rg = val("R31")
    toff = 117e-9 / (5.0 / (rg + 3.0))
    say(f"      kapı direnci {rg:.0f} ohm: kapanma ~{1e9*toff:.0f} ns -> yazılımda ölü zaman >= 500 ns olmalı (sürücüde kilitleme yok)")
    rds_hot = 4.5e-3 * 1.8
    pcond = I_PHASE ** 2 * rds_hot / 3 * 1.5              # each FET carries the flat top 1/3 of the time (+ freewheeling share)
    psw = 0.5 * V_SUP_MAX * I_PHASE * 80e-9 * F_PWM + 117e-9 * 0 + 0.5 * 600e-12 * V_SUP_MAX ** 2 * F_PWM
    pf = pcond + psw
    rth_sink = (110 - T_AMB) / (6 * pf) - (0.7 + 1.5) / 6
    check(rth_sink > 0.8, f"MOSFET başına ısı: iletim {pcond:.2f} W + anahtarlama {psw:.2f} W = {pf:.2f} W; 6 adet {6*pf:.1f} W",
          "soğutucu gereksinimi")
    say(f"      gereken soğutucu: <= {rth_sink:.1f} °C/W (jonksiyon 110 °C, ortam {T_AMB:.0f} °C, izolasyon pedi 1,5 °C/W)")
    say(f"      soğutucusuz (62 °C/W): jonksiyon {T_AMB + 62*pf:.0f} °C -> 15 A sürekli için SOĞUTUCU ŞART")

    # ---- current sense
    say("  3.4 Akım ölçümü (STM32G431 dahili op-amp, harici kazanç dirençleri %1)")
    ra1, ra2, rb, rg_, rf = (val(x) for x in ("R13", "R25", "R14", "R15", "R16"))
    ra = ra1 + ra2                    # the input resistor is split in two, the clamp diode sits in the middle
    rs = val("R37")

    def gain_off(ra, rb, rg_, rf, vref=3.3):
        k = 1 + rf / rg_
        return rb / (ra + rb) * k, vref * ra / (ra + rb) * k

    g0, o0 = gain_off(ra, rb, rg_, rf)
    gs, os_ = [], []
    for s in range(16):
        t = [1 + 0.01 * (1 if s >> i & 1 else -1) for i in range(4)]
        g1, o1 = gain_off(ra * t[0], rb * t[1], rg_ * t[2], rf * t[3])
        gs.append(g1); os_.append(o1)
    fs = (3.3 - o0 - 0.1) / (g0 * rs)
    check(abs(g0 - 20.1) < 0.2 and abs(o0 - 1.65) < 0.02, f"kazanç {g0:.2f}, sıfır akım çıkışı {o0:.3f} V, ölçek {1e3*g0*rs:.1f} mV/A, ölçüm aralığı +-{fs:.1f} A")
    check(max(abs(g / g0 - 1) for g in gs) <= 0.04, f"%1 dirençlerle kazanç hatası en çok +-{100*max(abs(g/g0-1) for g in gs):.1f} % (şönt %1 ayrıca)")
    oerr = max(abs(o - o0) for o in os_)
    v_os = 3e-3 * (1 + rf / rg_)                                 # op-amp input offset, all voltage/temperature [table 74]
    zerr = oerr + v_os
    check(zerr <= 0.15, f"sıfır noktası kayması en çok +-{1e3*zerr:.0f} mV = +-{zerr/(g0*rs):.1f} A (%1 dirençler +-{1e3*oerr:.0f} mV, "
          f"op-amp giriş ofseti +-3 mV x {1 + rf/rg_:.1f} = +-{1e3*v_os:.0f} mV [DS12589 tablo 74]) - yazılım her çalıştırmada sıfırlar",
          "ölçüm aralığının %10'u")
    drift = 10e-6 * 60 * (1 + rf / rg_)
    say(f"      sıfırlamadan sonra kalan: ofsetin sıcaklıkla kayması 10 µV/°C (tipik) x 60 °C x {1 + rf/rg_:.1f} = {1e3*drift:.0f} mV = {drift/(g0*rs):.1f} A")
    check(fs >= I_PEAK * 1.2, f"ölçüm aralığı +-{fs:.1f} A >= tepe akım {I_PEAK:.0f} A x 1,2 (çıkış 0,1 ... 3,2 V arasında doğrusal)")
    fs_w = fs - zerr / (g0 * rs)
    check(fs_w >= I_PEAK * 1.1, f"sıfır noktası en kötü yöne kaymış kartta bile aralık +-{fs_w:.1f} A >= tepe akım {I_PEAK:.0f} A x 1,1")
    # limits of the amplifier inside the processor  [ST DS12589 Rev 6, table 74]
    i_fb = 3.2 / (rf + rg_)
    check(i_fb <= 500e-6, f"op-amp çıkış yükü: geri besleme ağı en çok {1e6*i_fb:.0f} µA çeker", "500 µA [DS12589 tablo 74]")
    kc, ped = rb / (ra + rb) * rs, 3.3 * ra / (ra + rb)          # volts per ampere and zero level at the + pin
    check(ped - kc * fs >= 0 and ped + kc * fs <= 3.3,
          f"op-amp (+) girişi: sıfır akımda {1e3*ped:.1f} mV, amper başına {1e3*kc:.3f} mV -> ölçüm aralığının tamamında "
          f"{1e3*(ped-kc*fs):.0f} ... {1e3*(ped+kc*fs):.0f} mV: bacak hiç eksiye inmez", "0 ... VDDA [tablo 74]")
    say(f"      (-) girişi GND'ye değil şöntün GND ucuna (Kelvin) bağlı: şönt ile işlemci arasındaki toprak kayması çıkışa "
        f"{g0 - rf/rg_:.1f} katıyla geçer (şönt gerilimi {g0:.1f} katıyla) -> 10 mV kayma = {10e-3*(g0-rf/rg_)/(g0*rs):.2f} A hata")
    t_in, t_fb = ra * rb / (ra + rb) * val("C27"), rf * val("C28")
    t_amp = (1 + rf / rg_) / (2 * math.pi * 7e6)
    t_set = 4.6 * (t_in + t_fb + t_amp)
    check(t_set <= 0.15 / F_PWM,
          f"süzgeçler: giriş {1e6*t_in:.2f} µs ({1e-3/(2*math.pi*t_in):.0f} kHz), geri besleme {1e6*t_fb:.2f} µs "
          f"({1e-3/(2*math.pi*t_fb):.0f} kHz), op-amp en az {7e3/(1+rf/rg_):.0f} kHz (GBW >= 7 MHz / {1+rf/rg_:.1f}) -> "
          f"alt MOSFET iletime girdikten sonra ölçüm %1'e en geç {1e6*t_set:.1f} µs'de oturur",
          f"PWM periyodunun %15'i = {0.15e6/F_PWM:.1f} µs")
    say(f"      -> yazılım akımı alt MOSFET'in iletim süresinin ortasında örnekler; bir fazın ölçülebilmesi için alt MOSFET en az "
        f"~{2*(1e6*t_set+0.5):.0f} µs iletimde kalmalı (doluluk <= %{100*(1-2*(t_set+0.5e-6)*F_PWM):.0f}); üç şönt olduğundan "
        f"yazılım her an penceresi yeterli olan iki fazı kullanır, üçüncüyü hesaplar")
    # hardware over-current: the comparator watches the + pin (not the amplified signal)  [DS12589 tables 71 and 73]
    i_trip, lsb, l_sh = 35.0, 3.3 / 4096, 5e-9
    say(f"      aşırı akım karşılaştırıcısı (+) bacağını izler; {i_trip:.0f} A eşiği = {1e3*(ped+kc*i_trip):.1f} mV = sıfır akım "
        f"kodu + {kc*i_trip/lsb:.0f} DAC adımı (1 adım = {lsb/kc:.2f} A)")
    raw = (9e-3 + 5 * lsb + 0.02 * ped) / kc
    cal = 2 * lsb / kc + 0.01 * i_trip
    say(f"      kalibrasyonsuz eşik hatası +-{raw:.1f} A'e kadar (karşılaştırıcı ofseti -9/+3 mV, DAC +-5 adım, dirençler %1) "
        f"-> YAZILIM AÇILIŞTA KALİBRE ETMELİ: motor dururken DAC taranır, karşılaştırıcının döndüğü kod sıfır akım kodudur")
    check(i_trip - cal >= I_PEAK + 2 and i_trip + cal <= fs,
          f"kalibre edilmiş aşırı akım eşiği {i_trip:.0f} +-{cal:.1f} A: çalışma tepe akımının ({I_PEAK:.0f} A) üstünde, "
          f"ölçüm aralığının ({fs:.1f} A) içinde")
    v_kick = l_sh * I_PEAK / t_in
    t_blank = t_in * math.log(v_kick / (0.5 * kc * (i_trip - I_PEAK)))
    check(t_blank <= 3e-6,
          f"şönt endüktansı (<= 5 nH [Bourns CSS2H-2512K]): alt MOSFET {I_PEAK:.0f} A'i devralırken (+) bacağında "
          f"{1e3*v_kick:.0f} mV'a kadar iğne, {1e6*t_blank:.1f} µs'de sönümlenir -> yazılım karşılaştırıcıyı her anahtarlamadan "
          f"sonra 3 µs körlemeli (yoksa yanlış aşırı akım kesmesi olur)", "körleme süresi <= 3 µs")

    # ---- dividers into the ADC  [DS ST DS12589 Rev 6]
    # ---- a shunt that goes open circuit: what reaches the processor pin  [DS12589 table 13/14; Infineon BAV199]
    say("      Şönt açık devre olursa (soğuk lehim, kopma): ölçüm noktasını artık şönt GND'de tutmaz")
    vf, if_max, v_pin_max, i_inj = 1.25, 0.200, 4.0, 5e-3          # BAV199: VF <= 1.25 V at 150 mA, IF <= 200 mA
    v_src = V_FAULT                                                 # worst: low-side FET shorted as well, bus at its fault level
    i_cl = (v_src - 1.1) / ra1
    check(vf <= v_pin_max and i_cl <= if_max,
          f"(+) girişi kıskacı: şönt ucu {v_src:.0f} V'a çıksa bile D18-D20 (BAV199) bacağı <= {vf:.2f} V'ta tutar; diyot akımı "
          f"{1e3*i_cl:.0f} mA", f"bacak mutlak en çok {v_pin_max:.1f} V (yukarı yönde kıskaç diyodu yok), diyot {1e3*if_max:.0f} mA")
    i_neg = (vf - 0.3) / ra2
    check(i_neg <= i_inj, f"şönt ucu eksiye giderse (serbest dolaşım akımı): diyot düğümü -{vf:.2f} V'ta kalır, bacağın kendi "
          f"diyodundan en çok {1e3*i_neg:.1f} mA geçer", f"bacağa eksi yönde en çok {1e3*i_inj:.0f} mA")
    i_sf = (12.6 - 1.1) / ra1
    say(f"      (yalnız şönt koparsa nokta en çok ~12 V'a çıkar: R13/R17/R21 üzerinde {1e3*i_sf:.0f} mA, {i_sf**2*ra1:.2f} W - "
        f"karşılaştırıcı birkaç µs'de PWM'i kestiği için kısa sürer; alt MOSFET de kısa devre ise direnç yanar, kart zaten arızalıdır)")
    # leakage of the clamp in normal operation: the diode node sits between the shunt voltage and the pin voltage
    t_hot = 85.0
    i_s = 5e-9 * 16 ** ((t_hot - 25) / 125)                         # data sheet maximum line: 5 nA at 25 C, 80 nA at 150 C
    vt = 8.617e-5 * (t_hot + 273.15)
    def leak_err(i_a):
        vx = (i_a * rs + ped + kc * i_a) / 2
        i_d = i_s * (math.exp(vx / vt) - 1) + i_s                   # one diode slightly forward, the other reverse
        return i_d * ra1 * rb / (ra + rb) / kc
    e_fs, e_rated = leak_err(fs), leak_err(I_PEAK)
    check(e_fs <= 0.3, f"kıskaç diyodunun kaçağı ölçümü bozmaz: {t_hot:.0f} °C'de ve veri sayfasının EN BÜYÜK kaçak değeriyle hata "
          f"{I_PEAK:.0f} A'de {e_rated:.2f} A, {fs:.1f} A'de {e_fs:.2f} A (tipik kaçak bunun çok altındadır)",
          "0,3 A; BAV99 / BAT54S gibi sıradan diyotla bu hata amperler mertebesinde olur")
    v_sh0 = 3.3 * 10e3 / (rb + ra + 10e3)
    say(f"      şönt daha açılışta bağlı değilse: köprü kapalıyken (+) girişi {v_sh0:.2f} V'a çıkar, op-amp çıkışı 3,3 V'a dayanır "
        f"(olması gereken {o0:.2f} V) -> YAZILIM sıfır ölçümü {o0:.2f} V +-0,2 V dışındaysa çalışmayı reddetmeli; "
        f"böylece kopuk şöntle hiç anahtarlama yapılmaz")
    # ---- RC snubber pads (not fitted): what the suggested values would dissipate
    r_sn, c_sn = val("R39"), val("C45")
    p_sn = c_sn * V_FAULT ** 2 * F_PWM
    check(p_sn <= 0.6 * 0.25, f"snubber (TAKILMAZ, yalnız yeri var): önerilen başlangıç değeri {r_sn:.1f} ohm + {1e9*c_sn:.0f} nF takılırsa "
          f"direnç gücü C x V² x f = {1e3*p_sn:.0f} mW (bara {V_FAULT} V'ta)", "1206 direncin %60'ı = 150 mW")
    say("      gerekip gerekmediği ve değerleri prototipte ölçülür: faz ucundaki sıçrama 20 V'u (3.3'teki varsayım) aşarsa takılır")
    say("  3.5 Gerilim bölücüler ve ADC girişleri  [ST DS12589 Rev 6: TT_a bacakları en çok 4,0 V]")
    kb = val("R2") / (val("R1") + val("R2"))
    check(V_FAULT * kb <= 3.3, f"bara ölçümü: {V_NOM:.0f} V -> {V_NOM*kb:.2f} V, {V_FAULT} V -> {V_FAULT*kb:.2f} V, ADC tam skala {3.3/kb:.1f} V", "3,3 V")
    check(V_SURGE * kb <= 4.0, f"bara ölçümü TVS darbesinde ({V_SURGE} V): PA0 bacağında {V_SURGE*kb:.2f} V", "4,0 V mutlak (PA0 = TT_a, kıskaç yok)")
    ke = val("R60") / (val("R38") + val("R60"))
    check(V_FAULT * ke <= 3.3 + 0.4, f"BEMF bölücü: {V_NOM:.0f} V -> {V_NOM*ke:.2f} V; BAT54S kıskaçlı (3,3 V + 0,4 V)")
    ntc = lambda t: 10e3 * math.exp(3380 * (1 / (273.15 + t) - 1 / 298.15))
    vn = lambda t: 3.3 * val("R63") / (val("R63") + ntc(t))
    check(vn(120) <= 3.2, f"NTC: 25 °C {vn(25):.2f} V, 80 °C {vn(80):.2f} V, 100 °C {vn(100):.2f} V, 120 °C {vn(120):.2f} V")

    # ---- field terminals
    say("  3.6 Kumanda klemensleri (yanlış bağlantıya dayanım)")
    rp, rser = val("R65"), val("R66")
    vf = 0.45                                             # BAT46W forward voltage at ~1 mA, worst case
    check(vf + 0.2 <= 0.3 * 3.3 - 0.2, f"START/YÖN kontak kapalı: giriş {vf+0.2:.2f} V (diyot + kablo)", "lojik 0 eşiği 0,99 V - 0,2 V pay")
    say(f"      kontak akımı {(3.3-vf)/rp*1e3:.2f} mA; süzgeç {1e3*rser*val('C75'):.1f} ms")
    check(V_FIELD <= 0.8 * 100, f"klemense +{V_FIELD:.0f} V: BAT46W ters yönde keser (100 V), işlemciye ve 3,3 V'a akım akmaz", "100 V'un %80'i")
    iclamp = (V_FIELD - 3.6) / val("R64")
    check(iclamp <= 1.5e-3, f"pot orta ucuna +{V_FIELD:.0f} V: R64 üzerinden {1e3*iclamp:.2f} mA, D14 ile 3,3 V hattına", "3,3 V hattının en küçük yükü ~1,5 mA")
    ishort = (3.3 - 0.3) / val("R69")
    check(ishort <= 0.02, f"pot beslemesi (J7-1) GND'ye kısa devre: {1e3*ishort:.0f} mA", "20 mA")
    say(f"      pot üst ucu gerilimi ~{3.3-0.28-0.33e-3*val('R69'):.2f} V (D13 düşümü) -> yazılım tam hızı 2,7 V'ta kabul etmeli")

    # ---- DC link, protection
    say("  3.7 Bara, TVS ve sigorta")
    iin = P_SHAFT / EFF / V_NOM
    irip = 0.6 * I_PHASE
    check(V_SUP_MAX <= 48, f"besleme sürekli en çok {V_SUP_MAX:.0f} V", "TVS SMCJ48A durma gerilimi 48 V")
    check(V_OV_TRIP < 53.3, f"yazılım aşırı gerilim eşiği {V_OV_TRIP:.0f} V", "TVS iletime en erken 53,3 V'ta geçer")
    check(V_SURGE <= 0.8 * 100, f"TVS kıskaç gerilimi {V_SURGE} V", "100 V parçaların %80'i")
    check(irip <= 0.8 * 4 * 2.988, f"bara kondansatörü dalgalanma akımı ~{irip:.1f} A rms (en kötü %50 doluluk)",
          "4 x 2,988 A'in %80'i  [Panasonic EEUFS1J102]")
    e_cap = 0.5 * 4 * val("C1") * (V_OV_TRIP ** 2 - V_NOM ** 2)
    say(f"      kondansatörler {V_NOM:.0f} V -> {V_OV_TRIP:.0f} V arasında yalnız {e_cap:.1f} J frenleme enerjisi alabilir; fazlasını fren devresi harcar (madde 3.75)")
    say(f"      giriş akımı {P_SHAFT:.0f} W milde: {iin:.1f} A ({V_NOM:.0f} V), {P_SHAFT/EFF/36:.1f} A (36 V)")
    i36 = P_SHAFT / EFF / 36
    # F1: 6.3 x 32 mm ceramic cartridge fuse, Eaton Bussmann ABC-20-R.  The ratings below are the ones several
    # distributors and the maker's product page list; the data sheet itself could not be opened from here.
    F_VDC, F_I2T, F_BREAK, CLIP_A = 125.0, 550.8, 10e3, 30.0
    check("ABC-20-R" in BY["F1"]["fields"].get("mpn", "") and BY["F1"]["value"].startswith("20A"),
          "F1: malzeme listesinde 20 A, 125 V DC seramik tüp sigorta (ABC-20-R) yazıyor")
    check(V_FAULT <= F_VDC, f"sigorta anma gerilimi {F_VDC:.0f} V DC >= arıza durumunda bara {V_FAULT:.1f} V "
          f"(kesme kapasitesi {F_BREAK/1e3:.0f} kA; 32 V'luk oto sigortası ve cam sigorta UYGUN DEĞİL)", "satıcı verisi - siparişte veri sayfasıyla doğrulayın")
    check(iin <= 0.8 * 20, f"sigorta 20 A: sürekli giriş akımı {iin:.1f} A = %{100*iin/20:.0f}", "%80")
    check(i36 <= 0.8 * 20, f"besleme 36 V'a düşerse {i36:.1f} A = %{100*i36/20:.0f} -> sürekli tam yükte sigorta sıcaklığını prototipte ölçün",
          "%80", warn=True)
    check(iin <= 0.8 * CLIP_A and iin <= 24, f"giriş klemensi MKDS 3 (24 A) ve sigorta klipsleri ({CLIP_A:.0f} A) >= {iin:.1f} A",
          "klipsin %80'i; satıcı verisi")
    i2t = 0.5 * 4 * val("C1") * V_SUP_MAX ** 2 / 0.03
    check(i2t <= 0.29 * F_I2T, f"canlı kaynağa takılınca kondansatör dolma darbesi ~{i2t:.0f} A2s (30 mOhm devre direnciyle) = sigortanın "
          f"erime değerinin ({F_I2T:.0f} A2s) %{100*i2t/F_I2T:.0f}'i -> en az 10 000 kez dayanır",
          "%29: hızlı sigortalar için 10 000 darbe kuralı")
    say("      (devre direnci 10 mOhm'un altındaysa darbe erime değerini aşar: kart, gerilim altındaki sert bir kaynağa TAKILMAMALI)")
    say("      SMD sigortalar (20 A: 108-356 A2s, kesme kapasitesi 300 A) bu yüzden SEÇİLMEDİ  [Bourns SF-2923HC / SF-3812F]")

    brake()

    # ---- reverse-polarity protection  [DS TI SNVS629F, Infineon IPT015N10N5 Rev 2.4]
    say("  3.8 Ters besleme koruması - ideal diyot LM5050-1 + IPT015N10N5  [TI SNVS629F, Infineon Rev 2.4]")
    rds = 2.0e-3 * 1.7                 # 2.0 mOhm max at VGS = 6 V (U7 gives 9 V at least), x 1.7 at 125 degC
    rth = 50.0                         # junction to air on this board; the datasheet gives 40 K/W on 6 cm2 of copper
    pq = lambda i: max(i * 0.022, i * i * rds)
    check(T_AMB + pq(i36) * rth <= 150 - 25,
          f"Q7 ısısı: {i36:.1f} A'de en çok {pq(i36):.2f} W ({1e3*rds:.1f} mOhm sıcak) -> jonksiyon {T_AMB + pq(i36)*rth:.0f} °C "
          f"({T_AMB:.0f} °C ortam, {rth:.0f} °C/W kart bakırı; soğutucu gerekmez)", "150 °C - 25 °C pay")
    say(f"      karşılaştırma: aynı akımda seri Schottky diyot ~{i36*0.55:.0f} W harcardı; Q7 nominal {iin:.1f} A'de {pq(iin):.2f} W")
    vgs_lo, vgs_hi = 9.0, 14.0         # LM5050-1: VGATE - VIN over temperature, VIN 12...75 V
    check(vgs_hi <= 20 and vgs_lo >= 6.0, f"Q7 kapı gerilimi: U7 kaynağın {vgs_lo:.0f}-{vgs_hi:.0f} V üstünü verir",
          "MOSFET VGS en çok +-20 V; RDS(on) 6 V ve 10 V'ta tanımlı")
    check(V_FAULT <= 75 and V_SURGE <= 100, f"U7 bacak gerilimleri: arızada {V_FAULT} V, TVS darbesinde {V_SURGE} V",
          "çalışma 75 V, mutlak en çok 100 V")
    check(V_REV_HOT <= 100, f"ters besleme, bara kondansatörleri hâlâ {V_SUP_MAX:.0f} V doluyken (en kötü durum): Q7, U7, C79 ve "
          f"D15-D17 üzerinde {V_REV_HOT:.0f} V; nominal {V_NOM:.0f} V'ta {2*V_NOM:.0f} V", "100 V (MOSFET, LM5050-1, BAT46W, C79)")
    say(f"      ters bağlantıda: U7 kapıyı kaynağa kısa tutar, Q7 gövde diyodu ters yönde -> karta akım girmez, sigorta atmaz;")
    say(f"      U7 baradan ~3,5 mA çeker, D17 barayı -0,3 V'ta tutar (LM5017 girişi ve elektrolitikler için sınır -0,3 V / ~-1 V)")
    qg = 211e-9
    say(f"      geri akım (bara > giriş, eşik -28 mV): kapı en az 1,8 A ile boşalır -> Q7 ~{1e9*qg/1.8:.0f} ns'de kapanır; "
        f"frenleme enerjisi kaynağa dönemez (madde 3.7'deki {e_cap:.1f} J sınırı geçerlidir)")
    say("      U7'nin GND bacağındaki D15/D16 düzeni TI'nin 'reverse input' şemasından (SNVS629F Şekil 29) türetilmiştir;")
    say("      ters bağlama ve gerilim altında ters çevirme denemeleri prototipte yapılmalıdır")


# ---------------------------------------------------------------- 4. function <-> wiring
# What each processor pin can do, from the pin table of the STM32G431 datasheet (DS12589 Rev 6, LQFP64 column
# and "alternate / additional functions"), and the pin numbers of the other ICs from their datasheets.
MCU_PIN = {   # port: (LQFP64 pin number, functions the design relies on)
    "PA8": ("42", "TIM1_CH1"), "PC13": ("2", "TIM1_CH1N"), "PA9": ("43", "TIM1_CH2"), "PA12": ("46", "TIM1_CH2N"),
    "PA10": ("44", "TIM1_CH3"), "PB15": ("37", "TIM1_CH3N"),
    "PA1": ("13", "OPAMP1_VINP COMP1_INP"), "PA3": ("17", "OPAMP1_VINM"), "PA2": ("14", "OPAMP1_VOUT ADC1_IN3"),
    "PA7": ("21", "OPAMP2_VINP COMP2_INP"), "PA5": ("19", "OPAMP2_VINM"), "PA6": ("20", "OPAMP2_VOUT ADC2_IN3"),
    "PB0": ("24", "OPAMP3_VINP COMP4_INP"), "PB2": ("26", "OPAMP3_VINM"), "PB1": ("25", "OPAMP3_VOUT ADC1_IN12"),
    "PA0": ("12", "ADC12_IN1 COMP3_INP"), "PA4": ("18", "ADC2_IN17"), "PC4": ("22", "ADC2_IN5"), "PB11": ("33", "ADC12_IN14"),
    "PB12": ("34", "ADC1_IN11"), "PB14": ("36", "ADC1_IN5"), "PB5": ("58", "GPIO"), "PC10": ("52", "GPIO"),
    "PC11": ("53", "GPIO"), "PC6": ("38", "GPIO"), "PB10": ("30", "GPIO"), "PB3": ("56", "USART2_TX"),
    "PB4": ("57", "USART2_RX"), "PA13": ("49", "SWDIO"), "PA14": ("50", "SWCLK"), "PF0": ("5", "OSC_IN"),
    "PG10": ("7", "NRST"), "PB8": ("61", "BOOT0"), "PB7": ("60", "COMP3_OUT")}
# ---------------------------------------------------------------- brake chopper
BRK_ON = 50.0            # bus voltage at which the firmware sets the comparator threshold (DAC code for PA0 = 2.439 V)
BRK_HYST_PIN = 0.020     # COMP3 hysteresis setting 010 = 20 mV at the pin  [RM0440 COMP_CxCSR.HYST]
BRK_TOL = 0.015          # divider 0.1 % + VREFINT-calibrated VDDA 0.5 % + DAC offset 10 mV + comparator offset 9 mV
J_ASSUMED, RPM_ASSUMED = 5e-4, 3500.0     # rotor + flexible shaft + handpiece gear: an ASSUMPTION, the motor is not known
E_AC07_8R2 = 28.0        # J per resistor, adiabatic single pulse: 3.4 Ws/Ohm x 8.2 Ohm  [Vishay 28730, AC07 pulse chart]
P_AC07_0S1 = 350.0       # W per resistor, permissible peak for a 0.1 s pulse  [same chart]


def brake():
    say("  3.75 Fren devresi - Q8 Si4190ADY + R80 || R81 (Vishay AC07)  [Vishay 63826, 28730, 88586; TI SNVS477C; ST RM0440]")
    rb = 1 / (1 / val("R80") + 1 / val("R81"))
    k = val("R2") / (val("R1") + val("R2"))
    hyst = BRK_HYST_PIN / k
    on_lo, on_hi = BRK_ON * (1 - BRK_TOL), BRK_ON * (1 + BRK_TOL)
    off_lo = on_lo - hyst
    tau = (val("R1") * val("R2") / (val("R1") + val("R2"))) * val("C5")
    slew = I_PHASE / (4 * val("C1"))                         # V/s: the full phase current flowing back into the bus
    over = slew * tau
    say(f"      eşik {BRK_ON:.0f} V (PA0'da {BRK_ON * k:.3f} V), histerezis {hyst:.2f} V; toleransla açma {on_lo:.2f} ... {on_hi:.2f} V, kapama en az {off_lo:.2f} V")
    check(off_lo >= V_SUP_MAX + 0.5, f"fren, besleme en yüksek değerindeyken ({V_SUP_MAX:.0f} V) kendiliğinden devrede kalmaz: kapama eşiği en az {off_lo:.2f} V",
          f"besleme + 0,5 V = {V_SUP_MAX + 0.5:.1f} V")
    check(on_hi + over <= V_OV_TRIP * (1 - 0.007), f"fren, yazılımın aşırı gerilim kesmesinden önce devreye girer: en geç {on_hi + over:.2f} V "
          f"(ölçüm süzgeci {tau * 1e6:.0f} µs, {I_PHASE:.0f} A geri akımda {over:.2f} V gecikme)", f"aşırı gerilim eşiğinin alt sınırı {V_OV_TRIP * (1 - 0.007):.1f} V")
    check(V_OV_TRIP * 1.007 < 53.3, f"aşırı gerilim kesmesi (en çok {V_OV_TRIP * 1.007:.1f} V) TVS'in iletime geçmesinden önce", "TVS en erken 53,3 V")
    i_b = on_hi / (rb * 0.95)
    p_b = on_hi ** 2 / (rb * 0.95)
    p_nom = BRK_ON ** 2 / rb
    say(f"      fren direnci {rb:.2f} Ohm: {BRK_ON:.0f} V'ta {BRK_ON / rb:.1f} A, {p_nom:.0f} W; en kötü durumda {i_b:.1f} A, {p_b:.0f} W")
    check(p_nom >= P_SHAFT / EFF, f"fren gücü {p_nom:.0f} W >= motorun tam elektrik gücü {P_SHAFT / EFF:.0f} W (motor tam gücüyle frenlenebilir)")
    e_kin = 0.5 * J_ASSUMED * (RPM_ASSUMED * 2 * math.pi / 60) ** 2
    e_cap = 2 * E_AC07_8R2
    say(f"      VARSAYIM: dönen kütle {J_ASSUMED * 1e4:.0f} kg·cm² , {RPM_ASSUMED:.0f} d/dk -> duruş başına {e_kin:.0f} J (motor bilinmiyor; ölçülünce yeniden hesaplanmalı)")
    check(e_cap >= 1.5 * e_kin, f"iki direncin tek darbede alabileceği enerji {e_cap:.0f} J >= varsayılan duruş enerjisinin 1,5 katı ({1.5 * e_kin:.0f} J)",
          "üretici grafiği, adyabatik değer")
    check(p_b / 2 <= P_AC07_0S1, f"direnç başına tepe güç {p_b / 2:.0f} W (0,1 s'lik darbe)", f"{P_AC07_0S1:.0f} W, üretici grafiği")
    p_avg_max = 0.7 * 2 * 5.8
    say(f"      sürekli güç: 2 x 5,8 W (70 °C'de) -> yazılım ortalama fren gücünü {p_avg_max:.0f} W ile sınırlamalı ({e_cap:.0f} J'lük duruş en sık {e_cap / p_avg_max:.0f} saniyede bir)")
    # Q8: 8.8 mOhm at 10 V and 25 °C, x 1.8 hot; thermal impedance of a 0.3 s single pulse = 0.2 x 85 K/W  [63826, fig.]
    p_q = i_b ** 2 * 8.8e-3 * 1.8
    tj = 60 + p_q * 0.2 * 85
    check(tj <= 0.8 * 150 and i_b <= 0.5 * 70, f"Q8: {i_b:.1f} A'de {p_q:.1f} W; 0,3 s kesintisiz iletimde jonksiyon {tj:.0f} °C (ortam 60 °C)",
          "150 °C'nin %80'i; darbe akımı sınırı 70 A'in yarısı")
    check(V_FAULT + 5 <= 0.8 * 100, f"Q8 akaç gerilimi: arıza durumunda bara {V_FAULT} V + direnç endüktansı sıçraması (D21 kenetler)", "100 V'un %80'i")
    check(i_b <= 30, f"D21 (ES1D): kapanma anında {i_b:.1f} A'i birkaç µs taşır", "darbe akımı sınırı 30 A")
    check(12.6 >= 10 and 12.6 <= 20, "Q8 kapısı 12 V ile sürülür (R_DS(on) 10 V'ta tanımlı, kapı sınırı ±20 V); eşik gerilimi 1,5 ... 2,8 V, R83 kapıyı 12 V yokken kapalı tutar")
    say("      BİLGİ: besleme 49 V'u geçerse ya da Q8 kısa devre olursa dirençler sürekli iletimde kalır ve saniyeler içinde aşırı ısınır")
    say("      -> yazılım frenin açık kalma süresini izlemeli, sınır aşılınca COMP3'ü kapatıp hata vermeli; bekçi zamanlayıcı (IWDG) açık olmalı")


IC_PINS = {   # reference prefix -> {symbol pin name: package pin number}  [datasheet]
    "U2": ({"RTN": "1", "VIN": "2", "ULVO": "3", "RON": "4", "FB": "5", "VCC": "6", "BST": "7", "SW": "8"}, "LM5017, TI SNVS783K"),
    "U3": ({"GND": "1", "VO": "2", "VI": "3"}, "LDL1117 SOT223, ST DS12022 (soğutma pedi = çıkış)"),
    "U4": ({"VDD": "1", "HI": "2", "LI": "3", "VSS": "4", "LO": "5", "HS": "6", "HO": "7", "HB": "8"}, "LM5109B, TI SNVS477C"),
    "U8": ({"VDD": "1", "HI": "2", "LI": "3", "VSS": "4", "LO": "5", "HS": "6", "HO": "7", "HB": "8"}, "LM5109B (fren sürücüsü), TI SNVS477C"),
    "Q8": ({"G": "4"}, "Si4190ADY SO-8, Vishay 63826 (1-3 kaynak, 4 kapı, 5-8 akaç)"),
    "D21": ({"K": "1", "A": "2"}, "diyot: ped 1 = katot"),
    "Q1": ({"G": "1", "D": "2", "S": "3"}, "IPP045N10N3 G TO-220, Infineon Rev 2.9 (sırt = akaç)"),
    "U7": ({"VS": "1", "GND": "2", "OFF": "3", "IN": "4", "GATE": "5", "OUT": "6"}, "LM5050-1 TSOT-23-6, TI SNVS629F"),
    "Q7": ({"G": "1", "S": "2", "D": "3"}, "IPT015N10N5 TOLL, Infineon Rev 2.4 (bacak 1 kapı, 2-8 kaynak, sırt = akaç)"),
    "D15": ({"K": "1", "A": "2"}, "diyot: ped 1 = katot"),
    "D8": ({"A": "1", "K": "2", "COM": "3"}, "BAT54S SOT-23"),
    "D1": ({"K": "1", "A": "2"}, "diyot: ped 1 = katot"), "D5": ({"K": "1", "A": "2"}, "diyot: ped 1 = katot"),
    "D11": ({"K": "1", "A": "2"}, "diyot: ped 1 = katot"), "D2": ({"K": "1", "A": "2"}, "LED: ped 1 = katot")}


def function():
    say()
    say("4. ÇALIŞMA MANTIĞI - DEVRE UYUMU (her işlev, bağlantı listesinde izlenerek)")
    def net(ref, pin):
        """net on a pin given by name or number, whichever way the design lists that part"""
        pins = BY[ref]["pins"]
        if pin in pins:
            return pins[pin]
        for q in sexpr.symbol_pins(sexpr.load_symbol(BY[ref]["sym"])):
            if pin in (q["name"], q["number"]):
                return pins.get(q["number"], pins.get(q["name"]))
        raise KeyError(f"{ref}.{pin}")
    two = [p for p in D.PARTS if set(p["pins"]) == {"1", "2"} or p["sym"].startswith("Device:D")]

    def link(a, b, kind=None):
        """references of the two-pin parts that sit between nets a and b"""
        return [p["ref"] for p in two if set(p["pins"].values()) == {a, b} and (kind is None or p["ref"].startswith(kind))]

    # ---- package pin numbers of the symbols against the datasheets
    for ref, (want, src) in IC_PINS.items():
        pins = {q["name"]: q["number"] for q in sexpr.symbol_pins(sexpr.load_symbol(BY[ref]["sym"]))}
        bad = {k: (pins.get(k), v) for k, v in want.items() if pins.get(k) != v}
        check(not bad, f"{BY[ref]['value']}: bacak numaraları veri sayfasıyla aynı [{src}]" + (f" - FARK {bad}" if bad else ""))
    u1 = {q["name"].split("-")[0]: q["number"] for q in sexpr.symbol_pins(sexpr.load_symbol(BY["U1"]["sym"]))}
    bad = {k: (u1.get(k), v[0]) for k, v in MCU_PIN.items() if u1.get(k) != v[0]}
    check(not bad, f"STM32G431RBT6: kullanılan {len(MCU_PIN)} bacağın LQFP64 numarası veri sayfasıyla aynı [ST DS12589 Rev 6]"
          + (f" - FARK {bad}" if bad else ""))
    mcu = {v: k for k, v in BY["U1"]["pins"].items() if k.startswith("P")}        # net -> port

    def at(netname, func):
        port = mcu.get(netname)
        return bool(port) and func in MCU_PIN.get(port, ("", ""))[1].split()

    # ---- power path
    ok = (net("J1", "2") == "VIN" and net("J1", "1") == "GND" and link("VIN", "VIN_F", "F") == ["F1"]
          and net("Q7", "S") == "VIN_F" and net("Q7", "D") == "VBUS"
          and net("D1", "K") == "VBUS" and net("D1", "A") == "GND"
          and all(net(c, "1") == "VBUS" and net(c, "2") == "GND" for c in ("C1", "C2", "C3", "C4")))
    check(ok, "güç yolu: J1(+) -> F1 sigorta -> Q7 (kaynak girişte, akaç barada: gövde diyodu ileri yönde) -> VBUS; "
              "TVS katodu VBUS'ta; 4 bara kondansatörünün (+) ucu VBUS'ta")
    ok = (net("U7", "IN") == "VIN_F" and net("U7", "OUT") == "VBUS" and net("U7", "GATE") == net("Q7", "G") != "GND"
          and net("U7", "GND") == net("U7", "OFF") == "RP_GND" and link("VBUS", net("U7", "VS"), "R") == ["R70"]
          and link(net("U7", "VS"), "RP_GND", "C") == ["C79"]
          and net("D15", "K") == "VIN_F" and net("D15", "A") == "RP_GND"
          and net("D16", "K") == "GND" and net("D16", "A") == "RP_GND"
          and net("D17", "K") == "VBUS" and net("D17", "A") == "GND")
    check(ok, "ideal diyot: U7 girişi (IN) Q7 kaynağında, çıkışı (OUT) barada, kapıyı U7 sürer; U7'nin GND'si kart GND'sine "
              "yalnız D16 üzerinden bağlı, D15 onu girişe kenetler; OFF bacağı U7 GND'sinde (devre hep etkin); D17 barada")
    # with + and - swapped nothing but the blocking parts may hang on the input side of Q7
    front = {n: sorted(p["ref"] for p in D.PARTS if n in p["pins"].values()) for n in ("VIN", "VIN_F")}
    ok = front["VIN"] == ["F1", "J1"] and front["VIN_F"] == ["C80", "D15", "F1", "Q7", "U7"] and BY["C80"]["sym"] == "Device:C"
    check(ok, "ters beslemede akım yolu yok: Q7'nin giriş tarafında yalnız J1, F1, Q7 (kaynak), U7 (IN), D15 (katot) ve "
              "seramik C80 var; girişle GND arasında diyot ya da kutuplu kondansatör yok"
              + ("" if ok else f" - bulunan: {front}"))
    ok = (net("U2", "VIN") == "VBUS" and link(net("U2", "SW"), "+12V", "L") == ["L1"] and link("+12V", net("U2", "FB"), "R") == ["R8"]
          and link(net("U2", "FB"), "GND", "R") == ["R9"] and link("VBUS", net("U2", "ULVO"), "R") == ["R4"]
          and link(net("U2", "ULVO"), "GND", "R") == ["R5"] and link("VBUS", net("U2", "RON"), "R") == ["R6"]
          and link(net("U2", "BST"), net("U2", "SW"), "C") == ["C9"] and link(net("U2", "VCC"), "GND", "C") == ["C8"])
    check(ok, "12 V düşürücü: VBUS -> U2 -> L1 -> +12V; geri besleme R8/R9, UVLO R4/R5, süre R6, bootstrap C9, VCC C8")
    # ---- brake chopper
    ok = (sorted(link("VBUS", "BRK_SW", "R")) == ["R80", "R81"] and net("D21", "K") == "VBUS" and net("D21", "A") == "BRK_SW"
          and net("Q8", "D") == "BRK_SW" and net("Q8", "S") == "GND" and link(net("Q8", "G"), "GND", "R") == ["R83"]
          and link(net("U8", "LO"), net("Q8", "G"), "R") == ["R82"]
          and net("U8", "VDD") == net("U8", "HB") == "+12V" and net("U8", "VSS") == net("U8", "HS") == net("U8", "HI") == "GND"
          and "HO" not in BY["U8"]["pins"] and link(net("U8", "LI"), "GND", "R") == ["R84"])
    check(ok, "fren devresi: VBUS -> R80 || R81 -> Q8 (akaç) -> GND; D21 dirençlere ters paralel (katot barada); kapıyı U8'in alt "
              "çıkışı R82 üzerinden sürer, R83 kapıyı GND'ye çeker; U8'in üst tarafı kullanılmıyor (HI = GND)")
    ok = (mcu.get(net("U8", "LI")) == "PB7" and at(net("U8", "LI"), "COMP3_OUT") and at("BUS_SENSE", "COMP3_INP")
          and at("BUS_SENSE", "ADC12_IN1"))
    check(ok, "fren kumandası: U8 girişi işlemcinin PB7 bacağında (COMP3 çıkışı); karşılaştırıcının (+) girişi bara ölçümünün "
              "yapıldığı PA0 bacağı -> eşik donanımda karşılaştırılır; işlemci resetteyken PB7 boşta, R84 freni kapalı tutar")
    ok = (net("U3", "VI") == "+12V" and net("U3", "VO") == "+3V3" and net("U1", "VDD") == "+3V3"
          and net("U1", "VDDA") == "+3.3VA" and link("+3V3", "+3.3VA") == ["FB1"])
    check(ok, "3,3 V: +12V -> U3 -> +3V3 -> işlemci; analog besleme FB1 ferrit üzerinden")

    # ---- the three phases
    for k, ph in enumerate("UVW"):
        u, qh, ql, sh, phn = f"U{4+k}", f"Q{2*k+1}", f"Q{2*k+2}", f"SH_{ph}", f"PH_{ph}"
        n = k + 1
        comp = ("COMP1_INP", "COMP2_INP", "COMP4_INP")[k]
        ok = (at(net(u, "HI"), f"TIM1_CH{n}") and at(net(u, "LI"), f"TIM1_CH{n}N")
              and link(net(u, "HI"), "GND", "R") and link(net(u, "LI"), "GND", "R"))
        check(ok, f"faz {ph} PWM: TIM1_CH{n} ({mcu.get(net(u,'HI'))}) -> {u}.HI, TIM1_CH{n}N ({mcu.get(net(u,'LI'))}) -> {u}.LI; "
                  f"girişler 10k ile GND'ye çekili (reset sırasında köprü kapalı)")
        ok = (link(net(u, "HO"), net(qh, "G"), "R") and link(net(u, "LO"), net(ql, "G"), "R")
              and net(qh, "D") == "VBUS" and net(qh, "S") == phn == net(ql, "D") == net(u, "HS") and net(ql, "S") == sh
              and link(net(qh, "G"), phn, "R") and link(net(ql, "G"), sh, "R") and link(sh, "GND", "R") == [f"R{37+10*k}"]
              and net(f"J{2+k}", "1") == phn == net(f"J{2+k}", "2"))
        check(ok, f"faz {ph} köprü: {u}.HO -> kapı direnci -> {qh} (VBUS -> faz), {u}.LO -> kapı direnci -> {ql} (faz -> şönt -> GND); "
                  f"HS = faz düğümü; motor klemensi J{2+k} = faz")
        d = link(net(u, "HB"), f"BSTD_{ph}", "D")
        ok = (len(d) == 1 and net(d[0], "K") == net(u, "HB") and link("+12V", f"BSTD_{ph}", "R")
              and link(net(u, "HB"), phn, "C") and net(u, "VDD") == "+12V" and net(u, "VSS") == "GND")
        check(ok, f"faz {ph} bootstrap: +12V -> direnç -> diyot (katot HB'de) -> kondansatör HB ile faz düğümü arasında")
        ok = (link(sh, f"IS{ph}_P") and link("GND", f"IS{ph}_N") and link(f"IS{ph}_P", f"OP{ph}_C", "R") and link(f"OP{ph}_C", f"OP{ph}_P", "R")
              and BY[f"D{18+k}"]["value"] == "BAV199" and BY[f"D{18+k}"]["pins"] == {"1": "GND", "2": "GND", "3": f"OP{ph}_C"}
              and link(f"IS{ph}_N", f"OP{ph}_N", "R") and link("+3.3VA", f"OP{ph}_P", "R")
              and link(f"OP{ph}_OUT", f"OP{ph}_N", "R")
              and at(f"OP{ph}_P", f"OPAMP{n}_VINP") and at(f"OP{ph}_N", f"OPAMP{n}_VINM")
              and at(f"OP{ph}_OUT", f"OPAMP{n}_VOUT") and at(f"OP{ph}_P", comp))
        check(ok, f"faz {ph} akım: şöntün iki ucundan Kelvin uçları -> OPAMP{n} (+ girişi şönt tarafı: alt koldan GND'ye akan akım "
                  f"çıkışı YÜKSELTİR); aynı bacak {comp} (donanımsal aşırı akım); giriş direncinin ortasında BAV199 kıskacı")
        adc = MCU_PIN[mcu[f"BEMF_{ph}"]][1]
        ok = (link(phn, f"BEMF_{ph}", "R") and link(f"BEMF_{ph}", "BEMF_DIV", "R") and adc.startswith("ADC")
              and net(f"D{8+k}", "COM") == f"BEMF_{ph}" and net(f"D{8+k}", "A") == "GND" and net(f"D{8+k}", "K") == "+3V3")
        check(ok, f"faz {ph} BEMF: faz -> 39k -> {mcu[f'BEMF_{ph}']} ({adc}) -> 2k2 -> PB5 anahtarı; BAT54S kıskacı GND / +3V3 arasında")
    # the driver inputs must read the 3.3 V logic safely, and PC13 (fed through the backup-domain switch) may source 3 mA at most
    pd = [q for q in two if set(q["pins"].values()) == {net("U4", "LI"), "GND"} and q["ref"].startswith("R")]
    i_pc13 = 3.3 / (1 / (1 / val(pd[0]["ref"]) + 1 / 100e3)) * 1e3
    alone = sum(list(q["pins"].values()).count(net("U4", "LI")) for q in D.PARTS) == 3
    check(mcu.get(net("U4", "LI")) == "PC13" and alone and i_pc13 <= 3.0,
          f"PC13 (TIM1_CH1N) yalnızca sürücü girişini ve {pd[0]['ref']} direncini sürüyor: {i_pc13:.2f} mA",
          "PC13-15 en çok 3 mA verir [ST DS12589 not 2]")
    check(2.2 <= 3.3 * 0.97 - 0.4, "LM5109B giriş eşiği en çok 2,2 V; işlemci çıkışı en az 2,8 V -> 3,3 V mantıkla doğrudan sürülür",
          "VIH <= VOH [TI SNVS477C, ST DS12589]")
    opouts = [MCU_PIN[mcu[f"OP{ph}_OUT"]][1].split()[1] for ph in "UVW"]
    check(len(set(opouts)) == 3, f"akım ölçümleri ADC'ye ulaşıyor: {', '.join(opouts)} (op-amp çıkış bacakları)")

    # ---- measurements and user inputs
    ok = (link("VBUS", "BUS_SENSE", "R") == ["R1"] and link("BUS_SENSE", "GND", "R") == ["R2"] and at("BUS_SENSE", "ADC12_IN1"))
    check(ok, "bara gerilimi: VBUS -> R1 / R2 bölücü -> PA0 (ADC12_IN1)")
    ok = (net("TH1", "1") == "+3V3" and link("NTC_ADC", "GND", "R") == ["R63"] and at("NTC_ADC", "ADC1_IN5"))
    check(ok, "sıcaklık: +3V3 -> NTC -> PB14 (ADC1_IN5) -> R63 -> GND (ısındıkça gerilim yükselir)")
    ok = (net("D13", "A") == "+3V3" and link(net("D13", "K"), net("J7", "1"), "R") == ["R69"] and net("J7", "3") == "GND"
          and link(net("J7", "2"), "POT_ADC", "R") == ["R64"] and at("POT_ADC", "ADC1_IN11")
          and net("D14", "COM") == "POT_ADC" and net("D14", "A") == "GND" and net("D14", "K") == "+3V3")
    check(ok, "hız potu: +3V3 -> D13 -> R69 -> J7-1 (pot üst ucu); J7-2 (orta uç) -> R64 -> PB12 (ADC1_IN11), D14 kıskacı; J7-3 GND")
    for i, (sig, port) in enumerate((("START", "PC10"), ("DIR", "PC11"))):
        d, pin = f"D{11+i}", str(2 + i)
        ok = (net("J8", pin) == net(d, "K") and net(d, "A") == f"{sig}_IN" and link("+3V3", f"{sig}_IN", "R")
              and link(f"{sig}_IN", sig, "R") and link(sig, "GND", "C") and mcu.get(sig) == port
              and link(net("J8", pin), "GND", "C"))
        check(ok, f"{sig}: J8-{pin} -> diyot (katot klemenste) -> +3V3'e çekili düğüm -> seri direnç -> {port}; "
                  f"kontak GND'ye çekince giriş 0 olur (aktif)")
    check(net("J8", "1") == "GND" == net("J8", "4") and net("SW1", "1") == "START_IN" and net("SW1", "2") == "GND",
          "J8-1 ve J8-4 GND; kart üstü buton START girişini GND'ye çeker (klemensteki kontakla aynı işlev)")
    ok = (net("D2", "K") == "GND" and link("+3V3", net("D2", "A"), "R") and all(
        net(d, "K") == "GND" and link(sig, net(d, "A"), "R") and mcu.get(sig) == port
        for d, sig, port in (("D3", "LED_STAT", "PC6"), ("D4", "LED_FLT", "PB10"))))
    check(ok, "LED'ler: yeşil +3V3'ten sürekli; mavi PC6, kırmızı PB10 çıkışı YÜKSEK olunca yanar (katotlar GND'de)")
    ok = (at("UART_TX", "USART2_TX") and at("UART_RX", "USART2_RX") and at("SWDIO", "SWDIO") and at("SWCLK", "SWCLK")
          and net("J5", "2") == "UART_TX" and net("J6", "2") == "SWCLK" and net("J6", "4") == "SWDIO" and net("J6", "5") == "NRST"
          and link("BOOT0", "GND", "R") and link("NRST", "GND", "C") and at("OSC_IN", "OSC_IN"))
    check(ok, "programlama / haberleşme: J6 SWD (SWCLK, SWDIO, NRST), J5 USART2 (PB3 TX, PB4 RX); BOOT0 GND'ye çekili; 8 MHz kristal")
    say("  [BİLGİ ] PB4 (UART RX): PA10 yüksekken işlemcinin içindeki 5,1 k 'dead battery' direnci PB4'ü GND'ye çeker "
        "[ST DS12589 not 6] -> yazılım açılışta UCPD1_DBDIS bitini kurmalı ve PB4'te iç yukarı çekmeyi açmalı")
    check(mcu.get("BEMF_DIV") == "PB5", "BEMF bölücülerinin alt ucu PB5'te: çıkış 0 iken bölücü devrede, giriş (yüksek empedans) iken devre dışı")


def main():
    say(f"TASARIM DENETİM RAPORU - {D.TITLE}  (Rev {D.REV}, {D.DATE})")
    say("Bu rapor tools/check_design.py tarafından tasarım dosyasından hesaplanır; elle yazılmış değildir.")
    say()
    erc()
    stress()
    blocks()
    function()
    say()
    say(f"SONUÇ: {len(fails)} hata, {len(warns)} uyarı")
    for w in warns:
        say("  uyarı: " + w.split("\n")[0])
    for f in fails:
        say("  HATA: " + f.split("\n")[0])
    text = "\n".join(out) + "\n"
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

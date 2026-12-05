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
    fed = {"VIN": "J1 klemensi", "VBUS": "F1 sigortası", "+12V": "L1 (U2 düşürücü çıkışı)", "+3.3VA": "FB1 ferrit",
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
    if net in ("VIN", "VBUS", "BK_SW") or net.startswith("PH_"):
        return (V_SUP_MAX, V_FAULT)
    if net.startswith(("BST_", "GH")):
        return (V_SUP_MAX + 12.6, V_FAULT + 12.6)
    if net in ("+12V", "BK_RIP") or net.startswith(("BSTD_", "GL")):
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
        if p["sym"] != "Device:R" or p["ref"] in ("R37", "R47", "R57"):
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
    ra, rb, rg_, rf = (val(x) for x in ("R13", "R14", "R15", "R16"))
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
    check(abs(g0 - 20.1) < 0.2 and abs(o0 - 1.65) < 0.02, f"kazanç {g0:.2f}, sıfır akım çıkışı {o0:.3f} V, ölçek {1e3*g0*rs:.1f} mV/A, tam skala +-{fs:.0f} A")
    check(max(abs(g / g0 - 1) for g in gs) <= 0.04, f"%1 dirençlerle kazanç hatası en çok +-{100*max(abs(g/g0-1) for g in gs):.1f} % (şönt %1 ayrıca)")
    oerr = max(abs(o - o0) for o in os_)
    check(oerr <= 0.15, f"%1 dirençlerle sıfır noktası kayması en çok +-{1e3*oerr:.0f} mV = +-{oerr/(g0*rs):.1f} A - yazılım her çalıştırmada sıfırlar",
          "ölçüm aralığının %10'u")
    check(fs >= I_PEAK * 1.2, f"tam skala {fs:.0f} A >= tepe akım {I_PEAK:.0f} A x 1,2")

    # ---- dividers into the ADC  [DS ST DS12589 Rev 6]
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
    say(f"      kondansatörler {V_NOM:.0f} V -> {V_OV_TRIP:.0f} V arasında yalnız {e_cap:.1f} J frenleme enerjisi alabilir; fren direnci YOK")
    say(f"      giriş akımı {P_SHAFT:.0f} W milde: {iin:.1f} A ({V_NOM:.0f} V), {P_SHAFT/EFF/36:.1f} A (36 V)")
    i36 = P_SHAFT / EFF / 36
    check(V_SUP_MAX <= 58, f"sigorta anma gerilimi 58 V DC >= besleme en çok {V_SUP_MAX:.0f} V (standart 32 V oto sigortası UYGUN DEĞİL)")
    check(iin <= 0.8 * 20, f"sigorta 20 A: sürekli giriş akımı {iin:.1f} A = %{100*iin/20:.0f}", "%80")
    check(i36 <= 0.8 * 20, f"besleme 36 V'a düşerse {i36:.1f} A = %{100*i36/20:.0f} -> sürekli tam yükte sigorta sıcaklığını prototipte ölçün",
          "%80", warn=True)
    check(iin <= 22.5 and iin <= 24, f"giriş klemensi MKDS 3 (24 A) ve sigorta yuvası (22,5 A sürekli) >= {iin:.1f} A")
    i2t = 0.5 * 4 * val("C1") * V_SUP_MAX ** 2 / 0.03
    say(f"      canlı kaynağa takılınca kondansatör dolma darbesi ~{i2t:.0f} A2s (30 mOhm devre direnciyle): bıçak sigorta dayanır,")
    say("      SMD sigortalar (20 A: 108-356 A2s, kesme kapasitesi 300 A) bu yüzden SEÇİLMEDİ  [Bourns SF-2923HC / SF-3812F]")


def main():
    say(f"TASARIM DENETİM RAPORU - {D.TITLE}  (Rev {D.REV}, {D.DATE})")
    say("Bu rapor tools/check_design.py tarafından tasarım dosyasından hesaplanır; elle yazılmış değildir.")
    say()
    erc()
    stress()
    blocks()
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

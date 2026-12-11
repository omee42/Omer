"""Single source of truth for the 500 W sensorless BLDC driver, Rev K.

Rev K replaces the processor, the three gate drivers, the 12 V buck converter, the 3.3 V regulator and the
current / BEMF measuring circuits of Rev J by ONE integrated controller (TI MCF8329HS: code-free sensorless FOC,
three-phase gate driver, single-shunt current sensing).  No firmware: the settings are written once over I2C and
kept in the controller's own EEPROM.  The pin-compatible MCT8329A (trapezoidal control) and MCF8329A fit the same
footprint.

Every part carries its electrical connections (pin -> net) and its PCB position.  gen_sch.py and gen_pcb.py both
read PARTS, so the schematic and the board cannot drift apart.

Sources checked for this file: TI SLLSG20A (MCF8329HS data sheet, Nov 2026), TI SLVUDK0 (MCF8329HSEVM schematic,
bill of materials and layout), TI SLPS414B (CSD19532Q5B), TI SLPS395 (CSD18534Q5A), TI TL331 data sheet,
TI SNVS629F (LM5050-1), Bourns CSS2H-2512, Vishay 28730 (AC07), Vishay 63826 (Si4190ADY).
"""

PROJECT = "bldc_surucu_revk"
TITLE = "500 W Sensörsüz BLDC Motor Sürücü - 40 VDC - tek entegreli (MCF8329HS)"
REV = "K"
DATE = "2026-12-11"

# ---------------------------------------------------------------- footprints
R0603 = "Resistor_SMD:R_0603_1608Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
R1206 = "Resistor_SMD:R_1206_3216Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
CPOL = "Capacitor_THT:CP_Radial_D16.0mm_P7.50mm"
SOIC8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SOT235 = "Package_TO_SOT_SMD:SOT-23-5"
SOD123 = "Diode_SMD:D_SOD-123"
TSOT6 = "Package_TO_SOT_SMD:TSOT-23-6"
TOLL = "Package_TO_SOT_SMD:Infineon_PG-HSOF-8-1"
SMA = "Diode_SMD:D_SMA"
SMC = "Diode_SMD:D_SMC"
LED0603 = "LED_SMD:LED_0603_1608Metric"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal"
MPT3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-3-2.54_1x03_P2.54mm_Horizontal"
MPT4 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-4-2.54_1x04_P2.54mm_Horizontal"
HDR2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
HDR4 = "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical"
NETTIE = "NetTie:NetTie-2_SMD_Pad0.5mm"
TPAD = "TestPoint:TestPoint_Pad_D1.5mm"
HOLE = "MountingHole:MountingHole_3.2mm_M3"
# project library (kicad/bldc_surucu.pretty, kicad/bldc_surucu.kicad_sym)
QFN36 = "bldc_surucu:WQFN-36-1EP_4x5mm_P0.4mm_EP2.7x3.7mm_TI-REE"
PQFN = "bldc_surucu:PQFN-8_5x6mm_TI-Q5_Infineon-TDSON-8"
RPOWH = "bldc_surucu:R_Vishay_AC07_Yatay_P33.0mm"
NFET8 = "Transistor_FET:CSD17578Q5A"      # 5 x 6 mm MOSFET symbol: pins 1-3 source, 4 gate, 5 drain

# ---------------------------------------------------------------- board geometry (mm)
# Floor plan, left to right (see README, "Yerleşim kuralları"):
#   supply entry + bulk capacitors | heat-sink screw | three half-bridge columns, controller below them |
#   heat-sink screw | brake (footprints only)
BOARD_W, BOARD_H = 127.0, 64.0
TERM_Y = 6.0                      # screw terminal pin row along the top edge
XC = {"U": 57.0, "V": 73.5, "W": 90.0}      # centre line of each half-bridge column (16.5 mm pitch)
GR_DY = 5.2                       # gate resistors: this far below the MOSFET centre
FET_DX = -2.8                     # MOSFET centre relative to the column centre (the phase strip runs on its right)
Y_HS, Y_LS = 24.5, 35.7           # centre of the high-side / low-side MOSFET row ("half-bridge stack", TI SLVA959 6.2)
Y_BUS = (43.3, 46.9)              # low-side source bus (LSS): all three low-side sources -> shunt
U1_X, U1_Y = XC["V"], 55.25       # controller: centred under the bridge, gate pins facing the MOSFETs
SH_X, SH_Y = 60.5, 53.5           # the single current shunt, next to the controller's sense pins
CAPS = [(30.2, 24.5), (13.5, 24.5), (30.2, 41.2), (13.5, 41.2)]     # bulk capacitors, at the supply entry
J7_X, J8_X, UI_Y = 10.0, 21.0, 60.0

PARTS = []


def P(ref, value, sym, fp, pins, pcb, **fields):
    """pcb = (x, y, rot)"""
    PARTS.append(dict(ref=ref, value=value, sym=sym, fp=fp, pins=dict(pins), sch=None, pcb=pcb, fields=fields))


def R(ref, val, a, b, pcb, fp=R0603, **f):
    f.setdefault("tol", "1%")
    P(ref, val, "Device:R", fp, {"1": a, "2": b}, pcb, **f)


# ceramic capacitors written without a voltage: value -> (rated voltage, dielectric)
CAP_DEFAULT = {"100n": (50, "X7R"), "10n": (50, "X7R"), "1n": (50, "C0G"), "4n7": (50, "C0G")}


def C(ref, val, a, b, pcb, fp=C0603, **f):
    """every ceramic capacitor carries its rated voltage (vr) and dielectric (diel) for the BOM and the checks"""
    if "/" in val:
        vr = int(val.split("/")[1].rstrip("V"))
        diel = "X7R veya X7S" if val.startswith("10u") else "X7R"
    else:
        vr, diel = CAP_DEFAULT[val]
    f.setdefault("vr", str(vr))
    f.setdefault("diel", diel)
    P(ref, val, "Device:C", fp, {"1": a, "2": b}, pcb, **f)


DNP_SNB = "TAKILMAZ (boş yer) - prototipte ölçülen çınlamaya göre takılır, yazan değer başlangıç önerisidir"
DNP_BRK = "TAKILMAZ (boş yer) - yalnız entegrenin aktif frenlemesi yetmezse takılır (fren devresi)"

# ====================================================================== 1. supply input, reverse-polarity protection, DC bus
# No fuse on the board (owner's decision, Rev H): the supply line must carry one.
# Ideal diode exactly as in Rev J (LM5050-1 + 100 V MOSFET; verified against TI SNVS629F, Infineon IPT015N10N5).
XI = 36.0
QX, QY = XI - 5.0, 7.6
UX = XI - 13.1
P("J1", "40VDC GİRİŞ", "Connector:Screw_Terminal_01x02", TB2, {"1": "GND", "2": "VIN"}, (XI - 18.92, TERM_Y, 180),
  mpn="Phoenix MKDS 3/2-5,08",
  note="Sol kutup = +40V, sağ kutup = GND. KARTTA SİGORTA YOKTUR: besleme hattına 20 A, en az 60 V DC anmalı sigorta konmalıdır")
P("Q7", "IPT015N10N5", "Device:Q_NMOS_GSD", TOLL, {"G": "RP_G", "S": "VIN", "D": "VBUS"}, (QX, QY, 270),
  mpn="Infineon IPT015N10N5 (100 V, 1,5 mOhm, TOLL / PG-HSOF-8)",
  note="Ters besleme koruması: ideal diyot MOSFET'i (kaynak = giriş tarafı, akaç = bara)")
P("U7", "LM5050MK-1", "Power_Management:LM5050-1", TSOT6,
  {"VS": "RP_VS", "GND": "RP_GND", "OFF": "RP_GND", "IN": "VIN", "GATE": "RP_G", "OUT": "VBUS"}, (UX, 5.35, 0),
  mpn="TI LM5050MK-1/NOPB", note="İdeal diyot denetleyici")
C("C79", "100n/100V", "RP_VS", "RP_GND", (UX - 1.2, 8.75, 90))
R("R70", "100R", "VBUS", "RP_VS", (UX - 1.2, 11.9, 90))
SCH = "BAT46W (100 V Schottky, SOD-123)"
P("D15", "BAT46W", "Device:D_Schottky", SOD123, {"K": "VIN", "A": "RP_GND"}, (UX + 1.4, 9.6, 270), mpn=SCH,
  note="Ters beslemede U7'nin GND bacağını giriş gerilimine bağlar")
P("D16", "BAT46W", "Device:D_Schottky", SOD123, {"K": "GND", "A": "RP_GND"}, (XI - 15.0, 14.75, 0), mpn=SCH,
  note="Ters beslemede U7'yi kart GND'sinden ayırır")
P("D17", "BAT46W", "Device:D_Schottky", SOD123, {"K": "VBUS", "A": "GND"}, (43.2, 23.4, 180), mpn=SCH,
  note="Ters beslemede barayı -0,3 V'ta tutar")
C("C80", "2u2/100V", "VIN", "GND", (6.3, 10.6, 270), fp=C1210)
P("D1", "SMCJ48A", "Device:D_Zener", SMC, {"K": "VBUS", "A": "GND"}, (43.3, 18.2, 180), mpn="SMCJ48A",
  note="Tek yönlü TVS, katot VBUS")
for i, (cx, cy) in enumerate(CAPS):
    P(f"C{i+1}", "1000uF/63V", "Device:C_Polarized", CPOL, {"1": "VBUS", "2": "GND"}, (cx, cy - 3.75, 270),
      vr="63", diel="Al. elektrolitik 105 °C",
      mpn="Panasonic EEUFS1J102 (FS serisi, 16x25 mm, 2,99 A rms, 10000 h)")

# ====================================================================== 2. controller
# MCF8329HS pin table: TI SLLSG20A table 5-1; support parts: table 7-1 and the EVM schematic (SLVUDK0 figure 4-1).
# The controller is rotated by 180 degrees on the board: its gate-drive pins then face the MOSFETs, its logic pins
# the bottom edge.  Seen that way phase C lies on the left, B in the middle and A on the right, so
#   motor terminal U = controller phase C,  V = phase B,  W = phase A.
IC_PH = {"U": "C", "V": "B", "W": "A"}
mcf = {
    "PVDD": "PVDD", "VREG": "VREG", "GCTRL": "GCTRL", "AVDD": "AVDD", "DVDD": "DVDD",
    "SPEED/WAKE": "SPEED_WAKE", "SPEED_ANA": "SPEED_ANA", "DIR": "DIR", "BRAKE": "BRAKE", "DRVOFF": "DRVOFF",
    "EXT_CLK": "GND", "SDA": "SDA", "SCL": "SCL", "FG": "FG", "nFAULT": "NFAULT",
    "CPH": "CPH", "CPL": "CPL", "GVDD": "GVDD", "LSS": "LSS", "SP": "SP", "SN": "SN",
    "DGND": "GND", "GND": "GND", "AGND": "GND", "EP": "GND",
}
for ph, x in IC_PH.items():
    mcf.update({f"BST{x}": f"BST_{ph}", f"GH{x}": f"GH_{ph}", f"SH{x}": f"SH_{ph}", f"GL{x}": f"GL_{ph}"})
P("U1", "MCF8329HS", "bldc_surucu:MCF8329HS", QFN36, mcf, (U1_X, U1_Y, 180),
  mpn="TI MCF8329HSIREER (UL tanınmış sürümü: MCF8329HSULIREER; aynı ayak izine MCT8329A1IREER de oturur)",
  note="Yazılımsız sensörsüz FOC denetleyici + kapı sürücü. Ayarlar I2C ile yüklenir (J5)")
# supply pin: a small series resistor, the two capacitors of the data sheet and its own TVS.  The bus may reach
# 52 V and the pin's limit is 65 V, so fast spikes are kept off the pin (they stay on the 100 V MOSFETs).
R("R90", "2R2", "VBUS", "PVDD", (95.0, 50.2, 180), fp=R0805)
C("C91", "100n/100V", "PVDD", "GND", (78.1, 55.85, 0))
C("C90", "10u/100V", "PVDD", "GND", (91.0, 52.0, 270), fp=C1210)
P("D22", "SMAJ48A", "Device:D_Zener", SMA, {"K": "PVDD", "A": "GND"}, (95.2, 54.8, 270), mpn="SMAJ48A",
  note="Denetleyicinin besleme bacağını korur (kırılma >= 53,3 V)")
C("C92", "470n/100V", "CPH", "CPL", (83.9, 54.1, 270), fp=C1206)
C("C93", "10u/35V", "GVDD", "GND", (81.4, 51.9, 90), fp=C1206)
C("C94", "2u2/10V", "AVDD", "GND", (68.9, 57.3, 270))
C("C96", "1u/16V", "DVDD", "GND", (75.3, 61.2, 270))
C("C97", "1u/16V", "VREG", "GND", (77.0, 59.2, 270))
# digital core supply through an external MOSFET (data sheet 7.3.4.3, the EVM's Q7): without it the controller
# would burn about 1.4 W of its own at 48 V.  R91 takes part of the voltage and keeps bus spikes off the 60 V part.
P("Q9", "CSD18534Q5A", NFET8, PQFN, {"G": "GCTRL", "D": "VREG_D", "S": "VREG"}, (82.3, 60.2, 270),
  mpn="TI CSD18534Q5A (60 V, mantık seviyeli; veri sayfasının örnek parçası)",
  note="Denetleyicinin sayısal beslemesini taşır (ısı entegrede değil bu parçada kalır)")
R("R91", "470R", "VBUS", "VREG_D", (89.4, 60.9, 180), fp=R2512, tol="5%")
C("C99", "100n/100V", "VREG_D", "GND", (87.9, 57.1, 90), fp=C0805)
C("C100", "4n7", "GCTRL", "GND", (78.9, 59.4, 270))
# bootstrap capacitors, one per phase, at the controller pins
for ph, (bx, by, brot) in {"U": (71.2, 48.4, 180), "V": (74.7, 48.4, 180), "W": (78.9, 51.9, 90)}.items():
    cb = 40 + 10 * "UVW".index(ph)
    C(f"C{cb}", "1u/25V", f"BST_{ph}", f"SH_{ph}", (bx, by, brot), fp=C0805)

# ====================================================================== 3. three half bridges + single shunt
FETM = "TI CSD19532Q5B (100 V, 4,9 mOhm)  /  Infineon BSC040N10NS5 (onaylı eşdeğer)"
for k, ph in enumerate("UVW"):
    xc = XC[ph]
    fx = xc + FET_DX
    rb, cb = 30 + 10 * k, 40 + 10 * k
    PHN = f"PH_{ph}"
    P(f"Q{2*k+1}", "CSD19532Q5B", NFET8, PQFN, {"G": f"GHG_{ph}", "D": "VBUS", "S": PHN}, (fx, Y_HS, 90), mpn=FETM)
    P(f"Q{2*k+2}", "CSD19532Q5B", NFET8, PQFN, {"G": f"GLG_{ph}", "D": PHN, "S": "LSS"}, (fx, Y_LS, 90), mpn=FETM)
    # gate resistors right at the gate pins; the far pad drops to inner layer 2 and runs to the controller
    R(f"R{rb+1}", "10R", f"GH_{ph}", f"GHG_{ph}", (fx + 1.905, Y_HS + GR_DY, 90))
    R(f"R{rb+2}", "100k", f"GHG_{ph}", PHN, (fx + 3.5, Y_HS + GR_DY, 270))
    R(f"R{rb+3}", "10R", f"GL_{ph}", f"GLG_{ph}", (fx + 1.905, Y_LS + GR_DY, 90))
    R(f"R{rb+4}", "100k", f"GLG_{ph}", "LSS", (fx + 3.5, Y_LS + GR_DY, 270))
    # Kelvin tap of the switch node for the controller's SHx pin (net tie at the high-side source, as on the EVM)
    P(f"NT{k+1}", "NetTie", "Device:NetTie_2", NETTIE, {"1": PHN, "2": f"SH_{ph}"}, (fx + 0.635, Y_HS + 3.65, 270),
      note="Kelvin ucu (anahtarlama düğümü)")
    # ceramic bus capacitors directly above the high-side drain
    C(f"C{cb+3}", "2u2/100V", "VBUS", "GND", (xc - 7.0, 15.3, 90), fp=C1210)
    C(f"C{cb+6}", "2u2/100V", "VBUS", "GND", (xc - 3.7, 15.3, 90), fp=C1210)
    C(f"C{cb+4}", "100n/100V", "VBUS", "GND", (xc - 1.0, 15.45, 90), fp=C0805)
    # RC snubber from the switch node to ground: PADS ONLY
    R(f"R{rb+9}", "4R7", PHN, f"SNB_{ph}", (xc + 6.2, 37.5, 270), fp=R1206, tol="5%", dnp=DNP_SNB)
    C(f"C{cb+5}", "1n/100V", f"SNB_{ph}", "GND", (xc + 6.2, 41.6, 270), fp=C0805, diel="C0G", dnp=DNP_SNB)
    P(f"J{2+k}", f"MOTOR {ph}", "Connector:Screw_Terminal_01x02", TB2, {"1": PHN, "2": PHN}, (xc + 6.34, TERM_Y, 180),
      mpn="Phoenix MKDS 3/2-5,08", note="İki kutup da aynı faz")
# one shunt for all three phases, between the low-side source bus and ground; Kelvin taps as on Rev J
P("R37", "2m", "Device:R", R2512, {"1": "LSS", "2": "GND"}, (SH_X, SH_Y, 270),
  mpn="Bourns CSS2H-2512K-2L00F (2 mOhm, 5 W)  /  Vishay WSLP25122L000FEA (3 W)", tol="1%")
P("NT4", "NetTie", "Device:NetTie_2", NETTIE, {"1": "LSS", "2": "ISP"}, (SH_X, SH_Y - 1.3, 270), note="Kelvin ucu")
P("NT5", "NetTie", "Device:NetTie_2", NETTIE, {"1": "GND", "2": "ISN"}, (SH_X, SH_Y + 1.3, 90), note="Kelvin ucu")
R("R35", "0R", "ISP", "SP", (65.05, 53.25, 0), tol="-")
R("R36", "0R", "ISN", "SN", (65.05, 55.0, 0), tol="-")
C("C38", "1n", "SP", "SN", (67.4, 54.125, 270),
  dnp="TAKILMAZ (boş yer) - akım ölçümünde gürültü görülürse takılır")

# ====================================================================== 4. control inputs
# Every field terminal survives a short to GND and a wrongly applied +24 V (up to 30 V): series resistor at the
# terminal, low-leakage clamp diode pair and filter capacitor at the controller side.
BAV = "BAV199 (düşük kaçaklı çift diyot, SOT-23)  -  Infineon / Nexperia / onsemi"
P("J7", "POT 10k", "Connector:Screw_Terminal_01x03", MPT3, {"1": "POT_REF", "2": "POT_IN", "3": "GND"}, (J7_X, UI_Y, 0),
  mpn="Phoenix MPT 0,5/3-2,54", note="1: pot üst ucu (~3 V)  2: orta uç  3: GND  (10k lineer pot)")
P("J8", "KUMANDA", "Connector:Screw_Terminal_01x04", MPT4,
  {"1": "CTL_V", "2": "START_T", "3": "DIR_T", "4": "GND"}, (J8_X, UI_Y, 0), mpn="Phoenix MPT 0,5/4-2,54",
  note="START ve YÖN: 1 numaralı uca (V+) kuru kontak; +30 V'a kadar yanlış bağlantıya dayanır")
P("D13", "BAT46W", "Device:D_Schottky", SOD123, {"K": "POT_VS", "A": "AVDD"}, (21.85, 48.7, 180), mpn=SCH)
R("R69", "220R", "POT_VS", "POT_REF", (J7_X, 53.9, 270))
R("R66", "1k", "POT_VS", "CTL_V", (J8_X, 53.9, 270))
R("R64", "22k", "POT_IN", "SPEED_ANA", (J7_X + 2.54, 53.9, 90))
R("R65", "1M", "SPEED_ANA", "GND", (44.0, 55.2, 90), note="Pot ucu koparsa hız komutunu sıfıra çeker")
C("C74", "100n", "SPEED_ANA", "GND", (46.0, 55.2, 90))
P("D14", "BAV199", "Diode:BAV99", SOT23, {"1": "GND", "2": "AVDD", "3": "SPEED_ANA"}, (49.0, 55.5, 0), mpn=BAV)
R("R67", "22k", "START_T", "SPEED_WAKE", (J8_X + 2.54, 53.9, 90))
R("R68", "220k", "SPEED_WAKE", "GND", (44.0, 51.2, 90))
C("C75", "100n", "SPEED_WAKE", "GND", (46.0, 51.2, 90))
P("D11", "BAV199", "Diode:BAV99", SOT23, {"1": "GND", "2": "AVDD", "3": "SPEED_WAKE"}, (49.0, 51.5, 0), mpn=BAV)
R("R60", "22k", "DIR_T", "DIR", (J8_X + 5.08, 53.9, 90))
R("R61", "220k", "DIR", "GND", (35.0, 51.2, 90))
C("C76", "100n", "DIR", "GND", (37.0, 51.2, 90))
P("D12", "BAV199", "Diode:BAV99", SOT23, {"1": "GND", "2": "AVDD", "3": "DIR"}, (40.0, 51.5, 0), mpn=BAV)
# controller housekeeping
R("R92", "5k1", "AVDD", "FG", (63.4, 62.2, 0))
R("R93", "5k1", "AVDD", "NFAULT", (66.7, 62.2, 0))
R("R94", "5k1", "AVDD", "SDA", (46.4, 61.6, 90))
R("R95", "5k1", "AVDD", "SCL", (48.3, 61.6, 90))
R("R96", "10k", "BRAKE", "GND", (73.7, 61.7, 270))
P("J5", "I2C", "Connector_Generic:Conn_01x04", HDR4, {"1": "AVDD", "2": "SDA", "3": "SCL", "4": "GND"},
  (35.6, 61.6, 90), note="Ayar yükleme: 3V3 / SDA / SCL / GND (3,3 V seviye)")
# over-temperature switch of the heat sink (normally closed) between DRVOFF and GND: open = all MOSFETs off.
# R99 bridges the input while no switch is fitted.
P("J9", "TERMIK", "Connector_Generic:Conn_01x02", HDR2, {"1": "DRVOFF_T", "2": "GND"}, (52.0, 61.6, 90),
  note="Soğutucuya takılan normalde kapalı termik anahtar (ör. 90 °C); takılınca R99 sökülür")
R("R98", "10k", "AVDD", "DRVOFF", (57.2, 61.6, 90))
R("R100", "1k", "DRVOFF_T", "DRVOFF", (54.8, 58.3, 0))
R("R99", "0R", "DRVOFF_T", "GND", (51.4, 58.3, 0), tol="-", note="Termik anahtar takılınca SÖKÜLÜR")
C("C101", "100n", "DRVOFF", "GND", (56.9, 56.2, 0))
P("D2", "YEŞİL", "Device:LED", LED0603, {"1": "GND", "2": "LED_PWR"}, (35.0, 58.0, 0), note="3V3 var")
R("R3", "1k", "AVDD", "LED_PWR", (38.2, 58.0, 0))
P("D4", "KIRMIZI", "Device:LED", LED0603, {"1": "NFAULT", "2": "LED_FLT"}, (42.2, 58.0, 0), note="HATA")
R("R12", "680R", "AVDD", "LED_FLT", (45.4, 58.0, 0))
# test pads (no parts): production test and commissioning
TPS = {"TP1": ("VBUS", (41.6, 12.6)), "TP2": ("GND", (38.6, 12.6)), "TP3": ("AVDD", (31.4, 51.2)),
       "TP4": ("GVDD", (83.9, 50.3)), "TP6": ("FG", (60.4, 62.4)), "TP7": ("NFAULT", (40.6, 54.6)),
       "TP8": ("SPEED_ANA", (52.5, 54.6)), "TP9": ("BRAKE", (71.4, 62.3)), "TP10": ("GND", (100.6, 60.6))}
for ref, (net, xy) in TPS.items():
    P(ref, net, "Connector:TestPoint", TPAD, {"1": net}, xy + (0,), pad="test noktası")

# ====================================================================== 5. brake chopper: FOOTPRINTS ONLY
# The controller brakes the motor without pumping the bus ("active braking", data sheet 7.3.18).  If that turns
# out to be too slow for the shearing machine, this self-contained chopper is fitted: a comparator with a 0.5 %
# reference switches two wirewound resistors across the bus above 50 V.  It needs nothing from the controller.
BX = 110.5
RBRK = ("Vishay AC07, 8,2 Ohm %5, 7 W tel sargılı. Düz bacaklı: AC07000008208JAC00 (33 mm aralıkla bükülerek takılır). "
        "Fabrika bükümlü (kod, Vishay 28730 kodlama tablosundan; satıcıdan doğrulanmalı): AC07000E08208JLB00")
for ref, x in (("R80", BX), ("R81", BX + 9.0)):
    P(ref, "8R2", "Device:R", RPOWH, {"1": "BRK_SW", "2": "VBUS"}, (x, 27.0, 270), mpn=RBRK, tol="5%", dnp=DNP_BRK)
P("Q8", "Si4190ADY", "Transistor_FET:IRF8721PBF-1", SOIC8, {"G": "BRK_G", "D": "BRK_SW", "S": "GND"},
  (BX + 4.5, 20.0, 270), mpn="Vishay Si4190ADY-T1-GE3 (100 V, 8,8 mOhm, SO-8)", dnp=DNP_BRK)
P("D21", "ES1D", "Device:D", SMA, {"K": "VBUS", "A": "BRK_SW"}, (BX + 12.0, 21.5, 270),
  mpn="ES1D (200 V, 1 A, ultra hızlı)", dnp=DNP_BRK)
R("R1", "39k", "VBUS", "BRK_DIV", (BX - 2.2, 8.4, 90), fp=R1206, tol="0.1%", dnp=DNP_BRK)
R("R2", "2k05", "BRK_DIV", "GND", (BX - 2.2, 13.0, 90), tol="0.1%", dnp=DNP_BRK)
C("C5", "10n", "BRK_DIV", "GND", (BX - 0.6, 13.3, 90), dnp=DNP_BRK)
R("R85", "3k9", "VBUS", "BRK_12", (BX + 12.9, 11.9, 90), fp=R2512, tol="5%", dnp=DNP_BRK)
P("D23", "BZT52C12", "Device:D_Zener", SOD123, {"K": "BRK_12", "A": "GND"}, (BX + 7.9, 15.0, 0),
  mpn="BZT52C12 (12 V, 0,5 W, SOD-123)", dnp=DNP_BRK)
C("C83", "1u/25V", "BRK_12", "GND", (BX + 4.7, 12.05, 0), fp=C0805, dnp=DNP_BRK)
R("R86", "6k8", "BRK_12", "BRK_REF", (BX + 8.2, 12.1, 0), dnp=DNP_BRK)
P("U9", "TL431B", "Reference_Voltage:TL431DBZ", SOT23, {"K": "BRK_REF", "REF": "BRK_REF", "A": "GND"},
  (BX + 8.8, 9.2, 0), mpn="TI TL431BIDBZR (2,495 V, %0,5)", dnp=DNP_BRK)
P("U10", "TL331", "Comparator:TL331", SOT235, {"+": "BRK_P", "-": "BRK_REF", "V+": "BRK_12", "V-": "GND", "~": "BRK_GD"},
  (BX + 1.5, 8.0, 0), mpn="TI TL331IDBVR (açık kollektör karşılaştırıcı, 2-36 V)", dnp=DNP_BRK)
R("R89", "1k", "BRK_DIV", "BRK_P", (BX + 1.0, 11.7, 90), dnp=DNP_BRK)
R("R88", "1M", "BRK_P", "BRK_GD", (BX + 5.25, 6.6, 0), dnp=DNP_BRK)
R("R87", "4k7", "BRK_12", "BRK_GD", (BX + 5.25, 8.4, 0), dnp=DNP_BRK)
C("C82", "100n", "BRK_12", "GND", (BX + 5.25, 10.2, 0), dnp=DNP_BRK)
R("R82", "10R", "BRK_GD", "BRK_G", (BX + 2.6, 14.7, 270), dnp=DNP_BRK)
R("R83", "10k", "BRK_G", "GND", (BX + 0.2, 17.5, 180), dnp=DNP_BRK)

MOUNT_HOLES = [(4.0, 4.0), (44.5, 30.0), (102.5, 30.0), (BOARD_W - 4.0, 4.0), (4.0, 60.0)]
HEATSINK = (47.0, 19.5, 100.0, 39.0)      # bottom side: area pressed against the heat-sink bar (no through-hole parts)

# intentionally unconnected pins
NC_PINS = {}

NETCLASS = {   # name -> (track width, clearance, [net name prefixes])
    "Power": (1.0, 0.3, ["VBUS", "VIN", "PH_", "BRK_SW"]),
    "Supply": (0.4, 0.2, ["GVDD", "AVDD", "PVDD", "VREG", "BST_", "GH", "GL", "SH_", "LSS", "BRK_1", "BRK_G"]),
}

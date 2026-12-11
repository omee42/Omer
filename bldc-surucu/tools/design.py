"""Single source of truth for the 500 W sensorless BLDC driver.

Every part carries its electrical connections (pin -> net) and its PCB position.
gen_sch.py and gen_pcb.py both read PARTS, so the schematic and the board cannot
drift apart.  Where a part is drawn on the schematic pages is decided in gen_sch.py;
the "sch" slot kept with each part here dates from the first single-sheet drawing
and is no longer read.
"""

PROJECT = "bldc_surucu_500w"
TITLE = "500 W Sensörsüz BLDC Motor Sürücü - 40 VDC"
REV = "J"
DATE = "2026-12-11"

# ---------------------------------------------------------------- footprints
R0603 = "Resistor_SMD:R_0603_1608Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
R1206 = "Resistor_SMD:R_1206_3216Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
CPOL = "Capacitor_THT:CP_Radial_D16.0mm_P7.50mm"
TO220 = "Package_TO_SOT_THT:TO-220-3_Vertical"
SOIC8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
HSOP8 = "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.95x4.9mm_Mask2.71x3.4mm_ThermalVias"
SOT223 = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SOD123 = "Diode_SMD:D_SOD-123"
TSOT6 = "Package_TO_SOT_SMD:TSOT-23-6"
TOLL = "Package_TO_SOT_SMD:Infineon_PG-HSOF-8-1"
LQFP64 = "Package_QFP:LQFP-64_10x10mm_P0.5mm"
SMA = "Diode_SMD:D_SMA"
RPOWH = "bldc_surucu:R_Vishay_AC07_Yatay_P33.0mm"   # 7 W wirewound resistor lying down on kinked leads (project library)
SMC = "Diode_SMD:D_SMC"
LED0603 = "LED_SMD:LED_0603_1608Metric"
L1260 = "Inductor_SMD:L_Bourns_SRR1260"
FB0603 = "Inductor_SMD:L_0603_1608Metric"
XTAL = "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal"
MPT3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-3-2.54_1x03_P2.54mm_Horizontal"
MPT4 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-4-2.54_1x04_P2.54mm_Horizontal"
HDR4 = "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical"
HDR5 = "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical"
NETTIE = "NetTie:NetTie-2_SMD_Pad0.5mm"
SWPUSH = "Button_Switch_SMD:SW_SPST_TL3342"
HOLE = "MountingHole:MountingHole_3.2mm_M3"
# ---------------------------------------------------------------- board geometry (mm)
BOARD_W, BOARD_H = 180.0, 67.5
FET_Y = 64.2                      # TO-220 pin row, tabs face the bottom board edge
TERM_Y = 6.0                      # screw terminal pin row along the top edge
CAP_Y = 23.5                      # centre line of the bulk capacitor row
X0 = {"U": 76.0, "V": 104.0, "W": 132.0}   # x of low-side source pin per phase
J6_Y, J5_Y = 10.5, 24.5           # first pin of the SWD / UART headers on the left edge (below the corner mounting hole)

PARTS = []
BLOCKS = {}   # name -> (title, x, y, w, h): functional groups of the design (titles only, see module docstring)


def block(name, title, x, y, w, h):
    BLOCKS[name] = (title, x, y, w, h)


def P(ref, value, sym, fp, pins, sch, pcb, **fields):
    """sch = (block, x, y, rot), unused   pcb = (x, y, rot[, 'B'])"""
    PARTS.append(dict(ref=ref, value=value, sym=sym, fp=fp, pins=dict(pins),
                      sch=sch, pcb=pcb, fields=fields))


def g(col, row):
    """Grid slot for two-pin parts drawn horizontally inside a block."""
    return (24 + col * 46, 14 + row * 10.16)


def R(ref, val, a, b, sch, pcb, fp=R0603, **f):
    f.setdefault("tol", "1%")
    P(ref, val, "Device:R", fp, {"1": a, "2": b}, sch + (90,), pcb, **f)


# ceramic capacitors written without a voltage: value -> (rated voltage, dielectric)
CAP_DEFAULT = {"100n": (50, "X7R"), "10n": (50, "X7R"), "3n3": (50, "X7R"), "1u": (16, "X7R"), "4u7": (16, "X7R"),
               "12p": (50, "C0G"), "22p": (50, "C0G"), "220p": (50, "C0G"), "470p": (50, "C0G")}


def C(ref, val, a, b, sch, pcb, fp=C0603, **f):
    """every ceramic capacitor carries its rated voltage (vr) and dielectric (diel) for the BOM and the checks"""
    if "/" in val:
        vr = int(val.split("/")[1].rstrip("V"))
        diel = "X7R veya X5R" if val.startswith(("10u", "22u")) else "X7R"
    else:
        vr, diel = CAP_DEFAULT[val]
    f.setdefault("vr", str(vr))
    f.setdefault("diel", diel)
    P(ref, val, "Device:C", fp, {"1": a, "2": b}, sch + (90,), pcb, **f)


# ====================================================================== 1. power input / DC bus
block("PWR", "1. GÜÇ GİRİŞİ ve DC BARA  (40 VDC; sigorta kartın dışındadır)", 12, 14, 190, 72)
xu = X0["U"]
XI = xu - 2.0                     # the input group (J1, U7, Q7) sits 2 mm left of where the phase grid would put it:
                                  # room between the MOSFET and the motor terminal J2 (Rev J)
P("J1", "40VDC GİRİŞ", "Connector:Screw_Terminal_01x02", TB2, {"1": "GND", "2": "VIN"},
  ("PWR", 16, 16, 180), (XI - 18.92, TERM_Y, 180), mpn="Phoenix MKDS 3/2-5,08",
  note="Sol kutup = +40V, sağ kutup = GND. KARTTA SİGORTA YOKTUR: besleme hattına 20 A, en az 60 V DC anmalı sigorta konmalıdır")
P("D1", "SMCJ48A", "Device:D_Zener", SMC, {"K": "VBUS", "A": "GND"},
  ("PWR",) + g(2, 0) + (0,), (xu - 13.5, 37.4, 0), mpn="SMCJ48A", note="Tek yönlü TVS, katot VBUS")
# ---- reverse-polarity protection: ideal diode in the + line, after the fuse  (LM5050-1 + 100 V MOSFET)
#   forward: the MOSFET's body diode charges the bus, then U7 turns the channel on (drop = I x 1.5 mOhm)
#   reversed supply: source goes negative, U7's ground follows it through D15 (D16 blocks the board ground), the gate
#   stays at the source and the body diode blocks.  D17 keeps the bus from being pulled below ground by U7's own
#   supply current in that state.  Verified against TI SNVS629F and Infineon IPT015N10N5 Rev 2.4.
QX, QY = XI - 5.0, 7.6            # MOSFET centre: right of the input terminal, drain pad on the bus copper
UX = XI - 13.1                    # controller column between the terminal and the MOSFET
P("Q7", "IPT015N10N5", "Device:Q_NMOS_GSD", TOLL, {"G": "RP_G", "S": "VIN", "D": "VBUS"},
  ("PWR",) + g(1, 1) + (0,), (QX, QY, 270), mpn="Infineon IPT015N10N5 (100 V, 1,5 mOhm, TOLL / PG-HSOF-8)",
  note="Ters besleme koruması: ideal diyot MOSFET'i (kaynak = sigorta tarafı, akaç = bara)")
P("U7", "LM5050MK-1", "Power_Management:LM5050-1", TSOT6,
  {"VS": "RP_VS", "GND": "RP_GND", "OFF": "RP_GND", "IN": "VIN", "GATE": "RP_G", "OUT": "VBUS"},
  ("PWR",) + g(2, 1) + (0,), (UX, 5.35, 0), mpn="TI LM5050MK-1/NOPB", note="İdeal diyot denetleyici")
C("C79", "100n/100V", "RP_VS", "RP_GND", ("PWR",) + g(0, 5), (UX - 1.2, 8.75, 90))
R("R70", "100R", "VBUS", "RP_VS", ("PWR",) + g(1, 5), (UX - 1.2, 11.9, 90))
P("D15", "BAT46W", "Device:D_Schottky", SOD123, {"K": "VIN", "A": "RP_GND"},
  ("PWR",) + g(2, 5) + (0,), (UX + 1.4, 9.6, 270), mpn="BAT46W (100 V Schottky, SOD-123)",
  note="Ters beslemede U7'nin GND bacağını giriş gerilimine bağlar")
P("D16", "BAT46W", "Device:D_Schottky", SOD123, {"K": "GND", "A": "RP_GND"},
  ("PWR",) + g(3, 5) + (0,), (XI - 15.0, 14.75, 0), mpn="BAT46W (100 V Schottky, SOD-123)",
  note="Ters beslemede U7'yi kart GND'sinden ayırır")
P("D17", "BAT46W", "Device:D_Schottky", SOD123, {"K": "VBUS", "A": "GND"},
  ("PWR",) + g(3, 3) + (0,), (xu - 4.5, 36.0, 0), mpn="BAT46W (100 V Schottky, SOD-123)",
  note="Ters beslemede barayı -0,3 V'ta tutar (U7'nin birkaç mA'lik akımı için)")
C("C80", "2u2/100V", "VIN", "GND", ("PWR",) + g(0, 3), (XI - 18.1, 21.5, 90), fp=C1210)
# C4 stands 4.5 mm above the row: 10 mm of air between it and the nearest brake resistor (Rev J)
C4_Y = CAP_Y - 4.5
for i, (cx, cy) in enumerate([(xu - 8.0, CAP_Y), (X0["V"] - 8.0, CAP_Y), (X0["W"] - 8.0, CAP_Y), (X0["W"] + 19.5, C4_Y)]):
    P(f"C{i+1}", "1000uF/63V", "Device:C_Polarized", CPOL, {"1": "VBUS", "2": "GND"},
      ("PWR",) + g(i, 2) + (90,), (cx, cy - 3.75, 270),
      vr="63", diel="Al. elektrolitik 105 °C",
      mpn="Panasonic EEUFS1J102 (FS serisi, 16x25 mm, 2,99 A rms, 10000 h)")
# bus voltage divider.  0.1 % since Rev G: the brake threshold (50 V) has to lie between the highest supply (48 V) and
# the firmware over-voltage trip (52 V), so the divider must not eat the margin.  C5 = 10 n: 19 us, fast enough for the
# brake comparator, which watches this same pin.
# R1 stands on the edge of the bus pour in the empty strip between the control zone and the power input (Rev J):
# the measuring line leaves it towards the processor without passing the 12 V regulator's switching node.
R("R1", "39k", "VBUS", "BUS_SENSE", ("PWR",) + g(0, 4), (xu - 23.0, 36.5, 90), fp=R1206, tol="0.1%")
R("R2", "2k0", "BUS_SENSE", "GND", ("PWR",) + g(1, 4), (12.2, 28.9, 0), tol="0.1%")
C("C5", "10n", "BUS_SENSE", "GND", ("PWR",) + g(2, 4), (12.2, 31.2, 0))

# ---- brake chopper (Rev G).  A decelerating motor pumps its energy into the bus and a transformer supply cannot take
#   it back; the four bus capacitors hold only about 2 J between 40 V and 52 V.  When the bus passes 50 V, Q8 connects
#   two wirewound resistors across it and the energy turns into heat.
#   The MCU's own comparator COMP3 does the switching in hardware: its + input is PA0 (BUS_SENSE, the divider above),
#   its - input an internal DAC, its output PB7 (COMP3_OUT, AF8).  U8 only shifts PB7 to a 12 V gate drive.  While the
#   MCU is in reset PB7 floats, R84 holds the driver input low and the brake stays off.
#   Verified against Vishay AC series 28730 (pulse energy), Vishay Si4190ADY 63826, TI LM5109B, ST DS12589 / RM0440.
# Rev J: the brake has its own zone at the right-hand end of the board, beyond the last bus capacitor - away from
#   the processor's measuring circuits and from the supply input, between which it used to be wedged.  The two
#   resistors lie flat on kinked leads (the maker's own lead form, 33 mm pitch, body axis 8 mm above the board)
#   instead of standing 31 mm tall on one lead: this product vibrates.
BRK_X, BRK_Y = 165.0, 31.5         # pad 1 (switched end) of R80; R81 lies 9 mm to its right, both point down the board
Q8_X, Q8_Y = BRK_X + 5.5, 24.5     # brake MOSFET: drain row faces the resistors
U8_X, U8_Y = BRK_X - 0.6, 14.6           # its gate driver
RBRK = ("Vishay AC07, 8,2 Ohm %5, 7 W tel sargılı. Düz bacaklı: AC07000008208JAC00 (33 mm aralıkla bükülerek takılır). "
        "Fabrika bükümlü (kod, Vishay 28730 kodlama tablosundan; satıcıdan doğrulanmalı): AC07000E08208JLB00 / AC07000408208JLB00")
RBRKN = "Fren direnci: YATAY takılır, gövde karttan en az 4 mm yüksekte. Başka tip: tel sargılı, darbe enerjisi >= 28 J"
P("R80", "8R2", "Device:R", RPOWH, {"1": "BRK_SW", "2": "VBUS"}, ("PWR",) + g(0, 6) + (90,), (BRK_X, BRK_Y, 270),
  mpn=RBRK, tol="5%", note=RBRKN)
P("R81", "8R2", "Device:R", RPOWH, {"1": "BRK_SW", "2": "VBUS"}, ("PWR",) + g(1, 6) + (90,), (BRK_X + 9.0, BRK_Y, 270),
  mpn=RBRK, tol="5%", note=RBRKN)
P("Q8", "Si4190ADY", "Transistor_FET:IRF8721PBF-1", SOIC8, {"G": "BRK_G", "D": "BRK_SW", "S": "GND"},
  ("PWR", 150, 60, 0), (Q8_X, Q8_Y, 270), mpn="Vishay Si4190ADY-T1-GE3 (100 V, 8,8 mOhm, SO-8)")
P("D21", "ES1D", "Device:D", SMA, {"K": "VBUS", "A": "BRK_SW"},
  ("PWR",) + g(2, 6) + (0,), (BRK_X + 11.3, 26.2, 270), mpn="ES1D (200 V, 1 A, ultra hızlı)",
  note="Fren dirençlerinin endüktansı için serbest geçiş diyodu")
P("U8", "LM5109BMA", "Driver_FET:LM5109BMA", SOIC8,
  {"VDD": "+12V", "HI": "GND", "LI": "BRAKE", "VSS": "GND", "LO": "BRK_GD", "HS": "GND", "HB": "+12V"},
  ("PWR", 120, 60, 0), (U8_X, U8_Y, 0), mpn="LM5109BMA/NOPB",
  note="Yalnız alt çıkışı (LO) kullanılır; HO boştadır")
C("C81", "1u/25V", "+12V", "GND", ("PWR",) + g(3, 6), (U8_X, U8_Y - 4.3, 0), fp=C0805)
C("C82", "100n", "+12V", "GND", ("PWR",) + g(3, 7), (U8_X + 3.4, U8_Y - 4.3, 0))
R("R82", "10R", "BRK_GD", "BRK_G", ("PWR",) + g(2, 7), (Q8_X - 1.905, Q8_Y - 5.5, 270))
R("R83", "10k", "BRK_G", "GND", ("PWR",) + g(2, 8), (Q8_X - 4.4, Q8_Y - 2.5, 180))
R("R84", "10k", "BRAKE", "GND", ("PWR",) + g(1, 8), (U8_X - 0.8, U8_Y + 4.4, 0))
P("D2", "YEŞİL", "Device:LED", LED0603, {"1": "GND", "2": "LED_PWR"},
  ("PWR",) + g(3, 0) + (0,), (10.0, 3.0, 0), note="3V3 var")
R("R3", "1k", "+3V3", "LED_PWR", ("PWR",) + g(3, 1), (13.6, 3.0, 0))

# ====================================================================== 2. supplies
block("SUP", "2. BESLEME  40 V -> 12 V (LM5017 buck, ~200 kHz) -> 3.3 V (LDO)", 12, 90, 190, 108)
P("U2", "LM5017MR", "Regulator_Switching:LM5017MR", HSOP8,
  {"VIN": "VBUS", "RON": "BK_RON", "ULVO": "BK_UVLO", "RTN": "GND", "RTNPAD": "GND",
   "FB": "BK_FB", "VCC": "BK_VCC", "BST": "BK_BST", "SW": "BK_SW"},
  ("SUP", 40, 30, 0), (57.5, 47.5, 180), mpn="LM5017MRX/NOPB")
C("C6", "2u2/100V", "VBUS", "GND", ("SUP",) + g(2, 0), (58.5, 42.8, 0), fp=C1210)
C("C7", "100n/100V", "VBUS", "GND", ("SUP",) + g(3, 0), (63.4, 42.9, 0), fp=C0805)
R("R4", "100k", "VBUS", "BK_UVLO", ("SUP",) + g(2, 1), (63.7, 47.5, 0), tol="1%")
R("R5", "6k49", "BK_UVLO", "GND", ("SUP",) + g(3, 1), (63.7, 49.6, 0), tol="1%")
R("R6", "590k", "VBUS", "BK_RON", ("SUP",) + g(2, 2), (63.7, 45.4, 0), tol="1%")
C("C8", "1u/25V", "BK_VCC", "GND", ("SUP",) + g(3, 2), (51.1, 47.6, 180), fp=C0805)
C("C9", "10n", "BK_BST", "BK_SW", ("SUP",) + g(2, 3), (51.3, 49.6, 180))
P("L1", "220uH/1.3A", "Device:L", L1260, {"1": "BK_SW", "2": "+12V"},
  ("SUP",) + g(3, 3) + (90,), (57.5, 58.6, 0), mpn="Bourns SRR1260-221K")
# R7: its switching-node pad faces the regulator, not the current-sense cell of phase W on its left (Rev J)
R("R7", "150k", "BK_SW", "BK_RIP", ("SUP",) + g(2, 4), (47.7, 47.6, 180), tol="1%")
C("C10", "3n3", "BK_RIP", "+12V", ("SUP",) + g(3, 4), (47.7, 45.6, 0))
C("C11", "100n", "BK_RIP", "BK_FB", ("SUP",) + g(2, 5), (51.3, 45.6, 0))
R("R8", "8k87", "+12V", "BK_FB", ("SUP",) + g(3, 5), (47.7, 43.6, 0), tol="1%")
R("R9", "1k", "BK_FB", "GND", ("SUP",) + g(2, 6), (51.3, 43.6, 180), tol="1%")
C("C12", "22u/25V", "+12V", "GND", ("SUP",) + g(3, 6), (67.0, 55.8, 270), fp=C1210)
C("C13", "22u/25V", "+12V", "GND", ("SUP",) + g(2, 7), (67.0, 61.0, 270), fp=C1210)
P("U3", "LDL1117S33R", "Regulator_Linear:LD1117S33TR_SOT223", SOT223,
  {"VI": "+12V", "VO": "+3V3", "GND": "GND"},
  ("SUP", 40, 74, 0), (42.5, 57.5, 0), mpn="LDL1117S33R (seramik kond. ile kararlı)")
C("C14", "10u/25V", "+12V", "GND", ("SUP",) + g(0, 5), (35.6, 59.9, 180), fp=C0805)
C("C15", "10u/10V", "+3V3", "GND", ("SUP",) + g(0, 8), (35.6, 55.3, 180), fp=C0805)
C("C16", "100n", "+3V3", "GND", ("SUP",) + g(1, 8), (35.6, 53.3, 180))

# ====================================================================== 3. MCU
block("MCU", "3. MİKRODENETLEYİCİ  STM32G431RBT6 (dahili 3 op-amp + karşılaştırıcılar)", 208, 14, 180, 200)
MX, MY = 25.0, 26.0
mcu = {
    "VBAT": "+3V3", "VDD": "+3V3", "VSS": "GND", "VDDA": "+3.3VA", "VREF+": "+3.3VA", "VSSA": "GND",
    "PG10": "NRST", "PF0": "OSC_IN", "PF1": "OSC_OUT",
    "PA0": "BUS_SENSE",
    "PA1": "OPU_P", "PA2": "OPU_OUT", "PA3": "OPU_N",
    "PA7": "OPV_P", "PA6": "OPV_OUT", "PA5": "OPV_N",
    "PB0": "OPW_P", "PB1": "OPW_OUT", "PB2": "OPW_N",
    "PA4": "BEMF_U", "PC4": "BEMF_V", "PB11": "BEMF_W", "PB5": "BEMF_DIV", "PB7": "BRAKE",
    "PA8": "PWM_UH", "PC13": "PWM_UL", "PA9": "PWM_VH", "PA12": "PWM_VL", "PA10": "PWM_WH", "PB15": "PWM_WL",
    "PB12": "POT_ADC", "PB14": "NTC_ADC",
    "PC10": "START", "PC11": "DIR", "PC6": "LED_STAT", "PB10": "LED_FLT",
    "PB3": "UART_TX", "PB4": "UART_RX", "PA13": "SWDIO", "PA14": "SWCLK", "PB8": "BOOT0",
}
P("U1", "STM32G431RBT6", "MCU_ST_STM32G4:STM32G431RBTx", LQFP64, mcu,
  ("MCU", 90, 100, 0), (MX, MY, 0), mpn="STM32G431RBT6")
# decoupling: one 100n per VDD pin, placed at the package corners
C("C17", "100n", "+3V3", "GND", ("MCU",) + g(0, 16), (16.0, 29.5, 90))       # pin 16
C("C18", "100n", "+3V3", "GND", ("MCU",) + g(1, 16), (29.4, 35.3, 180))         # pin 32
C("C19", "100n", "+3V3", "GND", ("MCU",) + g(2, 16), (34.0, 22.5, 270))         # pin 48
C("C20", "100n", "+3V3", "GND", ("MCU",) + g(3, 16), (21.5, 17.7, 0))         # pin 64
C("C21", "4u7", "+3V3", "GND", ("MCU",) + g(0, 17), (34.1, 18.9, 270), fp=C0805)
P("FB1", "600R@100MHz", "Device:FerriteBead", FB0603, {"1": "+3V3", "2": "+3.3VA"},
  ("MCU",) + g(1, 17) + (90,), (29.6, 37.5, 180), mpn="BLM18AG601SN1D")
C("C22", "1u", "+3.3VA", "GND", ("MCU",) + g(2, 17), (25.2, 37.5, 0))
C("C23", "100n", "+3.3VA", "GND", ("MCU",) + g(3, 17), (25.2, 35.3, 180))
P("Y1", "8MHz", "Device:Crystal_GND24", XTAL, {"1": "OSC_IN", "3": "OSC_OUT", "2": "GND", "4": "GND"},
  ("MCU", 24, 30, 0), (13.0, 24.5, 90), mpn="8 MHz, CL=10 pF, 3225")
C("C24", "12p", "OSC_IN", "GND", ("MCU",) + g(0, 4), (9.6, 22.9, 180))
C("C25", "12p", "OSC_OUT", "GND", ("MCU",) + g(0, 5), (9.6, 26.1, 180))
C("C26", "100n", "NRST", "GND", ("MCU",) + g(0, 7), (16.0, 26.2, 270))
R("R10", "10k", "BOOT0", "GND", ("MCU",) + g(0, 8), (25.0, 17.7, 0))
P("J6", "SWD", "Connector_Generic:Conn_01x05", HDR5,
  {"1": "+3V3", "2": "SWCLK", "3": "GND", "4": "SWDIO", "5": "NRST"},
  ("MCU", 148, 48, 180), (4.0, J6_Y, 0), note="ST-LINK: 3V3 / SWCLK / GND / SWDIO / NRST")
P("J5", "UART", "Connector_Generic:Conn_01x04", HDR4,
  {"1": "+3V3", "2": "UART_TX", "3": "UART_RX", "4": "GND"},
  ("MCU", 148, 78, 180), (4.0, J5_Y, 0), note="Motor Pilot / hata ayıklama, 3.3 V seviye")
P("D3", "MAVİ", "Device:LED", LED0603, {"1": "GND", "2": "LED_STAT_A"},
  ("MCU",) + g(2, 0) + (0,), (19.0, 3.0, 0), note="DURUM")
R("R11", "680R", "LED_STAT", "LED_STAT_A", ("MCU",) + g(3, 0), (22.6, 3.0, 0))
P("D4", "KIRMIZI", "Device:LED", LED0603, {"1": "GND", "2": "LED_FLT_A"},
  ("MCU",) + g(2, 1) + (0,), (28.0, 3.0, 0), note="HATA")
R("R12", "680R", "LED_FLT", "LED_FLT_A", ("MCU",) + g(3, 1), (31.6, 3.0, 0))

# ====================================================================== 4. current sense (internal op-amps)
block("CS", "4. AKIM ÖLÇME  3 x 2 mOhm şönt, kazanç 20.1, ofset 1.65 V  ->  +-38.6 A ölçüm aralığı", 12, 202, 190, 106)
# One cell per phase, three columns 4.4 mm apart (mirrored for phase U so that the amplifier pins stay nearest):
#   column 1: Ra (Kelvin + -> clamp node), Rg (Kelvin - -> inverting input), Rf (feedback)
#   column 2: Rn (clamp node -> + input), clamp diode, Cf (feedback capacitor)
#   column 3: Rb (offset resistor to 3.3 VA), Cp (input filter)
# Ra + Rn are the 1 k input resistor split in two; the low-leakage double diode between them keeps the processor
# pin within about +-1.1 V if a shunt ever goes open circuit (the pin has no clamp to its supply: 4.0 V at most).
CS_CELL = {"U": (16.4, 34.6, -1), "V": (21.8, 39.2, 1), "W": (35.0, 39.2, 1)}       # x of column 1, y of row 1, direction
n = 13
for k, ph in enumerate("UVW"):
    cx, cy, sd = CS_CELL[ph]
    r0 = 0 if sd > 0 else 180            # pad 1 on the outer side of column 1
    c1, c2, c3 = (cx, round(cx + 4.4 * sd, 2), round(cx + 8.8 * sd, 2))
    R(f"R{n}", "499R", f"IS{ph}_P", f"OP{ph}_C", ("CS",) + g(0, k * 3), (c1, cy, r0), tol="1%")
    R(f"R{25+k}", "499R", f"OP{ph}_C", f"OP{ph}_P", ("CS",) + g(0, k * 3), (c2, cy, r0), tol="1%")
    P(f"D{18+k}", "BAV199", "Diode:BAV99", SOT23, {"1": "GND", "2": "GND", "3": f"OP{ph}_C"},
      ("CS", 0, 0, 0), (c2, cy + 2.9, 90), mpn="BAV199 (düşük kaçaklı çift diyot, SOT-23)  -  Infineon / Nexperia / onsemi",
      note="Şönt koparsa işlemci girişini +-1,1 V'ta tutar. BAV99 / BAT54S ile DEĞİŞTİRMEYİN (kaçak akım ölçümü bozar)")
    R(f"R{n+1}", "40k2", "+3.3VA", f"OP{ph}_P", ("CS",) + g(1, k * 3), (c3, cy, (r0 + 180) % 360), tol="1%")
    C(f"C{n+14}", "470p", f"OP{ph}_P", "GND", ("CS",) + g(2, k * 3), (c3, cy + 2.3, r0))
    R(f"R{n+2}", "1k", f"IS{ph}_N", f"OP{ph}_N", ("CS",) + g(0, k * 3 + 1), (c1, cy + 2.3, r0), tol="1%")
    R(f"R{n+3}", "19k6", f"OP{ph}_OUT", f"OP{ph}_N", ("CS",) + g(1, k * 3 + 1), (c1, cy + 4.6, r0), tol="1%")
    C(f"C{n+15}", "22p", f"OP{ph}_OUT", f"OP{ph}_N", ("CS",) + g(2, k * 3 + 1), (c2, cy + 5.9, (r0 + 180) % 360))
    n += 4

# ====================================================================== 5. three half bridges
for k, ph in enumerate("UVW"):
    bn = "PH" + ph
    block(bn, f"{5+k}. FAZ {ph} YARIM KÖPRÜ  (LM5109B sürücü, 2 x 100 V MOSFET, 2 mOhm şönt)", 394, 14 + k * 120, 188, 118)
    x0 = X0[ph]
    qh, ql = f"Q{2*k+1}", f"Q{2*k+2}"
    u = f"U{4+k}"
    rb = 30 + 10 * k       # resistor base number per phase: R30.., R40.., R50..
    cb = 40 + 10 * k       # capacitor base
    PHN, SH = f"PH_{ph}", f"SH_{ph}"
    FETM = "Infineon IPP045N10N3 G  /  TI CSD19535KCS (onaylı eşdeğer)"
    P(qh, "IPP045N10N3G", "Device:Q_NMOS_GDS", TO220, {"G": f"GH{ph}_G", "D": "VBUS", "S": PHN},
      (bn, 158, 36, 0), (x0 + 17.78, FET_Y, 180), mpn=FETM)
    P(ql, "IPP045N10N3G", "Device:Q_NMOS_GDS", TO220, {"G": f"GL{ph}_G", "D": PHN, "S": SH},
      (bn, 158, 72, 0), (x0 + 5.08, FET_Y, 180), mpn=FETM)
    P(u, "LM5109BMA", "Driver_FET:LM5109BMA", SOIC8,
      {"VDD": "+12V", "HI": f"PWM_{ph}H", "LI": f"PWM_{ph}L", "VSS": "GND",
       "LO": f"GL{ph}", "HS": PHN, "HO": f"GH{ph}", "HB": f"BST_{ph}"},
      (bn, 70, 46, 0), (x0 + 16.85, 50.0, 0), mpn="LM5109BMA/NOPB")
    # bootstrap
    R(f"R{rb}", "4R7", "+12V", f"BSTD_{ph}", (bn,) + g(0, 0), (x0 + 12.4, 41.4, 0), fp=R0805)
    P(f"D{5+k}", "ES1D", "Device:D", SMA, {"K": f"BST_{ph}", "A": f"BSTD_{ph}"},
      (bn,) + g(1, 0) + (0,), (x0 + 18.6, 41.4, 180), mpn="ES1D (200 V, 1 A, ultra hızlı)")
    C(f"C{cb}", "1u/25V", f"BST_{ph}", PHN, (bn,) + g(2, 0), (x0 + 21.8, 48.2, 270), fp=C0805)
    C(f"C{cb+1}", "1u/25V", "+12V", "GND", (bn,) + g(0, 7), (x0 + 11.9, 45.6, 0), fp=C0805)
    C(f"C{cb+2}", "100n", "+12V", "GND", (bn,) + g(0, 8), (x0 + 11.6, 43.6, 0))
    # gate network
    R(f"R{rb+1}", "10R", f"GH{ph}", f"GH{ph}_G", (bn,) + g(2, 2), (x0 + 19.6, 59.6, 270), fp=R0805)
    R(f"R{rb+2}", "10k", f"GH{ph}_G", PHN, (bn,) + g(2, 3), (x0 + 21.7, 60.0, 90))
    R(f"R{rb+3}", "10R", f"GL{ph}", f"GL{ph}_G", (bn,) + g(2, 6), (x0 + 12.0, 53.6, 270), fp=R0805)
    R(f"R{rb+4}", "10k", f"GL{ph}_G", SH, (bn,) + g(2, 7), (x0 + 12.0, 57.3, 90))
    # input pull-downs keep the bridge off while the MCU is in reset
    R(f"R{rb+5}", "10k", f"PWM_{ph}H", "GND", (bn,) + g(0, 4), (x0 + 11.4, 49.0, 180))
    R(f"R{rb+6}", "10k", f"PWM_{ph}L", "GND", (bn,) + g(0, 5), (x0 + 11.4, 50.7, 180))
    # shunt with Kelvin taps (net ties). The taps leave the INNER edge of each shunt pad, in the middle, and
    # run out from under the resistor as a close pair - the pad layout of the Bourns CSS2H-2512 data sheet.
    # The shunt pads themselves are resized to that data sheet's land pattern in gen_pcb.tune_footprint().
    P(f"R{rb+7}", "2m", "Device:R", R2512, {"1": SH, "2": "GND"},
      (bn,) + g(3, 8) + (90,), (x0 - 1.6, 57.0, 90), mpn="Bourns CSS2H-2512K-2L00F (2 mOhm, 5 W)  /  Vishay WSLP25122L000FEA (3 W)", tol="1%")
    P(f"NT{2*k+1}", "NetTie", "Device:NetTie_2", NETTIE, {"1": SH, "2": f"IS{ph}_P"},
      (bn,) + g(2, 8) + (0,), (x0 - 1.6, 58.30, 90), note="Kelvin ucu")
    P(f"NT{2*k+2}", "NetTie", "Device:NetTie_2", NETTIE, {"1": "GND", "2": f"IS{ph}_N"},
      (bn,) + g(2, 9) + (0,), (x0 - 1.6, 55.70, 270), note="Kelvin ucu")
    # local DC-bus decoupling right at the high-side drain
    C(f"C{cb+3}", "2u2/100V", "VBUS", "GND", (bn,) + g(1, 7), (x0 + 15.9, 60.2, 90), fp=C1210)
    C(f"C{cb+4}", "100n/100V", "VBUS", "GND", (bn,) + g(1, 8), (x0 + 15.9, 55.4, 270), fp=C0805)
    # RC snubber from the phase node to ground, next to the shunt's ground vias: PADS ONLY, not fitted.
    # Whether it is needed and its values follow from the ringing measured on the prototype (see README).
    DNP = "TAKILMAZ (boş yer) - prototipte ölçülen çınlamaya göre takılır, yazan değer başlangıç önerisidir"
    R(f"R{rb+9}", "4R7", PHN, f"SNB_{ph}", (bn,) + g(3, 6), (x0 + 5.0125, 52.0, 180), fp=R1206, tol="5%", dnp=DNP)
    C(f"C{cb+5}", "1n/100V", f"SNB_{ph}", "GND", (bn,) + g(3, 7), (x0 + 0.95, 52.0, 180), fp=C0805, diel="C0G", dnp=DNP)
    # BEMF divider upper leg
    R(f"R{rb+8}", "39k", PHN, f"BEMF_{ph}", (bn,) + g(0, 9), (x0 + 12.0, 37.0, 90), fp=R1206, tol="1%")

# BEMF lower legs, clamps, temperature
block("SNS", "8. BEMF (sensörsüz konum), SICAKLIK", 208, 218, 180, 90)
sns_pcb = {"U": [(12.0, 42.6), (12.0, 44.9), (16.4, 43.8)],
           "V": [(20.8, 47.6), (25.2, 47.6), (23.0, 50.8)],
           "W": [(37.1, 31.6), (37.1, 29.3), (41.2, 31.3)]}
for k, ph in enumerate("UVW"):
    pr, pc, pd = sns_pcb[ph]
    R(f"R{60+k}", "2k2", f"BEMF_{ph}", "BEMF_DIV", ("SNS",) + g(0, k * 2), pr + (0,), tol="1%")
    C(f"C{70+k}", "220p", f"BEMF_{ph}", "GND", ("SNS",) + g(1, k * 2), pc + (0,))
    P(f"D{8+k}", "BAT54S", "Diode:BAT54S", SOT23, {"A": "GND", "K": "+3V3", "COM": f"BEMF_{ph}"},
      ("SNS", 136, 16 + k * 20, 0), pd + (0,), mpn="BAT54S")
P("TH1", "10k NTC B3380", "Device:Thermistor_NTC", R0603, {"1": "+3V3", "2": "NTC_ADC"},
  ("SNS",) + g(0, 6) + (90,), (X0["V"] - 5.6, 53.5, 90), mpn="NCP18XH103F03RB", note="MOSFET sırasının yanında")
R("R63", "4k7", "NTC_ADC", "GND", ("SNS",) + g(1, 6), (37.1, 24.7, 0), tol="1%")
C("C73", "100n", "NTC_ADC", "GND", ("SNS",) + g(2, 6), (37.1, 22.4, 0))

# ====================================================================== 9. user interface
block("UI", "9. HIZ AYARI (POT) ve KUMANDA GİRİŞLERİ", 208, 312, 180, 66)
# Field wiring terminals.  Every terminal pin survives a short to GND and a wrongly applied +24 V (up to 30 V):
#   pot supply   +3V3 -> D13 (blocks back-feed) -> R69 (short-circuit limit) -> J7.1
#   pot wiper    J7.2 -> R64 22k -> clamp D14 -> ADC
#   START / DIR  terminal -> series Schottky (cathode at the terminal) -> pulled-up node -> 10k -> MCU pin;
#                a contact to GND pulls the node to ~0.3 V, +24 V on the terminal just reverse-biases the diode
SCH = "BAT46W (100 V Schottky, SOD-123)"
P("J7", "POT 10k", "Connector:Screw_Terminal_01x03", MPT3, {"1": "POT_REF", "2": "POT_IN", "3": "GND"},
  ("UI", 14, 20, 180), (8.0, 63.5, 0), mpn="Phoenix MPT 0,5/3-2,54", note="1: pot üst ucu (~3 V)  2: orta uç  3: GND  (10k lineer pot)")
P("D13", "BAT46W", "Device:D_Schottky", SOD123, {"K": "POT_VS", "A": "+3V3"},
  ("UI",) + g(0, 1) + (0,), (3.6, 53.4, 90), mpn=SCH)
R("R69", "220R", "POT_REF", "POT_VS", ("UI",) + g(0, 2), (3.6, 58.2, 90))
R("R64", "22k", "POT_IN", "POT_ADC", ("UI",) + g(1, 0), (40.4, 27.0, 180))
C("C74", "100n", "POT_ADC", "GND", ("UI",) + g(2, 0), (37.1, 27.0, 0))
P("D14", "BAT54S", "Diode:BAT54S", SOT23, {"A": "GND", "K": "+3V3", "COM": "POT_ADC"},
  ("UI", 136, 16, 0), (43.2, 23.6, 0), mpn="BAT54S")
P("J8", "KUMANDA", "Connector:Screw_Terminal_01x04", MPT4,
  {"1": "GND", "2": "START_T", "3": "DIR_T", "4": "GND"},
  ("UI", 14, 46, 180), (19.0, 63.5, 0), mpn="Phoenix MPT 0,5/4-2,54",
  note="START ve YÖN: GND'ye kuru kontak; +30 V'a kadar yanlış bağlantıya dayanır")
for k, (sig, ry) in enumerate((("START", 55.4), ("DIR", 57.7))):
    P(f"D{11+k}", "BAT46W", "Device:D_Schottky", SOD123, {"K": f"{sig}_T", "A": f"{sig}_IN"},
      ("UI",) + g(0, 3 + k) + (0,), (31.0, 54.0 + 2.7 * k, 0), mpn=SCH)
    C(f"C{77+k}", "10n/100V", f"{sig}_T", "GND", ("UI",) + g(0, 5 + k), (30.6, 59.4 + 1.8 * k, 0))
    R(f"R{65+2*k}", "4k7", "+3V3", f"{sig}_IN", ("UI",) + g(1, 2 + k), (18.6, ry, 0))
    R(f"R{66+2*k}", "10k", f"{sig}_IN", sig, ("UI",) + g(2, 2 + k), (22.3, ry, 0))
    C(f"C{75+k}", "100n", sig, "GND", ("UI",) + g(3, 2 + k), (26.0, ry, 0))
P("SW1", "START/STOP", "Switch:SW_Push", SWPUSH, {"1": "START_IN", "2": "GND"},
  ("UI",) + g(1, 4) + (0,), (11.5, 54.0, 0), mpn="E-Switch TL3342")

# motor terminals: one 2-pole block per phase, both poles on the same phase
block("MOT", "MOTOR ÇIKIŞI  (her faz için 2 kutuplu klemens, iki kutup da aynı faz)", 12, 312, 190, 74)
for k, ph in enumerate("UVW"):
    P(f"J{2+k}", f"MOTOR {ph}", "Connector:Screw_Terminal_01x02", TB2, {"1": f"PH_{ph}", "2": f"PH_{ph}"},
      ("MOT", 30 + k * 55, 30, 180), (X0[ph] + 8.54, TERM_Y, 180), mpn="Phoenix MKDS 3/2-5,08",
      note="İki kutup da aynı faz")

MOUNT_HOLES = [(3.6, 45.5), (BOARD_W - 4.0, 4.0), (X0["W"] + 24.5, 35.0), (4.0, 4.0)]      # the third one: between phase W and the brake

# nets that must not be flagged as dangling single-pin nets / are intentionally unconnected MCU pins
NC_PINS = {"U1": ["PC0", "PC1", "PC2", "PC3", "PC5", "PC7", "PC8", "PC9", "PC12", "PC14", "PC15", "PD2",
                  "PA11", "PA15", "PB6", "PB9", "PB13"],
           "U8": ["HO"]}          # brake driver: only the low-side output is used

NETCLASS = {   # name -> (track width, clearance, [net name prefixes])
    "Power": (1.0, 0.3, ["VBUS", "VIN", "PH_", "SH_", "BRK_SW"]),
    "Supply": (0.4, 0.2, ["+12V", "+3V3", "+3.3VA", "BK_SW", "BST", "GH", "GL", "BRK_G"]),
}

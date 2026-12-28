"""Single source of truth for the RP2350 smart card back plate: parts, nets and placement.

Coordinates: mm, KiCad top view = looking at the BACK of the Waveshare RP2350-Touch-LCD-3.5
(header J8 along the bottom, USB-C on the left). Origin = top-left of the 92.44 x 61 glass outline.
Waveshare M2 holes: (10.22, 6.25) (82.22, 6.25) (10.22, 54.75) (82.22, 54.75).

Circuit: the SEC1210 part of the SeSi+ Smartcard (USB powered) board, unchanged except:
TEST tied to GND (datasheet), 1 uF on SC1_VCC and VDD33 (datasheet), and VDD5 comes from a
switched 3V3 -> 5.1 V boost (AO3401A high-side switch, GPIO44 enable, MT3608).
"""

# Waveshare J8 pin -> signal, per the Waveshare pinout picture (odd row = board-edge row).
J8 = {
    1: "BAT", 2: "5V", 3: "GND", 4: "GND", 5: "GPIO7", 6: "GPIO0", 7: "GPIO8", 8: "GPIO1",
    9: "GPIO9", 10: "GPIO2", 11: "GPIO41", 12: "GPIO3", 13: "GPIO42", 14: "GPIO4", 15: "GPIO43",
    16: "GPIO5", 17: "GPIO44", 18: "GPIO6", 19: "GPIO45", 20: "BOOT", 21: "GPIO46", 22: "RST",
    23: "GPIO47", 24: "PWR", 25: "GPIO32", 26: "GPIO35", 27: "GPIO33", 28: "GPIO34", 29: "GND",
    30: "GND", 31: "3V3", 32: "3V3",
}
J8_NETS = {"GND": "GND", "3V3": "+3V3", "GPIO32": "UART_TX", "GPIO33": "UART_RX", "GPIO44": "RD_EN"}

# ref: (value, footprint, lcsc, mpn, {pad: net}, (x, y, rot, side))
F = "Resistor_SMD:R_0402_1005Metric"
C402 = "Capacitor_SMD:C_0402_1005Metric"
PARTS = {
    # --- connectors ---
    "J1": ("2x16 male header to Waveshare J8", "rp2350_plate:PinHeader_2x16_P2.54mm_Vertical_SMD_XKB_X6521WVS",
           "C2884025", "XKB X6521WVS-2x16H-C60D74",
           {str(p): J8_NETS.get(s, "") for p, s in J8.items()}, None),
    "J2": ("7712P0225A25LF", "rp2350_plate:Amphenol_7712P0225A25LF", "", "Amphenol 7712P0225A25LF (Digi-Key 609-7712P0225A25LF-ND)",
           {"C1": "SC_VCC", "C2": "SC_RST", "C3": "SC_CLK_C", "C4": "SC_C4", "C5": "GND", "C6": "SC_VCC",
            "C7": "SC_IO", "C8": "SC_C8", "NO": "SC_PRSNT_N", "COM": "GND"}, None),
    # --- SEC1210 ---
    "U1": ("SEC1210/PV-UR2", "Package_DFN_QFN:QFN-24-1EP_5x5mm_P0.65mm_EP3.25x3.25mm", "",
           "Microchip SEC1210/PV-UR2 (Digi-Key SEC1210/PV-UR2-ND)",
           {"1": "", "2": "", "3": "+5V", "4": "SC_C8", "5": "SC_C4", "6": "SC_IO", "7": "SC_CLK",
            "8": "SC_RST", "9": "SC_VCC", "10": "SC_PRSNT_N", "11": "SEC_RXD", "12": "", "13": "",
            "14": "SEC_TXD", "15": "GND", "16": "", "17": "", "18": "VDD33", "19": "", "20": "",
            "21": "", "22": "SEC_RESET_N", "23": "", "24": "", "25": "GND"}, None),
    "C1": ("1uF", C402, "C5445375", "0402DS105K160NT", {"1": "VDD33", "2": "GND"}, None),
    "C2": ("1uF", C402, "C5445375", "0402DS105K160NT", {"1": "+5V", "2": "GND"}, None),
    "C3": ("100nF", C402, "C2167244", "04025C104KAT2A", {"1": "+5V", "2": "GND"}, None),
    "C4": ("1uF", C402, "C5445375", "0402DS105K160NT", {"1": "SC_VCC", "2": "GND"}, None),
    "R1": ("100k", F, "C25741", "0402WGF1003TCE", {"1": "+5V", "2": "SEC_RESET_N"}, None),
    "C5": ("100nF", C402, "C2167244", "04025C104KAT2A", {"1": "SEC_RESET_N", "2": "GND"}, None),
    "R2": ("100R", F, "C25138", "0402WGJ0101TCE", {"1": "UART_TX", "2": "SEC_RXD"}, None),
    "R3": ("100R", F, "C25138", "0402WGJ0101TCE", {"1": "SEC_TXD", "2": "UART_RX"}, None),
    "R4": ("47R", F, "C25168", "0402WGJ0470TCE", {"1": "SC_CLK", "2": "SC_CLK_C"}, None),
    "C6": ("33pF", C402, "C1562", "0402CG330J500NT", {"1": "SC_CLK_C", "2": "GND"}, None),
    "C7": ("33pF", C402, "C1562", "0402CG330J500NT", {"1": "SC_RST", "2": "GND"}, None),
    "R5": ("10k", F, "C407753", "0402WGD1002TCE", {"1": "SC_RST", "2": "GND"}, None),
    "D2": ("Green", "LED_SMD:LED_0805_2012Metric", "C2297", "KT-0805G", {"1": "GND", "2": "LED_A"}, None),
    "R6": ("560R", F, "C25126", "0402WGF5600TCE", {"1": "+5V", "2": "LED_A"}, None),
    # --- switched 3V3 and 5.1 V boost ---
    "Q1": ("AO3401A", "Package_TO_SOT_SMD:SOT-23", "C15127", "AO3401A",
           {"1": "PGATE", "2": "+3V3", "3": "3V3_SW"}, None),
    "Q2": ("2N7002", "Package_TO_SOT_SMD:SOT-23", "C8545", "2N7002",
           {"1": "RD_EN", "2": "GND", "3": "NDRAIN"}, None),
    "R7": ("100k", F, "C25741", "0402WGF1003TCE", {"1": "+3V3", "2": "PGATE"}, None),
    "C8": ("100nF", C402, "C2167244", "04025C104KAT2A", {"1": "+3V3", "2": "PGATE"}, None),
    "R8": ("10k", F, "C407753", "0402WGD1002TCE", {"1": "PGATE", "2": "NDRAIN"}, None),
    "R9": ("100k", F, "C25741", "0402WGF1003TCE", {"1": "RD_EN", "2": "GND"}, None),
    "C12": ("10uF", "Capacitor_SMD:C_0603_1608Metric", "C19702", "CL10A106KP8NNNC", {"1": "+3V3", "2": "GND"}, None),
    "C9": ("10uF", "Capacitor_SMD:C_0603_1608Metric", "C19702", "CL10A106KP8NNNC", {"1": "3V3_SW", "2": "GND"}, None),
    "U2": ("MT3608", "Package_TO_SOT_SMD:SOT-23-6", "C84817", "MT3608",
           {"1": "SW", "2": "GND", "3": "FB", "4": "3V3_SW", "5": "3V3_SW", "6": ""}, None),
    "L1": ("10uH", "Inductor_SMD:L_Changjiang_FNR4012S", "C167785", "FNR4012S100MT", {"1": "3V3_SW", "2": "SW"}, None),
    "D1": ("SS34", "Diode_SMD:D_SMA", "C8678", "SS34", {"1": "+5V", "2": "SW"}, None),
    "R10": ("7.5k", F, "C25918", "0402WGF7501TCE", {"1": "+5V", "2": "FB"}, None),
    "R11": ("1k", F, "C11702", "0402WGF1001TCE", {"1": "FB", "2": "GND"}, None),
    "C10": ("22uF", "Capacitor_SMD:C_0805_2012Metric", "C45783", "CL21A226MAQNNNE", {"1": "+5V", "2": "GND"}, None),
}

# Placement (x, y, rotation_deg, side). J1/J2 are computed in build_pcb.py.
PLACE = {
    # SEC1210 rotated 90 deg CW: card pins (4-11) face up/left, TXD/VDD33 down, RESET_N right
    "U1": (44.0, 48.5, -90, "F"),
    "C3": (45.2, 44.2, 90, "F"), "C2": (46.4, 44.2, 90, "F"),
    "R1": (48.6, 47.4, 90, "F"), "C5": (49.8, 47.4, 90, "F"),
    "C1": (46.8, 52.6, 0, "F"),
    "R3": (43.0, 53.4, 90, "F"), "R2": (40.2, 52.2, 90, "F"),
    "R4": (38.6, 45.6, 0, "F"), "C6": (36.6, 45.6, 0, "F"),
    "C7": (38.6, 47.4, 0, "F"), "R5": (36.6, 47.4, 0, "F"),
    "C4": (38.6, 49.4, 0, "F"),
    "D2": (53.4, 43.6, 0, "F"), "R6": (50.6, 43.6, 0, "F"),
    # switched 3V3 + boost
    "C12": (66.4, 46.0, 90, "F"), "Q1": (70.0, 46.0, 0, "F"),
    "R7": (72.8, 43.6, 90, "F"), "C8": (74.0, 43.6, 90, "F"), "R8": (73.4, 49.0, 0, "F"),
    "Q2": (70.0, 51.6, 0, "F"), "R9": (67.0, 51.6, 90, "F"),
    "C9": (76.0, 45.0, 90, "F"), "U2": (79.4, 48.0, 0, "F"),
    "L1": (84.6, 44.6, 0, "F"), "C10": (88.8, 44.6, 90, "F"), "D1": (85.6, 50.2, 180, "F"),
    "R10": (80.0, 52.2, 0, "F"), "R11": (77.4, 52.2, 0, "F"),
}

# Optional shift of the SEC1210 group along with the header (used with 1.0 while J1 sat 1 mm further out).
SEC_GROUP_SHIFT_Y = 0.0   # was 1.0 while J1 sat at y 56.45 (2026-11-24, reverted)
for _ref in ("U1", "C3", "C2", "R1", "C5", "C1", "R3", "R2", "R4", "C6", "C7", "R5", "C4"):
    _x, _y, _r, _side = PLACE[_ref]
    PLACE[_ref] = (_x, round(_y + SEC_GROUP_SHIFT_Y, 3), _r, _side)

POWER_NETS = {"+3V3": 0.6, "3V3_SW": 0.6, "SW": 0.6, "+5V": 0.3, "GND": 0.5, "SC_VCC": 0.3}

#!/usr/bin/env python3
"""Generate rp2350-smartcard-plate.kicad_sch from netlist.py.

Every pin gets a net label (connections by name), parts are grouped by function with notes.
Run inside the KiCad 9 container (needs /usr/share/kicad/symbols). Check with `kicad-cli sch erc`.
"""
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import PARTS  # noqa: E402

SYMDIR = "/usr/share/kicad/symbols"
OUT = os.path.join(HERE, "rp2350-smartcard-plate.kicad_sch")
NS = uuid.UUID("6f1c2a52-3c1e-4b8e-9d55-2a9f0c1d7e10")
ROOT = str(uuid.uuid5(NS, "root-sheet"))
PROJECT = "rp2350-smartcard-plate"


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


# ------------------------------------------------------------------ tiny s-expression parser
class Q(str):
    """A quoted string token."""


def parse(text):
    toks, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "()":
            toks.append(c)
            i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while text[j] != '"':
                if text[j] == "\\":
                    buf.append(text[j + 1])
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            toks.append(Q("".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            toks.append(text[i:j])
            i = j
    pos = 0

    def rd():
        nonlocal pos
        t = toks[pos]
        pos += 1
        if t == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(rd())
            pos += 1
            return lst
        return t
    return rd()


def dump(x, ind=0):
    if isinstance(x, list):
        if all(not isinstance(e, list) for e in x) and len(x) < 8:
            return "(" + " ".join(dump(e) for e in x) + ")"
        s = "(" + dump(x[0])
        for e in x[1:]:
            s += "\n" + "\t" * (ind + 1) + dump(e, ind + 1)
        return s + "\n" + "\t" * ind + ")"
    if isinstance(x, Q):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return str(x)


_LIBS = {}


def lib_symbol(lib, name):
    if lib not in _LIBS:
        _LIBS[lib] = parse(open(os.path.join(SYMDIR, lib + ".kicad_sym")).read())
    tree = _LIBS[lib]
    for e in tree:
        if isinstance(e, list) and e[0] == "symbol" and e[1] == name:
            sym = [list(x) if isinstance(x, list) else x for x in e]
            ext = [x for x in sym if isinstance(x, list) and x[0] == "extends"]
            if ext:   # flatten a derived symbol onto its parent
                parent = lib_symbol(lib, ext[0][1])[1]
                props = {x[1]: x for x in sym if isinstance(x, list) and x[0] == "property"}
                out = [Q(name)]
                for x in parent[2:]:
                    if isinstance(x, list) and x[0] == "property" and x[1] in props:
                        out.append(props[x[1]])
                    elif isinstance(x, list) and x[0] == "symbol":
                        out.append(["symbol", Q(name + str(x[1])[len(str(parent[1])):])] + x[2:])
                    else:
                        out.append(x)
                sym = ["symbol"] + out
            return sym, sym
    raise KeyError(f"{lib}:{name}")


def pins_of(sym):
    """[(number, name, x, y, angle)] for unit 1 / common unit pins."""
    res = []

    def walk(node, unit_ok):
        for e in node:
            if not isinstance(e, list):
                continue
            if e[0] == "symbol" and isinstance(e[1], str):
                parts = str(e[1]).rsplit("_", 2)
                ok = len(parts) == 3 and parts[1] in ("0", "1")
                walk(e, ok)
            elif e[0] == "pin" and unit_ok:
                at = [x for x in e if isinstance(x, list) and x[0] == "at"][0]
                num = [x for x in e if isinstance(x, list) and x[0] == "number"][0][1]
                nm = [x for x in e if isinstance(x, list) and x[0] == "name"][0][1]
                res.append((str(num), str(nm), float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0))
    walk(sym, False)
    return res


# ------------------------------------------------------------------ custom symbols
def box_symbol(name, ref, left, right, width=22.86, desc=""):
    """Rectangle symbol with passive pins: left/right = [(number, name)] top to bottom."""
    n = max(len(left), len(right))
    h = (n + 1) * 2.54
    top = h / 2
    body = ["symbol", Q(f"{name}_0_1"),
            ["rectangle", ["start", -width / 2, top], ["end", width / 2, -top],
             ["stroke", ["width", 0.254], ["type", "default"]], ["fill", ["type", "background"]]]]
    pins = ["symbol", Q(f"{name}_1_1")]
    for side, lst in ((-1, left), (1, right)):
        for k, (num, nm) in enumerate(lst):
            if num is None:
                continue
            y = top - 2.54 * (k + 1)
            x = side * (width / 2 + 2.54)
            pins.append(["pin", "passive", "line", ["at", round(x, 2), round(y, 2), 0 if side < 0 else 180],
                         ["length", 2.54], ["name", Q(nm), ["effects", ["font", ["size", 1.27, 1.27]]]],
                         ["number", Q(num), ["effects", ["font", ["size", 1.27, 1.27]]]]])
    props = [["property", Q("Reference"), Q(ref), ["at", 0, top + 1.27, 0], ["effects", ["font", ["size", 1.27, 1.27]]]],
             ["property", Q("Value"), Q(name), ["at", 0, -top - 1.27, 0], ["effects", ["font", ["size", 1.27, 1.27]]]],
             ["property", Q("Footprint"), Q(""), ["at", 0, 0, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
             ["property", Q("Datasheet"), Q(""), ["at", 0, 0, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
             ["property", Q("Description"), Q(desc), ["at", 0, 0, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]]]
    sym = ["symbol", Q(name), ["pin_names", ["offset", 1.016]], ["exclude_from_sim", "no"], ["in_bom", "yes"],
           ["on_board", "yes"]] + props + [body, pins]
    return sym


SEC1210 = box_symbol(
    "SEC1210_PV-UR2", "U",
    [("3", "VDD5"), ("18", "VDD33"), (None, ""), ("22", "RESET_N"), ("15", "TEST"), (None, ""),
     ("11", "SPI1_MISO/RXD"), ("14", "SPI1_MOSI/TXD"), ("12", "SPI1_CLK/CTS"), ("13", "SPI1_CE/RTS"),
     (None, ""), ("16", "USB_DM"), ("17", "USB_DP"), ("19", "JTAG_CLK"), ("20", "SC_LED_ACT_N/TDO"),
     (None, ""), ("25", "EP (GND)")],
    [("9", "SC1_VCC"), ("8", "SC1_RST_N"), ("7", "SC1_CLK"), ("6", "SC1_IO"), ("5", "SC1_C4"),
     ("4", "SC1_C8"), ("10", "SC1_PRSNT_N"), (None, ""), ("2", "SC2_VCC"), ("1", "SC2_RST_N"),
     ("24", "SC2_CLK"), ("23", "SC2_IO"), ("21", "SC2_PRSNT_N/TDI")],
    width=30.48, desc="Microchip SEC1210 dual smart card bridge to UART, ROM firmware (PV-UR2)")
CARD = box_symbol(
    "Amphenol_7712P0225A25LF", "J",
    [("C1", "C1 VCC"), ("C2", "C2 RST"), ("C3", "C3 CLK"), ("C4", "C4"), (None, ""), ("NO", "SW NO"),
     ("COM", "SW COM")],
    [("C5", "C5 GND"), ("C6", "C6 VPP"), ("C7", "C7 I/O"), ("C8", "C8")],
    width=20.32, desc="Full-size smart card connector, 8 contacts + card-present switch")

# ref -> (lib_id, (lib, name) or custom symbol, x, y)
SYMS = {
    "J1": ("Connector_Generic:Conn_02x16_Odd_Even", ("Connector_Generic", "Conn_02x16_Odd_Even"), 50.8, 101.6),
    "U1": ("rp2350_plate:SEC1210_PV-UR2", SEC1210, 165.1, 101.6),
    "J2": ("rp2350_plate:Amphenol_7712P0225A25LF", CARD, 279.4, 96.52),
    "C1": ("Device:C", ("Device", "C"), 116.84, 165.1),
    "C2": ("Device:C", ("Device", "C"), 101.6, 165.1),
    "C3": ("Device:C", ("Device", "C"), 109.22, 165.1),
    "R1": ("Device:R", ("Device", "R"), 127.0, 165.1),
    "C5": ("Device:C", ("Device", "C"), 134.62, 165.1),
    "R2": ("Device:R", ("Device", "R"), 147.32, 165.1),
    "R3": ("Device:R", ("Device", "R"), 154.94, 165.1),
    "C4": ("Device:C", ("Device", "C"), 226.06, 152.4),
    "R4": ("Device:R", ("Device", "R"), 236.22, 152.4),
    "C6": ("Device:C", ("Device", "C"), 243.84, 152.4),
    "C7": ("Device:C", ("Device", "C"), 254.0, 152.4),
    "R5": ("Device:R", ("Device", "R"), 261.62, 152.4),
    "R6": ("Device:R", ("Device", "R"), 171.45, 165.1),
    "D2": ("Device:LED", ("Device", "LED"), 182.88, 165.1),
    "C12": ("Device:C", ("Device", "C"), 63.5, 233.68),
    "Q1": ("Transistor_FET:AO3401A", ("Transistor_FET", "AO3401A"), 86.36, 220.98),
    "R7": ("Device:R", ("Device", "R"), 104.14, 233.68),
    "C8": ("Device:C", ("Device", "C"), 111.76, 233.68),
    "R8": ("Device:R", ("Device", "R"), 121.92, 233.68),
    "Q2": ("Transistor_FET:2N7002", ("Transistor_FET", "2N7002"), 86.36, 251.46),
    "R9": ("Device:R", ("Device", "R"), 71.12, 259.08),
    "C9": ("Device:C", ("Device", "C"), 152.4, 233.68),
    "U2": ("Regulator_Switching:MT3608", ("Regulator_Switching", "MT3608"), 185.42, 233.68),
    "L1": ("Device:L", ("Device", "L"), 170.18, 213.36),
    "D1": ("Device:D_Schottky", ("Device", "D_Schottky"), 210.82, 220.98),
    "R10": ("Device:R", ("Device", "R"), 223.52, 233.68),
    "R11": ("Device:R", ("Device", "R"), 223.52, 248.92),
    "C10": ("Device:C", ("Device", "C"), 236.22, 233.68),
}
FLAGS = [("+3V3", 50.8, 200.66), ("GND", 60.96, 200.66), ("+5V", 71.12, 200.66), ("3V3_SW", 81.28, 200.66),
         ("VDD33", 91.44, 200.66), ("SC_VCC", 101.6, 200.66)]
NOTES = [
    (20.32, 22.86, 2.0, "RP2350 smart card back plate v1.0  (SeedKeeper reader)"),
    (20.32, 30.48, 1.27, "Plugs onto the 2x16 header J8 on the back of the Waveshare RP2350-Touch-LCD-3.5 (camera version)."),
    (20.32, 34.29, 1.27, "SEC1210 circuit = SeSi+ Smartcard (USB powered) board; changes: TEST tied low, 1 uF on VDD33/SC1_VCC per datasheet,"),
    (20.32, 38.1, 1.27, "VDD5 from a GPIO44-switched 3V3 -> 5.1 V boost.  UART0: GPIO32 = RP2350 TX -> SEC1210 RXD, GPIO33 = RP2350 RX <- SEC1210 TXD."),
    (20.32, 45.72, 1.5, "J8 pin map per Waveshare pinout picture (odd row = board-edge row). VERIFY: pin 1 = BAT, pin 2 = 5V."),
    (91.44, 147.32, 1.5, "SEC1210 support"),
    (218.44, 134.62, 1.5, "Card interface"),
    (50.8, 190.5, 1.5, "Power flags (ERC)"),
    (50.8, 210.82, 1.5, "Reader power: GPIO44 high -> Q2 on -> Q1 on (soft start R8/C8) -> 3V3_SW -> MT3608 -> +5V (5.1 V)"),
]


def label(net, x, y, ang):
    just = {0: "left", 180: "right", 90: "left", 270: "right"}[int(ang) % 360]
    return ["global_label", Q(net), ["shape", "passive"], ["at", round(x, 2), round(y, 2), int(ang) % 360],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", 1.27, 1.27]], ["justify", just]], ["uuid", Q(uid("lbl", net, x, y))],
            ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", round(x, 2), round(y, 2), 0],
             ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]]]


def main():
    lib_syms, used = [], set()
    items = []
    for ref, (val, fp, lcsc, mpn, pins, _) in PARTS.items():
        lib_id, src, X, Y = SYMS[ref]
        if isinstance(src, tuple):
            sym, _ = lib_symbol(*src)
        else:
            sym = src
        if lib_id not in used:
            used.add(lib_id)
            s2 = [x for x in sym]
            s2[1] = Q(lib_id)
            lib_syms.append(s2)
        pl = pins_of(sym)
        su = uid("sym", ref)
        props = [
            ["property", Q("Reference"), Q(ref), ["at", X, Y - 3.81 if ref[0] in "RCLD" else Y - 2.54, 0],
             ["effects", ["font", ["size", 1.27, 1.27]], ["justify", "left"]]],
            ["property", Q("Value"), Q(val), ["at", X, Y + 3.81, 0],
             ["effects", ["font", ["size", 1.27, 1.27]], ["justify", "left"]]],
            ["property", Q("Footprint"), Q(fp), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
            ["property", Q("Datasheet"), Q(""), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
            ["property", Q("LCSC"), Q(lcsc), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
            ["property", Q("MPN"), Q(mpn), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
        ]
        if ref[0] in "RCL" or ref == "D2":
            props[0][3] = ["at", X + 2.54, Y - 1.27, 0]
            props[1][3] = ["at", X + 2.54, Y + 1.27, 0]
        node = ["symbol", ["lib_id", Q(lib_id)], ["at", X, Y, 0], ["unit", 1], ["exclude_from_sim", "no"],
                ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["uuid", Q(su)]] + props
        for num, nm, px, py, pa in pl:
            node.append(["pin", Q(num), ["uuid", Q(uid("pin", ref, num))]])
        node.append(["instances", ["project", Q(PROJECT), ["path", Q("/" + ROOT), ["reference", Q(ref)], ["unit", 1]]]])
        items.append(node)
        for num, nm, px, py, pa in pl:
            x, y = X + px, Y - py
            net = pins.get(num)
            if net is None:
                raise SystemExit(f"{ref} pin {num} ({nm}) missing from netlist")
            if net:
                items.append(label(net, x, y, (pa + 180) % 360))
            else:
                items.append(["no_connect", ["at", round(x, 2), round(y, 2)], ["uuid", Q(uid("nc", ref, num))]])
    flag, _ = lib_symbol("power", "PWR_FLAG")
    s2 = list(flag)
    s2[1] = Q("power:PWR_FLAG")
    lib_syms.append(s2)
    for k, (net, X, Y) in enumerate(FLAGS):
        ref = f"#FLG0{k + 1:02d}"
        items.append(["symbol", ["lib_id", Q("power:PWR_FLAG")], ["at", X, Y, 0], ["unit", 1],
                      ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"],
                      ["uuid", Q(uid("flag", net))],
                      ["property", Q("Reference"), Q(ref), ["at", X, Y + 2, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
                      ["property", Q("Value"), Q("PWR_FLAG"), ["at", X, Y - 3.81, 0], ["effects", ["font", ["size", 1.0, 1.0]]]],
                      ["property", Q("Footprint"), Q(""), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
                      ["property", Q("Datasheet"), Q(""), ["at", X, Y, 0], ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]],
                      ["pin", Q("1"), ["uuid", Q(uid("flagpin", net))]],
                      ["instances", ["project", Q(PROJECT), ["path", Q("/" + ROOT), ["reference", Q(ref)], ["unit", 1]]]]])
        items.append(label(net, X, Y, 270))
    for x, y, sz, t in NOTES:
        items.append(["text", Q(t), ["exclude_from_sim", "no"], ["at", x, y, 0],
                      ["effects", ["font", ["size", sz, sz]], ["justify", "left"]], ["uuid", Q(uid("note", t))]])
    sch = ["kicad_sch", ["version", 20250114], ["generator", Q("gen_sch.py")], ["generator_version", Q("9.0")],
           ["uuid", Q(ROOT)], ["paper", Q("A3")],
           ["title_block", ["title", Q("RP2350 smart card back plate")], ["date", Q("2026-11-23")], ["rev", Q("1.0")],
            ["comment", 1, Q("SEC1210 + Amphenol 7712 on the Waveshare RP2350-Touch-LCD-3.5 J8 header")]],
           ["lib_symbols"] + lib_syms] + items + [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]],
                                                   ["embedded_fonts", "no"]]
    with open(OUT, "w") as f:
        f.write(dump(sch) + "\n")
    lib = ["kicad_symbol_lib", ["version", 20241209], ["generator", Q("gen_sch.py")], ["generator_version", Q("9.0")],
           SEC1210, CARD]
    with open(os.path.join(HERE, "lib", "rp2350_plate.kicad_sym"), "w") as f:
        f.write(dump(lib) + "\n")
    with open(os.path.join(HERE, "sym-lib-table"), "w") as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "rp2350_plate")(type "KiCad")'
                '(uri "${KIPRJMOD}/lib/rp2350_plate.kicad_sym")(options "")(descr "project parts"))\n)\n')
    with open(os.path.join(HERE, "fp-lib-table"), "w") as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "rp2350_plate")(type "KiCad")'
                '(uri "${KIPRJMOD}/lib/rp2350_plate.pretty")(options "")(descr "project footprints"))\n)\n')
    pro = os.path.join(HERE, PROJECT + ".kicad_pro")
    if not os.path.exists(pro):
        with open(pro, "w") as f:
            f.write('{\n  "meta": {"filename": "%s.kicad_pro", "version": 3},\n  "board": {},\n'
                    '  "schematic": {},\n  "sheets": [["%s", "Root"]]\n}\n' % (PROJECT, ROOT))
    print("written", OUT)


if __name__ == "__main__":
    main()

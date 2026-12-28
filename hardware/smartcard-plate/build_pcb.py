#!/usr/bin/env python3
"""Build rp2350-smartcard-plate.kicad_pcb (outline, holes, footprints, nets, placement).

Run inside the KiCad 9 container (pcbnew Python). Routing is done afterwards by route.py.
"""
import math
import os
import sys
import uuid

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import PARTS, PLACE  # noqa: E402

FPLIB = "/usr/share/kicad/footprints"
SCH_NS = uuid.UUID("6f1c2a52-3c1e-4b8e-9d55-2a9f0c1d7e10")   # same namespace as gen_sch.py
OUT = os.path.join(HERE, "rp2350-smartcard-plate.kicad_pcb")

W, H = 92.44, 61.0
R_LEFT, R_RIGHT = 1.0, 6.0
CAM = (41.5, 21.5, 70.0, 40.0, 2.0)          # camera window x1,y1,x2,y2,r
HOLES = [(82.22, 6.75), (82.22, 55.75)]      # M2, screwed (left two are under the card path); fitted to test prints 2026-11-25 (drawing: 6.25 / 54.75)
J1_PIN1 = (26.9, 55.45)                      # J8 pin 1 centre (+2 mm 2026-11-23 after test prints; +1 mm more on 2026-11-24 was too much, reverted)
J2_CENTRE = (14.5, 30.5)
LOGO = (81.0, 22.2)                          # XSS logo centre (18 x 17.2 mm silkscreen)
LOGO_BOX = (71.6, 13.2, 90.4, 31.2)          # kept free of stitching vias                     # card connector origin; card enters from x=0


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def seg(board, a, b, layer=pcbnew.Edge_Cuts, w=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pt(*a))
    s.SetEnd(pt(*b))
    s.SetLayer(layer)
    s.SetWidth(mm(w))
    board.Add(s)


def arc(board, centre, start, angle_deg, layer=pcbnew.Edge_Cuts, w=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_ARC)
    s.SetCenter(pt(*centre))
    s.SetStart(pt(*start))
    s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(angle_deg, pcbnew.DEGREES_T), True)
    s.SetLayer(layer)
    s.SetWidth(mm(w))
    board.Add(s)


def rrect(board, x1, y1, x2, y2, rtl, rtr, rbr, rbl):
    """Rounded rectangle on Edge.Cuts, clockwise in screen coordinates (y down)."""
    seg(board, (x1 + rtl, y1), (x2 - rtr, y1))
    arc(board, (x2 - rtr, y1 + rtr), (x2 - rtr, y1), 90)
    seg(board, (x2, y1 + rtr), (x2, y2 - rbr))
    arc(board, (x2 - rbr, y2 - rbr), (x2, y2 - rbr), 90)
    seg(board, (x2 - rbr, y2), (x1 + rbl, y2))
    arc(board, (x1 + rbl, y2 - rbl), (x1 + rbl, y2), 90)
    seg(board, (x1, y2 - rbl), (x1, y1 + rtl))
    arc(board, (x1 + rtl, y1 + rtl), (x1, y1 + rtl), 90)


def load_fp(spec):
    lib, name = spec.split(":")
    path = os.path.join(HERE, "lib", lib + ".pretty") if lib == "rp2350_plate" else os.path.join(FPLIB, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit(f"footprint not found: {spec}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def padpos(fp, num):
    for p in fp.Pads():
        if p.GetNumber() == num:
            v = p.GetPosition()
            return (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
    raise KeyError(num)


def main():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_MinClearance = mm(0.15)
    ds.m_ViasMinSize = mm(0.5)
    ds.m_MinThroughDrill = mm(0.3)
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.m_HoleClearance = mm(0.25)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.2))
    nc.SetTrackWidth(mm(0.25))
    nc.SetViaDiameter(mm(0.6))
    nc.SetViaDrill(mm(0.3))

    rrect(board, 0, 0, W, H, R_LEFT, R_RIGHT, R_RIGHT, R_LEFT)
    x1, y1, x2, y2, r = CAM
    rrect(board, x1, y1, x2, y2, r, r, r, r)

    nets = {}

    def net(name):
        if not name:
            return None
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            nets[name] = ni
        return nets[name]

    # KiCad's implicit nets for unconnected pins, taken from the schematic netlist (sch.net)
    nc_names = {}
    netfile = os.path.join(HERE, "sch.net")
    if os.path.exists(netfile):
        import re
        txt = open(netfile).read()
        for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "(unconnected-[^"]+)"\)(.*?)\)\s*\)', txt, re.S):
            for r, pn in re.findall(r'\(ref "([^"]+)"\) \(pin "([^"]+)"\)', m.group(2)):
                nc_names[(r, pn)] = m.group(1)

    for hx, hy in HOLES:
        fp = load_fp("MountingHole:MountingHole_2.2mm_M2")
        fp.SetBoardOnly(True)
        fp.SetPosition(pt(hx, hy))
        fp.SetReference(f"H{HOLES.index((hx, hy)) + 1}")
        fp.Reference().SetVisible(False)
        board.Add(fp)

    for ref, (val, fps, lcsc, mpn, pins, _) in PARTS.items():
        fp = load_fp(fps)
        fp.SetReference(ref)
        fp.SetValue(val)
        for k, v in (("LCSC", lcsc), ("MPN", mpn)):
            if v:
                fp.SetField(k, v)
                f = fp.GetFieldByName(k)
                f.SetVisible(False)
                f.SetLayer(pcbnew.F_Fab)
        board.Add(fp)
        if ref == "J1":
            # bottom side: flip left-right, then rotate so pins run +X and the odd row is at +Y
            fp.SetPosition(pt(0, 0))
            fp.Flip(pt(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            fp.SetOrientationDegrees(-90)
            p1 = padpos(fp, "1")
            fp.SetPosition(pt(J1_PIN1[0] - p1[0], J1_PIN1[1] + 1.53 - p1[1]))  # pad 1 sits 1.53 mm outward
        elif ref == "J2":
            fp.SetOrientationDegrees(-90)
            fp.SetPosition(pt(*J2_CENTRE))
        else:
            x, y, rot, side = PLACE[ref]
            fp.SetPosition(pt(x, y))
            fp.SetOrientationDegrees(rot)
            if side == "B":
                fp.Flip(pt(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetPath(pcbnew.KIID_PATH("/" + str(uuid.uuid5(SCH_NS, "sym/" + ref))))   # link to schematic symbol
        fp.SetSheetname("Root")
        fp.SetSheetfile("rp2350-smartcard-plate.kicad_sch")
        if ref not in ("J1", "J2"):
            fp.Reference().SetLayer(pcbnew.F_Fab)   # JLCPCB assembles these; keep the silkscreen clean
        for p in fp.Pads():
            n = pins.get(p.GetNumber(), None)
            if p.GetNumber() and n is None:
                raise SystemExit(f"{ref} pad {p.GetNumber()} not in netlist")
            if n:
                p.SetNet(net(n))
            elif (ref, p.GetNumber()) in nc_names:
                p.SetNet(net(nc_names[(ref, p.GetNumber())]))

    logo = load_fp("rp2350_plate:Logo_XSS")
    logo.SetReference("LOGO1")
    logo.SetPosition(pt(*LOGO))
    logo.SetBoardOnly(True)
    board.Add(logo)

    # silkscreen labels
    def text(t, x, y, size=1.0, layer=pcbnew.F_SilkS, mirror=False):
        tx = pcbnew.PCB_TEXT(board)
        tx.SetText(t)
        tx.SetPosition(pt(x, y))
        tx.SetLayer(layer)
        tx.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        tx.SetTextThickness(mm(size * 0.15))
        tx.SetMirrored(mirror)
        board.Add(tx)

    text("RP2350 SMART CARD PLATE v1.0", 58, 5.0, 1.2)
    text("SeedKeeper / SEC1210 reader  2026-11", 58, 7.2, 0.8)
    text("CAMERA", 55.75, 20.4, 0.8)
    text("PWR", 53.4, 42.0, 0.8)
    text("card in, chip down", 17.0, 60.0, 0.8, pcbnew.F_SilkS)
    text("J8 pin 1", J1_PIN1[0] - 4.6, J1_PIN1[1] + 1.53, 0.8, pcbnew.B_SilkS, True)   # beside pad 1 (edge too close below)
    text("plugs onto Waveshare RP2350-Touch-LCD-3.5 J8", 46.0, 46.4, 0.9, pcbnew.B_SilkS, True)
    j1 = board.FindFootprintByReference("J1")
    j1.Reference().SetPosition(pt(68.6, J1_PIN1[1] - 1.25))

    # sanity checks on the two mechanical parts
    j1 = board.FindFootprintByReference("J1")
    # pad centres sit 1.53 mm outward from the pin centres (XKB land pattern, +-2.8 mm)
    x1, y1 = J1_PIN1
    for n, (ex, ey) in ((1, (x1, y1 + 1.53)), (2, (x1, y1 - 2.54 - 1.53)), (31, (x1 + 15 * 2.54, y1 + 1.53)),
                        (32, (x1 + 15 * 2.54, y1 - 2.54 - 1.53))):
        px, py = padpos(j1, str(n))
        assert abs(px - ex) < 0.02 and abs(py - ey) < 0.02, (n, px, py)
    j2 = board.FindFootprintByReference("J2")
    cx, cy = padpos(j2, "C1"), padpos(j2, "C5")
    assert abs(cx[0] - 26.55) < 0.02 and abs(cx[1] - 22.88) < 0.02, cx
    assert abs(cy[0] - 2.45) < 0.02 and abs(cy[1] - 22.88) < 0.02, cy
    bb = j2.GetCourtyard(pcbnew.F_CrtYd).BBox()
    print("J2 courtyard x %.2f..%.2f y %.2f..%.2f" % (pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetRight()),
                                                       pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetBottom())))
    board.Save(OUT)
    print("saved", OUT, "nets", len(nets))


if __name__ == "__main__":
    main()

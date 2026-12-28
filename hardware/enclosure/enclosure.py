"""Enclosure for the Waveshare RP2350-Touch-LCD-3.5 + smart card back plate (SeedSigner-Touch).

Two main printed parts (plus the button strip, three buttons and the camera cap), held together by 4 x countersunk M2x12 screws from the back:
two through the card plate's holes into the Waveshare standoffs, two straight into the plastic at the card end. Hooks hold the far end of the tray:
  - tray:  frame around the glass, which is flush with its front (v7; no lip) + walls. Openings: USB-C and the card slot on the
           left edge (card/USB end, seen from the back) and three button openings
           (PWR / RESET / BOOT) on the top edge. Print it front face down.
           Two shelves under the card plate's corners stop the stack from coming out at the front.
  - cover: flat back with a push-fit socket for the camera module and posts behind the plate, so the stack
           can't be pushed in; the two far screws clamp plate and standoffs to it. Printed outer face down (file is already flipped).

  - camera-cap: pushes over the camera socket from the inside and holds the module against the socket's lip.
  - button strip: piece of the top wall with three close-fitting holes. The buttons go into it from the inside, then it slides
           down into V grooves in the tray, after the Waveshare board and before the card plate. The cover locks it.
  - button (print 3): cap through the strip, a flange behind it on all four sides, and a thick stem to the switch.
The tray goes over the Waveshare board from the front (v7), then strip, card plate and cover from the back. Nothing fixed to the tray may
stick inwards where the board passes (the v2 flexure buttons broke; the v2 USB sleeve hit the LCD ribbon cable). See README.md for the changes since v2.

Geometry, in the plate's coordinates (seen from the back: x right, y down, z towards the back, mm), from:
  - Waveshare's dimension drawing and ../smartcard-plate/export_waveshare_3d.py (glass, LCD, PCB, parts);
  - ../smartcard-plate/build_pcb.py (plate outline, camera window, J8 pin 1) and
    ../smartcard-plate/production/plate-parts.json (plate part courtyards, written by export_3d.py);
  - measured on the assembled stack: glass front to plate back 18.6 mm, to connector top 22.1 mm.
Not measured / estimated: the smart card height in the 7712 connector (CARD_Z0), the side buttons'
height and actuator position. USB-C port face: 12 mm inside the glass/plate edge (user, 2026-12-25). Print a test before relying on it.

Run with CadQuery 2.8 (pip install cadquery, e.g. in a venv):  python enclosure.py
Writes enclosure-tray.{step,stl}, enclosure-camera-cap.{step,stl}, enclosure-button-strip.{step,stl}, enclosure-button.step,
enclosure-buttons.stl (3 pieces), enclosure-button-fit-test.stl (short piece of the tray wall), enclosure-cover.{step,stl} (print orientation) and enclosure-assembly.step
(enclosure + simplified electronics + a card, for viewing), and prints an interference check.
"""
import ast
import json
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
PLATE_DIR = os.path.join(HERE, "..", "smartcard-plate")


def constants(path, names):
    """Read literal constants from another script without importing it (those need pcbnew)."""
    tree = ast.parse(open(path).read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                targets = t.elts if isinstance(t, ast.Tuple) else [t]
                values = node.value.elts if isinstance(node.value, ast.Tuple) and isinstance(t, ast.Tuple) else [node.value]
                for tt, vv in zip(targets, values):
                    if isinstance(tt, ast.Name) and tt.id in names:
                        out[tt.id] = ast.literal_eval(vv)
    return out


WS = constants(os.path.join(PLATE_DIR, "export_waveshare_3d.py"),
               {"HOLES", "PCB", "GLASS_T", "LCD_T", "LCD_FRAME", "PARTS", "STANDOFF_H", "STANDOFF_D", "SOCKET_H", "PITCH"})
PL = constants(os.path.join(PLATE_DIR, "build_pcb.py"), {"W", "H", "R_LEFT", "R_RIGHT", "CAM", "HOLES", "J1_PIN1"})
PLATE_PARTS = json.load(open(os.path.join(PLATE_DIR, "production", "plate-parts.json")))

# -- stack heights (z) -----------------------------------------------------------------------------
BOARD_BACK = 1.51                                  # Waveshare PCB back (KiCad board body thickness)
GLASS_FRONT = -(WS["GLASS_T"] + WS["LCD_T"])       # -5.99: glass front to PCB back = 7.5 mm (drawing)
STACK_PLATE = 18.3                                 # glass front to the plate's back (user, 2026-12-25: both ends, level)
STACK_PLATE_MAX = 18.6                             # first measurement the same day: parts of the cover stay clear of this
STACK_TOTAL = 22.1                                 # glass front to the top of the card connector (measured, same day)
PLATE_T = 1.6
PLATE_TOP = GLASS_FRONT + STACK_PLATE              # 12.31
PLATE_TOP_MAX = GLASS_FRONT + STACK_PLATE_MAX      # 12.61
PLATE_BOT = PLATE_TOP - PLATE_T                    # 10.71
J2_H = STACK_TOTAL - STACK_PLATE                   # 3.8 (22.1 - 18.3; 3.6 in the distributor data)
CARD_Z0 = PLATE_TOP + 1.9                          # card underside in the connector (ESTIMATE)
CARD_T = 0.76

# -- enclosure parameters --------------------------------------------------------------------------
GW, GH = 92.44, 61.0                               # glass outline (R6), = plate outline
CLR = 0.05                                         # clearance per side around glass / plate (0.3 was too loose, 0.05 fits much better: user, 2026-12-26)
WALL = 2.6
FRONT = GLASS_FRONT                                # -5.99: glass flush with the front (user, 2026-12-26; v6 had a 1.2 mm lip over it)
GLASS_R = 6.0                                      # glass corners
FRONT_CHAMFER = 0.4                                # inner front edge: lead-in for the glass, and room for the first layer's squeeze-out
# Shelves in the tray under the card plate's corners at the card end (y ranges): they stop the plate, and with it the Waveshare
# board on its header, from moving out at the front. The far end is held by the two screws into the standoffs.
SHELVES = [(0.0, 13.0), (48.0, GH)]
SHELF_W, SHELF_GAP = 3.0, 0.1                      # width; gap below the plate
INNER_BACK = GLASS_FRONT + STACK_TOTAL + 1.1                       # 17.21: cover inner surface, 1.1 mm above the connector
COVER_T = 2.0
WALL_CARD = 4.8                                    # card end: thicker, room for the countersunk heads beside the plate's square corners (v7: 4.0)
X0, Y0, X1, Y1 = -CLR - WALL_CARD, -CLR - WALL, GW + CLR + WALL, GH + CLR + WALL   # outer outline
OUTER_R = 2.0
# 4 x countersunk M2x12 from the back, heads flush with the cover (v8, user 2026-12-27; no brass inserts since v6: the inserts went in crooked in the thin walls: user, 2026-12-26).
SCREW_L, SCREW_CLEAR = 12.0, 2.4
SINK_D, SCREW_HEAD_D = 4.4, 3.8                    # 90 degree countersink at the surface; M2 head (DIN 965 / ISO 7046: at most 3.8)
TRAY_SCREWS = [(-2.0, 0.2), (-2.0, GH - 0.2)]      # card end, in the solid wall corners, between the outer edge and the card slot
TRAY_HOLE, TRAY_HOLE_DEPTH = 1.7, 11.0             # the screw cuts its own thread
PLATE_SCREWS = PL["HOLES"]                         # through the plate's two holes into the Waveshare standoffs
TUBE_D, TUBE_GAP = 6.0, 0.1                        # guide tubes on the cover, down to the plate
# Hooks on the cover that catch in the far wall: that end of the tray has no screws. (x, z) profiles.
HOOKS = [(11.0, 23.0), (37.0, 49.0)]               # y ranges
HOOK_X = GW + CLR - 0.15                           # outer face of the tongue
HOOK_TONGUE = (HOOK_X - 1.6, PLATE_TOP_MAX + 0.3)  # inner face, end
HOOK_NUB = [(HOOK_X - 0.1, 14.95), (HOOK_X + 0.75, 14.55), (HOOK_X + 0.75, 14.25), (HOOK_X - 0.1, 13.25)]
HOOK_GROOVE = [(HOOK_X - 0.1, 15.13), (HOOK_X + 1.05, 14.6), (HOOK_X + 1.05, 13.9), (HOOK_X - 0.1, 12.75)]
BUTTONS = [("PWR", 21.15), ("RESET", 29.65), ("BOOT", 38.15)]   # x centres (8.50 apart on the drawing)
SLOT_Y0, SLOT_Y1 = 2.0, 57.4                       # card slot in the left wall (card 53.98 wide)
SLOT_Z0, SLOT_Z1 = PLATE_TOP_MAX + 0.8, PLATE_TOP_MAX + 3.4
# USB-C opening (y0, y1, z0, z1), directly in the tray wall.
USB_FACE_X = 12.0                                  # port face, inside the glass/plate edge (measured by the user)
USB_Y, USB_Z = 30.45, BOARD_BACK + 1.6             # port centre
USB_THROAT = (USB_Y - 6.5, USB_Y + 6.5, USB_Z - 3.6, USB_Z + 3.6)   # 13 x 7.2 (USB-C plug bodies are at most 12.35 x 6.5)
USB_R, USB_CHAMFER = 1.5, 1.2                      # corner radius; lead-in on the outer face
# Buttons: held in a strip that slides into the tray wall from the back (v5). The loose v3/v4 buttons needed an opening
# taller than the cap to get in over the switch, so they fell out, and their 1.3 mm stem slid under the plunger (user, 2026-12-26).
BTN_Z = 3.1                                        # centre height: plunger about z 2.0-3.0, up to 0.8 higher in the user's photos
BTN_W, BTN_H, BTN_FIT = 5.0, 5.0, 0.15             # cap width (x), height (z); clearance per side in the strip
BTN_FLANGE, BTN_FLANGE_T = 0.9, 1.0                # flange beyond the cap on all four sides; thickness
BTN_STEM_IN = 0.2                                  # stem this much smaller than the cap per side: 4.6 x 4.6 mm
BTN_OUT = 1.5                                      # how far the cap sticks out
BTN_REACHES = ((3.6, 0),)                           # (stem tip from the wall's inner face, dots on the stem); three buttons of each are printed
                                                   # 3.6: the user's choice (2026-12-27). Longer ones bend the switch's grey plunger down when the
                                                   # buttons go in, and the switch then no longer works; 4.2 (v5-v7) also kept PWR and RESET pressed; 2.6 (v3) was too short
BTN_TIP = 0.6                                      # chamfer around the tip, so it rides over the plunger when the strip slides in (any way round)
STRIP_X = (16.0, 43.3)                             # strip body; the V tongues stick out STRIP_V further
STRIP_Z = -1.6                                     # bottom of the strip body
STRIP_V, STRIP_VB, STRIP_VT = 0.8, 1.6, 0.4        # V tongue: depth, width at the base and at the tip
STRIP_FIT = 0.12                                   # clearance per side in the tray
STRIP_RIB = (34.8, 43.0, 1.2)                      # cover rib behind the strip's top edge: x range (clear of the card connector), thickness
PCB_NOTCH = (13.5, 45.0, 4.7)                      # the Waveshare PCB is cut back at the switches (user's photos): x0, x1, edge y
SWITCH_DY = 1.1                                    # switches sit this much deeper than in export_waveshare_3d.py: plunger tip at y 3.45-3.8
                                                   # (from the user's photos, 2026-12-26; the 2.6 stem didn't reach them)
# Camera socket in the cover. The module goes in from the inside, lens outwards, flex towards +x (its connector).
CAM_SIZE = 8.5                                     # square module (measured by the user, 2026-12-25)
CAM_H = 5.5                                        # module height (ESTIMATE, only for the model; the cap adapts)
CAM_X, CAM_Y = 48.8, 30.5                          # centre; the cap must fit in the plate's window (x from 41.5)
CAM_PLAY = 0.15                                    # total play of the module in the socket
CAM_STICKS_OUT = 1.6                               # how far the lens stuck out with a 0.6 mm lip (measured by the user, 2026-12-26)
CAM_RECESS = 0.4                                   # lens now this far below the cover's surface
CAM_LIP_T = 0.6 + CAM_STICKS_OUT + CAM_RECESS      # 2.6: lip in front of the module (thicker than the cover, inside the socket)
CAM_LIP_W = 0.5                                    # lip overlap per side
CAM_WALL = 1.2
CAM_FLEX_W = 7.0                                   # slot for the flex cable
CAM_FRONT = INNER_BACK + COVER_T - CAM_LIP_T       # module front face
CAM_SOCKET_END = PLATE_TOP_MAX + 0.2
CAP_FIT, CAP_RIB = 0.1, 0.2                        # cap clearance per side; crush ribs (0.1 mm interference)
CAP_PLUNGER, CAP_SKIRT, CAP_T = 0.3, 5.0, 1.2      # same grip on the socket as v2 (8.5 mm - module height)
POSTS = [(38.0, 10.0), (75.0, 10.0), (88.5, 33.0), (58.0, 50.0), (89.5, 55.5)]   # free spots on the plate top

PADS = [(2.0, 0.8, 21.0, 3.4), (2.0, 56.0, 21.0, 58.6)]   # hold the card side down (connector is full width, y 0.8-58.6, for x 0.4-22)


# -- helpers: plate coordinates (y down) -> CadQuery (y up) ----------------------------------------
def box(x0, y0, z0, x1, y1, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, -y1, z0))


def rrect(x0, y0, x1, y1, r, z0, z1, r_right=None):
    w = (cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, -(y0 + y1) / 2)
         .rect(x1 - x0, y1 - y0).extrude(z1 - z0))
    if r_right is None:
        return w.edges("|Z").fillet(r) if r > 0 else w
    w = w.edges("|Z and <X").fillet(r)
    return w.edges("|Z and >X").fillet(r_right)


def cyl(x, y, z0, z1, d):
    return cq.Workplane("XY").workplane(offset=z0).center(x, -y).circle(d / 2).extrude(z1 - z0)


def funnel(x0, a, x1, b):
    """Loft between two y/z rectangles (y0, y1, z0, z1) at x0 and x1."""
    def wire(x, q):
        pts = [cq.Vector(x, -y, z) for y, z in ((q[0], q[2]), (q[1], q[2]), (q[1], q[3]), (q[0], q[3]))]
        return cq.Wire.makePolygon(pts, close=True)
    return cq.Workplane(obj=cq.Solid.makeLoft([wire(x0, a), wire(x1, b)], True))


def grow(q, d):
    return (q[0] - d, q[1] + d, q[2] - d, q[3] + d)


def xbox(x0, x1, q):
    return box(x0, q[0], q[2], x1, q[1], q[3])


def xz(profile, y0, y1):
    """Extrude an (x, z) profile from y0 to y1."""
    return cq.Workplane("XZ").polyline(profile).close().extrude(y1 - y0).translate((0, -y0, 0))


# -- printed parts ---------------------------------------------------------------------------------
def tray():
    t = rrect(X0, Y0, X1, Y1, OUTER_R, FRONT, INNER_BACK)
    shelf = PLATE_BOT - SHELF_GAP
    # opening: glass-shaped from the front up to the plate, then with the plate's square corners at the card end
    t = t.cut(rrect(-CLR, -CLR, GW + CLR, GH + CLR, GLASS_R + CLR, FRONT - 1, INNER_BACK + 1))
    t = t.cut(rrect(-CLR, -CLR, GW / 2, GH + CLR, 1.0, shelf, INNER_BACK + 1))
    t = t.cut(rrect(-CLR - FRONT_CHAMFER, -CLR - FRONT_CHAMFER, GW + CLR + FRONT_CHAMFER, GH + CLR + FRONT_CHAMFER,
                    GLASS_R + CLR + FRONT_CHAMFER, FRONT - 1, FRONT + FRONT_CHAMFER).faces(">Z").chamfer(FRONT_CHAMFER - 0.001))
    for y0, y1 in SHELVES:         # 45 degrees underneath, so they print without supports
        t = t.union(xz([(-CLR - 0.5, shelf), (SHELF_W, shelf), (SHELF_W, shelf - 0.6), (-CLR - 0.5, shelf - 1.1 - SHELF_W - CLR)],
                       max(y0, -CLR - 0.5), min(y1, GH + CLR + 0.5)))
    for x, y in TRAY_SCREWS:
        t = t.cut(cyl(x, y, INNER_BACK - TRAY_HOLE_DEPTH, INNER_BACK + 1, TRAY_HOLE))
    for y0, y1 in HOOKS:           # grooves for the cover's hooks
        t = t.cut(xz(HOOK_GROOVE, y0 - 0.3, y1 + 0.3))
    # left edge: USB-C opening with a lead-in chamfer, and the card slot
    t = t.cut(xbox(X0 - 1, 0.0, USB_THROAT).edges("|X").fillet(USB_R))
    t = t.cut(funnel(X0, grow(USB_THROAT, USB_CHAMFER), X0 + USB_CHAMFER, USB_THROAT))
    # the slot is open to the top of the wall (no long bridge to print); the cover's rib closes it
    t = t.cut(box(X0 - 1, SLOT_Y0, SLOT_Z0, 0.0, SLOT_Y1, INNER_BACK + 1))
    t = t.cut(box(X0 - 1, SLOT_Y0 - 0.5, SLOT_Z0 - 0.5, X0 + 0.8, SLOT_Y1 + 0.5, SLOT_Z0))
    return t.cut(strip_body(STRIP_FIT, INNER_BACK + 1))    # top edge: cut-out with V grooves for the button strip


def strip_body(fit=0.0, top=INNER_BACK - 0.1):
    """Button strip without holes; fit > 0 gives the cut-out in the tray."""
    x0, x1, z0 = STRIP_X[0] - fit, STRIP_X[1] + fit, STRIP_Z - fit
    b = box(x0, Y0 - (1 if fit else 0), z0, x1, -CLR + (1 if fit else 0), top)
    ym, hb, ht = (Y0 - CLR) / 2, STRIP_VB / 2 + fit, STRIP_VT / 2 + fit
    # tongue: hull of the body edge (wide) and the tip (narrow); a loft over the wall depth in three slabs
    def slab(ya, da, yb, db):
        def wire(y, d):
            return cq.Wire.makePolygon([cq.Vector(x, -y, z) for x, z in
                                        ((x0 - d, z0 - d), (x1 + d, z0 - d), (x1 + d, top), (x0 - d, top))], close=True)
        return cq.Workplane(obj=cq.Solid.makeLoft([wire(ya, da), wire(yb, db)], True))
    b = b.union(slab(ym - hb, 0.0, ym - ht, STRIP_V)).union(slab(ym - ht, STRIP_V, ym + ht, STRIP_V))
    return b.union(slab(ym + ht, STRIP_V, ym + hb, 0.0))


def strip():
    b = strip_body()
    w, h = BTN_W / 2 + BTN_FIT, BTN_H / 2 + BTN_FIT
    for _, c in BUTTONS:
        b = b.cut(box(c - w, Y0 - 1, BTN_Z - h, c + w, 1.0, BTN_Z + h))
    return b


def button(c, dy=0.0, dz=0.0, reach=BTN_REACHES[0][0], dots=0):
    """Button at x centre c, flange against the strip; dy > 0 is pressed inwards."""
    def sq(d, y0, y1):
        w, h = BTN_W / 2 + d, BTN_H / 2 + d
        return box(c - w, y0, BTN_Z - h, c + w, y1, BTN_Z + h)
    def wire(d, y):
        w, h = BTN_W / 2 + d, BTN_H / 2 + d
        return cq.Wire.makePolygon([cq.Vector(x, -y, z) for x, z in
                                    ((c - w, BTN_Z - h), (c + w, BTN_Z - h), (c + w, BTN_Z + h), (c - w, BTN_Z + h))], close=True)
    fy = -CLR + BTN_FLANGE_T
    cone = BTN_FLANGE + BTN_STEM_IN                # 45 degrees, so the flange prints without supports
    b = sq(0, Y0 - BTN_OUT, 0).edges(">Y").fillet(0.6).union(sq(BTN_FLANGE, -CLR, fy))
    b = b.union(cq.Workplane(obj=cq.Solid.makeLoft([wire(BTN_FLANGE, fy), wire(-BTN_STEM_IN, fy + cone)], True)))
    tip = -CLR + reach
    b = b.union(sq(-BTN_STEM_IN, 0, tip).faces("<Y").chamfer(BTN_TIP))
    for i in range(dots):                          # length mark on the side of the stem
        b = b.cut(cq.Workplane("YZ").workplane(offset=c - BTN_W / 2 - 0.1).center(-tip + 1.1, BTN_Z + 1.3 - 1.4 * i).circle(0.4).extrude(0.8))
    return b.translate((0, -dy, dz))


def usb_plug(w=12.0, h=6.0, length=25.0):
    """Typical USB-C cable plug body, fully inserted (body against the port face)."""
    return box(USB_FACE_X - length, USB_Y - w / 2, USB_Z - h / 2, USB_FACE_X, USB_Y + w / 2, USB_Z + h / 2)


def square(size, z0, z1):
    h = size / 2
    return box(CAM_X - h, CAM_Y - h, z0, CAM_X + h, CAM_Y + h, z1)


def camera_cap(cam_h=CAM_H):
    """Cap in its place behind a module of height cam_h (fits about 4.3 to 7.3 mm)."""
    base = CAM_FRONT - cam_h - CAP_PLUNGER         # face that carries the plunger and the skirt
    outer = CAM_SIZE + CAM_PLAY + 2 * CAM_WALL     # socket outside
    inner = outer + 2 * CAP_FIT
    size = inner + 2 * CAM_WALL
    c = square(size, base - CAP_T, base + CAP_SKIRT).cut(square(inner, base, base + CAP_SKIRT + 1))
    # open side for the flex
    c = c.cut(box(CAM_X + inner / 2 - 0.01, CAM_Y - size, base, CAM_X + size, CAM_Y + size, base + CAP_SKIRT + 1))
    c = c.union(square(CAM_SIZE - 0.7, base - 0.01, base + CAP_PLUNGER))
    for sgn in (-1, 1):                            # crush ribs on the two flanks
        for dx in (-3.0, 3.0):
            y0, y1 = sorted((CAM_Y + sgn * (inner / 2 - CAP_RIB), CAM_Y + sgn * (inner / 2 + 0.01)))
            c = c.union(box(CAM_X + dx - 0.5, y0, base, CAM_X + dx + 0.5, y1, base + CAP_SKIRT))
    return c


def countersink(x, y, d):
    """90 degree cone, d wide at the cover's surface."""
    z = INNER_BACK + COVER_T
    return cq.Workplane(obj=cq.Solid.makeCone(0.0, d / 2 + 0.5, d / 2 + 0.5, pnt=cq.Vector(x, -y, z - d / 2)))


def cover():
    c = rrect(X0, Y0, X1, Y1, OUTER_R, INNER_BACK, INNER_BACK + COVER_T)
    pocket = CAM_SIZE + CAM_PLAY
    c = c.union(square(pocket + 2 * CAM_WALL, CAM_SOCKET_END, INNER_BACK + 0.01))
    c = c.cut(square(pocket, CAM_SOCKET_END - 1, CAM_FRONT))
    c = c.cut(square(CAM_SIZE - 2 * CAM_LIP_W, CAM_FRONT - 1, INNER_BACK + COVER_T + 1))
    c = c.cut(box(CAM_X, CAM_Y - CAM_FLEX_W / 2, CAM_SOCKET_END - 1, CAM_X + pocket, CAM_Y + CAM_FLEX_W / 2, CAM_FRONT))
    for x, y in PLATE_SCREWS:
        c = c.union(cyl(x, y, PLATE_TOP + TUBE_GAP, INNER_BACK + 0.01, TUBE_D))
    for x, y in TRAY_SCREWS + PLATE_SCREWS:
        c = c.cut(cyl(x, y, PLATE_TOP - 1, INNER_BACK + COVER_T + 1, SCREW_CLEAR))
        c = c.cut(countersink(x, y, SINK_D))
    for y0, y1 in HOOKS:
        c = c.union(box(HOOK_TONGUE[0], y0, HOOK_TONGUE[1], HOOK_X, y1, INNER_BACK + 0.01)).union(xz(HOOK_NUB, y0, y1))
    for x, y in POSTS:
        c = c.union(cyl(x, y, PLATE_TOP_MAX + 0.1, INNER_BACK + 0.01, 4.0))
    for x0, y0, x1, y1 in PADS:    # over the card connector's side edges
        c = c.union(box(x0, y0, PLATE_TOP + J2_H + 0.2, x1, y1, INNER_BACK + 0.01))
    x0, x1, d = STRIP_RIB          # keeps the button strip's top edge from being pushed in
    c = c.union(box(x0, -CLR + 0.15, PLATE_TOP_MAX + 0.5, x1, -CLR + 0.15 + d, INNER_BACK + 0.01))
    # rib that drops into the tray's open card slot and forms its top edge (0.2 mm play each side)
    c = c.union(box(X0 + 0.2, SLOT_Y0 + 0.2, SLOT_Z1, -CLR - 0.2, SLOT_Y1 - 0.2, INNER_BACK + 0.01))
    c = c.cut(box(X0 - 1, SLOT_Y0 - 0.5, SLOT_Z1, X0 + 0.8, SLOT_Y1 + 0.5, SLOT_Z1 + 0.5))   # entry chamfer
    return c


# -- simplified electronics (for the assembly view and the interference check) ---------------------
def part_height(fp):
    for key, h in (("0402", 0.55), ("0603", 0.9), ("0805", 1.25), ("SOT-23", 1.15), ("QFN", 1.0),
                   ("D_SMA", 2.3), ("FNR4012", 1.2), ("MountingHole", 1.5)):
        if key in fp:
            return h
    return 1.0


def electronics():
    parts = {}
    parts["glass"] = rrect(0, 0, GW, GH, 6.0, GLASS_FRONT, GLASS_FRONT + WS["GLASS_T"])
    parts["lcd"] = rrect(*WS["LCD_FRAME"], 1.0, -WS["LCD_T"], 0)
    pcb = rrect(*WS["PCB"], 0.5, 0, BOARD_BACK)
    pcb = pcb.cut(box(PCB_NOTCH[0], 0, -1, PCB_NOTCH[1], PCB_NOTCH[2], 3))
    for x, y in WS["HOLES"]:
        pcb = pcb.cut(cyl(x, y, -1, 3, 2.2))
    parts["waveshare_pcb"] = pcb
    ws = None
    for name, (x0, y0, x1, y1, h) in WS["PARTS"].items():
        if name == "USB-C":      # use the measured position, not the one scaled from the drawing
            x0, x1 = USB_FACE_X, USB_FACE_X + (x1 - x0)
        if name in ("PWR", "RESET", "BOOT"):
            y0, y1 = y0 + SWITCH_DY, y1 + SWITCH_DY
        b = box(x0, y0, BOARD_BACK, x1, y1, BOARD_BACK + h)
        ws = b if ws is None else ws.union(b)
    parts["waveshare_parts"] = ws
    st = None
    for x, y in WS["HOLES"]:
        s = cyl(x, y, BOARD_BACK, PLATE_BOT, WS["STANDOFF_D"]).cut(cyl(x, y, 0, 20, 2.2))
        st = s if st is None else st.union(s)
    parts["standoffs_spacers"] = st
    px, py = PL["J1_PIN1"]
    p = WS["PITCH"]
    parts["j8_socket"] = box(px - p / 2, py - 1.5 * p, BOARD_BACK, px + 15.5 * p, py + p / 2, BOARD_BACK + WS["SOCKET_H"])
    parts["header"] = box(px - p / 2, py - 1.5 * p, BOARD_BACK + WS["SOCKET_H"], px + 15.5 * p, py + p / 2, PLATE_BOT)
    plate = rrect(0, 0, PL["W"], PL["H"], PL["R_LEFT"], PLATE_BOT, PLATE_TOP, r_right=PL["R_RIGHT"])
    x1, y1, x2, y2, r = PL["CAM"]
    plate = plate.cut(rrect(x1, y1, x2, y2, r, PLATE_BOT - 1, PLATE_TOP + 1))
    for x, y in PL["HOLES"]:
        plate = plate.cut(cyl(x, y, PLATE_BOT - 1, PLATE_TOP + 1, 2.2))
    parts["plate"] = plate
    pp = None
    for q in PLATE_PARTS:
        if q["side"] != "F" or q["ref"] == "J2":
            continue
        x0, y0, x1, y1 = q["box"]
        if q["ref"].startswith("H"):     # mounting holes: the cover's screws go through them, no screw heads here
            continue
        b = box(x0, y0, PLATE_TOP, x1, y1, PLATE_TOP + part_height(q["fp"]))
        pp = b if pp is None else pp.union(b)
    parts["plate_parts"] = pp
    parts["camera"] = square(CAM_SIZE, CAM_FRONT - CAM_H, CAM_FRONT)
    pb = None
    for q in PLATE_PARTS:            # plate v1.1: NFC parts on the side facing the Waveshare board
        if q["side"] == "B" and q["ref"] != "J1":
            x0, y0, x1, y1 = q["box"]
            b = box(x0, y0, PLATE_BOT - part_height(q["fp"]), x1, y1, PLATE_BOT)
            pb = b if pb is None else pb.union(b)
    if pb is not None:
        parts["plate_parts_bottom"] = pb
    j2 = [q for q in PLATE_PARTS if q["ref"] == "J2"][0]["box"]
    parts["card_connector"] = box(j2[0] + 0.25, j2[1] + 0.25, PLATE_TOP, j2[2] - 0.25, j2[3] - 0.25, PLATE_TOP + J2_H)
    cy = (j2[1] + j2[3]) / 2
    card_stop = j2[2] - 0.5
    parts["card"] = rrect(card_stop - 85.6, cy - 26.99, card_stop, cy + 26.99, 3.18, CARD_Z0, CARD_Z0 + CARD_T)
    return parts


def vol(a, b):
    """Overlap volume; pairs whose bounding boxes don't touch are skipped (much faster, same result)."""
    p, q = a.val().BoundingBox(), b.val().BoundingBox()
    if p.xmin > q.xmax or q.xmin > p.xmax or p.ymin > q.ymax or q.ymin > p.ymax or p.zmin > q.zmax or q.zmin > p.zmax:
        return 0.0
    i = a.intersect(b)
    return sum(x.Volume() for x in i.solids().vals())


def main():
    """python enclosure.py [check|export]: without an argument both (run them side by side to save time)."""
    todo = sys.argv[1:] or ["check", "export"]
    t, c, k, st = tray(), cover(), camera_cap(), strip()
    btns = [button(x) for _, x in BUTTONS]
    u = btns[0].union(btns[1]).union(btns[2])
    parts = electronics()
    if "check" in todo:
        check(t, c, k, st, u, parts)
    if "export" in todo:
        export(t, c, k, st, u, parts)


def check(t, c, k, st, u, parts):

    # interference check: printed parts vs electronics (the card connector box is a placeholder: the
    # card slides into it, so card vs connector is not checked)
    print("interference check (mm^3):")
    for pname, p in (("tray", t), ("cover", c), ("strip", st), ("btns", u), ("cap", k)):
        for ename, e in parts.items():
            v = vol(p, e)
            flag = "  <-- CLASH" if v > 0.01 else ""
            if v > 0.001 or ename in ("card", "glass", "plate"):
                print("  %-5s x %-18s %8.3f%s" % (pname, ename, v, flag))

    plug = usb_plug()
    lo, hi = camera_cap(4.3), camera_cap(7.3)      # shortest / tallest module
    board = [(q, parts[q]) for q in ("plate", "plate_parts", "plate_parts_bottom", "card_connector", "waveshare_parts", "waveshare_pcb")]
    print("  cap x cover %.3f (crush ribs, expected)" % vol(k, c))
    for n, a, b in [("cap(4.3) x " + q, lo, v) for q, v in board] + [("cap(7.3) x " + q, hi, v) for q, v in board] + \
            [("buttons x strip", u, st), ("strip x tray", st, t), ("strip x cover", st, c), ("buttons x tray", u, t), ("buttons x cover", u, c), ("buttons x cap", u, k), ("cover x tray", c, t)] + \
            [("12x6 mm plug x " + q, plug, v) for q, v in
             [("tray", t)] + [(q, parts[q]) for q in ("glass", "lcd", "waveshare_pcb", "plate")]] + \
            [("NFC parts x " + q, parts["plate_parts_bottom"], parts[q]) for q in ("waveshare_parts", "standoffs_spacers", "j8_socket")]:
        v = vol(a, b)
        print("  %-28s %8.3f%s" % (n, v, "  <-- CLASH" if v > 0.01 else ""))
    # the glass must not stick out, the tray must go over the board from the front, the plate in from the back, and the stack stay in
    board = [(q, parts[q]) for q in ("glass", "lcd", "waveshare_pcb", "waveshare_parts", "standoffs_spacers", "j8_socket", "header")]
    steps = (0.05, 0.5, 1, 2, 4, 6, 8, 10, 12, 14, 16, 18)
    print("  board into the tray from the front: clash %.3f; plate from the back: %.3f" % (
        max(sum(vol(v.translate((0, 0, -dz)), t) for _, v in board) for dz in steps),
        max(sum(vol(parts[q].translate((0, 0, dz)), t) for q in ("plate", "plate_parts", "plate_parts_bottom", "card_connector")) for dz in steps[:9])))
    out = vol(parts["plate"].translate((0, 0, -SHELF_GAP - 0.2)), t)
    assert out > 5.0, "the shelves don't hold the plate"
    print("  front: glass %.2f mm below the tray's front; shelves catch the plate after %.1f mm (%.0f mm^2)" % (
        GLASS_FRONT - t.val().BoundingBox().zmin, SHELF_GAP, out / 0.2))
    # strip with buttons: free path when it slides in from the back (before the plate is on), travel, and play
    before_plate = [parts[q] for q in ("glass", "lcd", "waveshare_pcb", "waveshare_parts", "standoffs_spacers", "j8_socket")] + [t]
    su = st.union(u)
    worst = max(sum(vol(su.translate((0, 0, dz)), v) for v in before_plate) for dz in (18, 14, 10, 8, 6, 5, 4, 3, 2, 1, 0.5, 0))
    print("  strip + buttons: clash while sliding in %.3f" % worst)
    near = box(14.0, -10, -3, 45.0, 9.0, 11.0)     # only what is around the buttons (much faster)
    around = [w for w in (v.intersect(near) for v in list(parts.values()) + [t, c, st, k]) if w.solids().size()]
    for n, x in BUTTONS:
        for reach, _ in BTN_REACHES:
            travel = max(d / 10 for d in range(0, 12) if sum(vol(button(x, d / 10, reach=reach), v) for v in around) < 0.001)
            print("  %-5s %.2f stem: free travel to the switch body %.1f mm (plunger not modelled)" % (n, reach, travel))
        out = [vol(button(x, dy, dz), st) for dy, dz in ((-0.5, 0), (-0.5, BTN_FIT), (-0.5, -BTN_FIT))]
        assert min(out) > 1.0, "button can fall out"
    # screws (the standoffs' own bore is not modelled in the right place, so they are left out)
    seat = INNER_BACK + COVER_T
    solid = [v for q, v in parts.items() if q != "standoffs_spacers"]
    for x, y in TRAY_SCREWS + PLATE_SCREWS:
        inside = (x, y) in PLATE_SCREWS
        sunk = (SINK_D - SCREW_HEAD_D) / 2         # the head ends up this far below the surface, and the tip this much deeper
        shank = cyl(x, y, seat - sunk - SCREW_L, seat - sunk, 2.0).union(
            countersink(x, y, SCREW_HEAD_D).translate((0, 0, -sunk)).intersect(cyl(x, y, 0, seat - sunk, 9)))
        rim = min(x - X0, X1 - x, y - Y0, Y1 - y) - SINK_D / 2
        assert rim > 0.6, "countersink too close to the case's edge"
        thread = (PLATE_BOT if inside else INNER_BACK) - (seat - sunk - SCREW_L)
        edge = min(x - X0, X1 - x, y - Y0, Y1 - y, 99 if inside else -CLR - x)
        print("  M2x%d screw (%.2f, %.2f): %.1f mm thread in the %s; vs electronics %.3f, vs cover %.3f; plastic around it %.2f; head %.2f below the surface, %.2f from the case's edge" % (
            SCREW_L, x, y, thread, "standoff" if inside else "tray", sum(vol(shank, v) for v in solid), vol(shank, c),
            (TUBE_D - SCREW_CLEAR) / 2 if inside else edge - TRAY_HOLE / 2, sunk, rim))
    # hooks: do they hold, and can the cover be tilted in (far end first, turning on the far wall's outer edge)?
    held = vol(c.translate((0, 0, 0.6)), t)
    assert held > 1.0, "the hooks don't hold"
    fixed = [t, st] + [v for q, v in parts.items() if q not in ("glass", "lcd", "camera", "card")]
    for a in (25, 20, 16, 13, 10, 7, 5, 3, 2, 1, 0):
        r = c.rotate((X1, 0, INNER_BACK), (X1, 1, INNER_BACK), a)
        print("  cover tilted %2d deg: clash %.3f, card end %.0f mm up" % (a, sum(vol(r, v) for v in fixed), r.val().BoundingBox().zmax - seat))
    print("  hooks: %.1f mm^3 overlap when the cover is lifted 0.6 mm" % held)
    print("  gaps: posts-plate %.2f (%.2f at 18.6), pads-connector %.2f, tubes-plate %.2f, slot below/above card %.2f/%.2f" % (
        PLATE_TOP_MAX + 0.1 - PLATE_TOP, 0.1, 0.2, TUBE_GAP, CARD_Z0 - SLOT_Z0, SLOT_Z1 - CARD_Z0 - CARD_T))
    print("solids: tray %d, cover %d, strip %d, buttons %d, cap %d" % tuple(x.solids().size() for x in (t, c, st, u, k)))



def export(t, c, k, st, u, parts):
    # buttons: printed standing on the stem's tip; strip: outer face down
    def on_bed(w, a):
        w = w.rotate((0, 0, 0), (1, 0, 0), a)
        q = w.val().BoundingBox()
        return w.translate((-q.xmin, -q.ymin, -q.zmin))
    allb = None
    for row, (reach, dots) in enumerate(BTN_REACHES):
        for col in range(3):
            q = on_bed(button(0.0, reach=reach, dots=dots), 90).translate((12 * col, 12 * row, 0))
            allb = q if allb is None else allb.union(q)
    assert allb.solids().size() == 3 * len(BTN_REACHES)
    fit = t.intersect(box(9.0, Y0 - 1, FRONT, 50.0, 2.5, INNER_BACK + 1))
    for n, w in (("button.step", on_bed(button(0.0), 90)), ("buttons.stl", allb), ("button-strip.step", on_bed(st, -90)),
                 ("button-strip.stl", on_bed(st, -90)), ("button-fit-test.stl", on_bed(fit, 0))):
        cq.exporters.export(w, os.path.join(HERE, "enclosure-" + n), tolerance=0.02, angularTolerance=0.1)
    kz = k.translate((-CAM_X, CAM_Y, -k.val().BoundingBox().zmin))     # flat side down
    cq.exporters.export(kz, os.path.join(HERE, "enclosure-camera-cap.step"))
    cq.exporters.export(kz, os.path.join(HERE, "enclosure-camera-cap.stl"), tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(t, os.path.join(HERE, "enclosure-tray.step"))
    cq.exporters.export(t, os.path.join(HERE, "enclosure-tray.stl"), tolerance=0.02, angularTolerance=0.1)
    cflip = c.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, INNER_BACK + COVER_T))
    cq.exporters.export(cflip, os.path.join(HERE, "enclosure-cover.step"))
    cq.exporters.export(cflip, os.path.join(HERE, "enclosure-cover.stl"), tolerance=0.02, angularTolerance=0.1)

    asm = cq.Assembly(name="seedsigner-touch")
    asm.add(t, name="tray", color=cq.Color(0.15, 0.15, 0.17, 1))
    asm.add(c, name="cover", color=cq.Color(0.25, 0.25, 0.28, 0.6))
    asm.add(st, name="button_strip", color=cq.Color(0.3, 0.3, 0.33, 1))
    asm.add(u, name="buttons", color=cq.Color(0.95, 0.65, 0.1, 1))
    asm.add(k, name="camera_cap", color=cq.Color(0.95, 0.65, 0.1, 1))
    colors = {"glass": (0.05, 0.05, 0.08), "lcd": (0.7, 0.7, 0.72), "waveshare_pcb": (0.1, 0.3, 0.7),
              "plate": (0.1, 0.45, 0.2), "card": (0.95, 0.75, 0.2), "card_connector": (0.2, 0.2, 0.2),
              "j8_socket": (0.1, 0.1, 0.1), "header": (0.1, 0.1, 0.1), "standoffs_spacers": (0.8, 0.65, 0.3)}
    for name, e in parts.items():
        asm.add(e, name=name, color=cq.Color(*colors.get(name, (0.6, 0.6, 0.6)), 1))
    asm.save(os.path.join(HERE, "enclosure-assembly.step"))

    print("outside: %.2f x %.2f x %.2f mm (incl. cover, without the buttons' %.1f mm)" % (X1 - X0, Y1 - Y0, INNER_BACK + COVER_T - FRONT, BTN_OUT))


if __name__ == "__main__":
    main()

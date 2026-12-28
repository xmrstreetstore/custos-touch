"""Simplified 3D model of the Waveshare RP2350-Touch-LCD-3.5, back side up, for a printed stack test:
production/waveshare-board-simplified.stl

Same coordinates as the plate (seen from the back, x right, y down, mm; z up = towards the plate).
From Waveshare's dimension drawing (docs.waveshare.com "Dimensions", without case) unless noted:
  - glass 92.44 x 61 R6, 1.1 mm; glass front to PCB back 7.5 mm; to the standoff ends 11.5 mm;
  - M2 holes 72.00 x 48.50 apart, 10.22 mm from the right glass edge, 6.25 mm from the top;
  - PCB about x 7.5-84.7, y 3.1-57.6 and the LCD metal frame, scaled from the drawing's pixels (+-0.5 mm);
  - standoffs 4 mm (measured), J8 socket 5.5 mm tall (measured), pin 1 at J1_PIN1 (paper fit check);
  - back-side parts (USB-C, BAT, RTC_BKP, SPK, microSD, buttons, FPC connectors): positions scaled
    from the drawing's photo, heights typical for those parts (not measured).
The camera module (camera version) is not on the drawing and is not modelled; the case drawing puts
the OV5640 lens at about x 46.2, y 30.5.
Run in the kicad/kicad:9.0 container (needs pcbnew for the board body)."""
import math
import subprocess
import pcbnew
import build_pcb as B

OUT = "production/waveshare-board-simplified.stl"
TMP = "/tmp/waveshare-board.kicad_pcb"
HOLES = [(10.22, 6.25), (82.22, 6.25), (10.22, 54.75), (82.22, 54.75)]
PCB = (7.5, 3.1, 84.7, 57.6)                 # board edges (drawing pixels, +-0.5 mm)
GLASS_T, LCD_T = 1.1, 4.89                   # 1.1 + 4.89 + 1.51 (board body) = 7.5 mm, as on the drawing
LCD_FRAME = (4.1, 2.0, 88.5, 59.0)           # metal frame behind the glass (estimate)
PARTS = {   # name: (x0, y0, x1, y1, height above the board back)
    "USB-C":   (6.5, 26.0, 14.4, 34.9, 3.2),
    "BAT":     (17.5, 50.2, 25.4, 55.7, 4.3),
    "RTC_BKP": (12.7, 50.2, 17.2, 55.7, 4.3),
    "SPK":     (41.4, 6.3, 49.3, 11.4, 4.3),
    "microSD": (62.8, 3.9, 78.1, 18.6, 1.9),
    "PWR":     (18.6, 3.5, 23.7, 6.3, 2.0),
    "RESET":   (27.1, 3.5, 32.2, 6.3, 2.0),
    "BOOT":    (35.6, 3.5, 40.7, 6.3, 2.0),
    "FPC_LCD": (30.0, 10.9, 37.0, 33.2, 2.5),
    "FPC_CAM": (59.8, 26.8, 66.1, 41.5, 2.5),
}
STANDOFF_H, STANDOFF_D, HOLE_D = 4.0, 3.6, 2.2
SOCKET_H, PITCH, OPEN = 5.5, 2.54, 1.0


def kicad_stl(pcb_file, tmp_stl):
    """Board body from kicad-cli as triangles in plate coordinates (y down)."""
    subprocess.run(["kicad-cli", "pcb", "export", "stl", "--board-only", "-f", "-o", tmp_stl, pcb_file],
                   check=True, stdout=subprocess.DEVNULL)
    tris, cur = [], []
    for line in open(tmp_stl):
        p = line.split()
        if p and p[0] == "vertex":
            cur.append((float(p[1]), -float(p[2]), float(p[3])))   # KiCad STL has y up; use y down like the plate
            if len(cur) == 3:
                tris.append([cur[0], cur[2], cur[1]])   # the y flip mirrors, so reverse winding
                cur = []
    return tris


def board_stl():
    board = pcbnew.BOARD()
    board.GetDesignSettings().SetBoardThickness(B.mm(1.6))
    B.rrect(board, *PCB, 0.5, 0.5, 0.5, 0.5)
    for hx, hy in HOLES:
        fp = B.load_fp("MountingHole:MountingHole_2.2mm_M2")
        fp.SetPosition(B.pt(hx, hy))
        board.Add(fp)
    board.Save(TMP)
    tris = kicad_stl(TMP, "/tmp/wb.stl")
    top = max(v[2] for t in tris for v in t)
    return tris, top


def rprism(x0, y0, x1, y1, r, z0, z1, n=12):
    """Rounded-rectangle prism (convex): fan-triangulated caps + side walls, outward normals."""
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    out = []
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        out += [[(c[0], c[1], z1), (q[0], q[1], z1), (p[0], p[1], z1)],
                [(c[0], c[1], z0), (p[0], p[1], z0), (q[0], q[1], z0)],
                [(p[0], p[1], z0), (p[0], p[1], z1), (q[0], q[1], z1)],
                [(p[0], p[1], z0), (q[0], q[1], z1), (q[0], q[1], z0)]]
    return [[a, c, b] for a, b, c in out]   # pts run counter-clockwise in x/y: flip for outward normals


def box(x0, y0, z0, x1, y1, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    out = []
    for a, b, c, d in faces:
        out += [[v[a], v[b], v[c]], [v[a], v[c], v[d]]]
    return out


def tube(cx, cy, z0, z1, ro, ri, n=48):
    out = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        o0 = (cx + ro * math.cos(a0), cy + ro * math.sin(a0))
        o1 = (cx + ro * math.cos(a1), cy + ro * math.sin(a1))
        i0 = (cx + ri * math.cos(a0), cy + ri * math.sin(a0))
        i1 = (cx + ri * math.cos(a1), cy + ri * math.sin(a1))
        P = lambda p, z: (p[0], p[1], z)
        out += [[P(o0, z0), P(o0, z1), P(o1, z1)], [P(o0, z0), P(o1, z1), P(o1, z0)]]   # outer wall
        out += [[P(i0, z0), P(i1, z1), P(i0, z1)], [P(i0, z0), P(i1, z0), P(i1, z1)]]   # inner wall
        out += [[P(o0, z1), P(i0, z1), P(i1, z1)], [P(o0, z1), P(i1, z1), P(o1, z1)]]   # top ring
        out += [[P(o0, z0), P(i1, z0), P(i0, z0)], [P(o0, z0), P(o1, z0), P(i1, z0)]]   # bottom ring
    return [[a, c, b] for a, b, c in out]   # outward normals


def socket(z0):
    """2x16 socket as a grid of walls leaving a 1.0 mm square opening over every pin."""
    x1p, y_odd = B.J1_PIN1
    y_even = y_odd - PITCH
    xs = [x1p + i * PITCH for i in range(16)]
    X0, X1 = xs[0] - PITCH / 2, xs[-1] + PITCH / 2
    Y0, Y1 = y_even - PITCH / 2, y_odd + PITCH / 2
    z1 = z0 + SOCKET_H
    h = OPEN / 2
    out = []
    ys = [Y0, y_even - h, y_even + h, y_odd - h, y_odd + h, Y1]   # solid, open, solid, open, solid
    for a, b in ((ys[0], ys[1]), (ys[2], ys[3]), (ys[4], ys[5])):
        out += box(X0, a, z0, X1, b, z1)
    for a, b in ((ys[1], ys[2]), (ys[3], ys[4])):                 # the two pin rows: walls between pins
        edges = [X0] + [e for x in xs for e in (x - h, x + h)] + [X1]
        for i in range(0, len(edges), 2):
            out += box(edges[i], a, z0, edges[i + 1], b, z1)
    out += box(xs[0] - 0.4, Y1, z1 - 0.6, xs[0] + 0.4, Y1 + 0.8, z1)   # pin 1 marker nub
    return out


def build():
    """Triangles of the simplified Waveshare board; returns (tris, z of the board's back surface)."""
    tris, top = board_stl()
    for hx, hy in HOLES:
        tris += tube(hx, hy, top, top + STANDOFF_H, STANDOFF_D / 2, HOLE_D / 2)
    tris += socket(top)
    for x0, y0, x1, y1, h in PARTS.values():
        tris += box(x0, y0, top, x1, y1, top + h)
    tris += rprism(*LCD_FRAME, 1.0, -LCD_T, 0)
    tris += rprism(0, 0, 92.44, 61.0, 6.0, -LCD_T - GLASS_T, -LCD_T)
    return tris, top


def write_stl(path, tris, name="model"):
    """Plate coordinates (y down, z towards the viewer) are left-handed: write y as -y (as KiCad's own
    STL export does, so this lines up with fit-check-plate.stl) and reverse the winding to match."""
    tris = [[(a[0], -a[1], a[2]), (c[0], -c[1], c[2]), (b[0], -b[1], b[2])] for a, b, c in tris]
    with open(path, "w") as f:
        f.write("solid %s\n" % name)
        for a, b, c in tris:
            ux, uy, uz = (b[i] - a[i] for i in range(3))
            vx, vy, vz = (c[i] - a[i] for i in range(3))
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
            f.write(" facet normal %g %g %g\n  outer loop\n" % (nx / l, ny / l, nz / l))
            for v in (a, b, c):
                f.write("   vertex %.4f %.4f %.4f\n" % v)
            f.write("  endloop\n endfacet\n")
        f.write("endsolid %s\n" % name)


def main():
    tris, top = build()
    write_stl(OUT, tris, "waveshare")
    print(len(tris), "triangles, glass front z=%.2f, board back z=%.2f" % (-LCD_T - GLASS_T, top))


if __name__ == "__main__":
    main()

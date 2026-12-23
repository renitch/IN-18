"""
IN-18 nixie clock - reverse-engineered drawings generator.

Produces (in ../output):
  IN18_Clock_Dimensions.pdf  - measurement method, dimensioned board drawings, assembly stack
  IN18_Clock_Schematic.pdf   - block diagram, display board, controller/PSU, interconnect, BOM
  IN18_Clock_PCB_1to1.pdf    - 1:1 printable placement / drill templates for both boards

All geometry lives in the DATA section below so values can be corrected after
measuring the real hardware with calipers; re-run the script to regenerate.

Coordinate system for both boards (identical outline, stacked):
  X = along board length, 0 at the ribbon-connector end
  Y = across board width, 0 at the "IC edge" (long edge nearest the ICs / connector)
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.colors import Color, black, white
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PHOTOS = os.path.join(ROOT, "photos")
OUT = os.path.join(ROOT, "output")
ANN = os.path.join(OUT, "annotated")

PAGE = landscape(A3)  # 420 x 297 mm
PW, PH = PAGE[0] / mm, PAGE[1] / mm

GREY = Color(0.45, 0.45, 0.45)
LIGHT = Color(0.85, 0.85, 0.85)
BLUE = Color(0.1, 0.25, 0.65)
RED = Color(0.75, 0.1, 0.1)
GREEN = Color(0.1, 0.5, 0.2)
COPPER = Color(0.80, 0.45, 0.15)
HVCOL = Color(0.8, 0.1, 0.1)

# =============================================================================
# DATA  (all mm)
# =============================================================================
# --- FROZEN CONSTANTS (user decision): board size, IN-18 socket positions,
# --- mounting holes and IN-18 socket pads/footprint. DO NOT CHANGE.
BOARD_L, BOARD_W, BOARD_T = 265.0, 76.0, 1.5
TOL_PART = 3.0            # +/- for component positions
STANDOFF_H = 25.0         # board-to-board spacing (M3 hex standoffs)
CORNER_HOLES = [(5, 5), (BOARD_L - 5, 5), (5, BOARD_W - 5), (BOARD_L - 5, BOARD_W - 5)]
CENTER_HOLE = (132.5, 38.0)
HOLE_D = 3.2

# Tube sockets (HH MM SS pairs): pitch 40 inside pair, 52 between pairs
TUBE_X = [23.0, 63.0, 115.0, 155.0, 207.0, 247.0]
TUBE_Y = 51.0
SOCKET_RING_D = 31.0          # black socket body
SOCKET_FLANGE_SCREW = 17.0    # screw distance from socket centre (2 screws, 34 mm apart)
SOCKET_FLANGE_ANGLE = -22.0   # deg, flange axis vs board X axis (+X end of flange toward Y=0)
# per tube V1..V6 (user decision 2026-12-02, photo 20261126_155320): V1 (tens of hours) flange is level
SOCKET_FLANGE_ANGLES = [0.0] + [SOCKET_FLANGE_ANGLE] * 5
SOCKET_PIN_CIRCLE_D = 21.0    # contact ring - fixed
SOCKET_PINS = 14              # contact positions - fixed
# Pin spacing is NOT 360/14 (user decision 2026-12-02). IN-18 base RSh31 (GOST drawing, tube-tester.com):
# 14 pins, 13 steps of 24 deg 30' (13 x 24.5 = 318.5 deg) and one 41.5 deg gap between pin 14 and pin 1.
# Photos 20261126_155320 / _155535 agree (24.5-24.7 deg, gap 39-41 deg); the gap faces -X (ribbon end).
SOCKET_PIN_STEP = 24.5
SOCKET_PIN_GAP_DIR = 175.75   # deg, gap centre (board frame, from +X, CCW): puts pin 4 (anode, digit side) exactly at -Y (270 deg); photos: 171-177
SOCKET_PIN_GAP_AFTER = 3      # the gap lies between pad 3 and pad 4


def socket_pin_angle(i):
    """angle (deg, board frame, from +X CCW) of socket pad i"""
    gap = 360.0 - (SOCKET_PINS - 1) * SOCKET_PIN_STEP
    first = SOCKET_PIN_GAP_DIR + gap / 2           # pad just after the gap
    return (first + ((i - SOCKET_PIN_GAP_AFTER - 1) % SOCKET_PINS) * SOCKET_PIN_STEP) % 360.0


# --- end of FROZEN CONSTANTS (values below may be adjusted) ---
SEPARATOR_X = [89.0, 181.0]   # neon separator positions (181 observed, 89 optional)

ID1_X = [40.0, 85.0, 134.0, 169.0, 216.0, 250.0]   # K155ID1 (KM155ID1 ceramic) centres
ID1_Y = 29.0
HC595_X = [43.0, 138.0, 218.0]                     # 74HC595 centres (ST, plastic)
HC595_Y = 15.0
ANODE_R = [(x + 12.0, 69.0) for x in TUBE_X]        # vertical anode resistors
IDC_DISP = (17.0, 8.5)                             # 2x5 IDC box header centre
HV_IN_DISP = (181.0, 66.0)                         # 2-wire HV lead entry (flying leads)
CAP_DISP = (232.0, 8.0)                            # CD110 electrolytic (underside)

# Controller board placements (component side faces up, toward display board underside)
CTRL = {
    "idc": (19.0, 7.0),
    "gps": (25.0, 55.0, 30.0, 30.0, 20.0),          # cx, cy, w, h, rot deg
    "dev": (77.0, 37.0, 50.0, 62.0),                # AT91SAM7S dev board cx, cy, w, h
    "usb": (66.0, 70.0),
    "reg": (151.0, 46.0),                           # TO-220 78xx upright
    "buck_ic": (184.0, 49.0),                       # DIP-8 #1 (aux converter)
    "buck_l": (173.0, 48.0),
    "hv_ic": (192.0, 24.0),                         # DIP-8 #2 MC34063 HV boost
    "hv_l": (182.0, 35.0),
    "hv_fet": (168.0, 25.0),                        # TO-220 lying flat
    "hv_q": (173.0, 15.0),                          # TO-92 driver
    "hv_d": (178.0, 12.0),
    "trim": (163.0, 12.0),
    "hv_cap": (176.0, 3.0),                         # big HV electrolytic lying (overhangs)
    "in_cap": (205.0, 72.0),
    "term": (236.0, 73.0),
    "caps_small": [(161.0, 46.0), (166.0, 52.0), (207.0, 53.0)],
}

# =============================================================================
# drawing helpers
# =============================================================================


def P(c, x, y):
    return x * mm, y * mm


def line(c, x1, y1, x2, y2, w=0.25, col=black, dash=None):
    c.setStrokeColor(col)
    c.setLineWidth(w)
    c.setDash(*(dash or []))
    c.line(x1 * mm, y1 * mm, x2 * mm, y2 * mm)
    c.setDash()


def rect(c, x, y, w, h, lw=0.3, col=black, fill=None, dash=None):
    c.setStrokeColor(col)
    c.setLineWidth(lw)
    c.setDash(*(dash or []))
    if fill is not None:
        c.setFillColor(fill)
    c.rect(x * mm, y * mm, w * mm, h * mm, stroke=1, fill=1 if fill is not None else 0)
    c.setDash()
    c.setFillColor(black)


def circle(c, x, y, r, lw=0.3, col=black, fill=None, dash=None):
    c.setStrokeColor(col)
    c.setLineWidth(lw)
    c.setDash(*(dash or []))
    if fill is not None:
        c.setFillColor(fill)
    c.circle(x * mm, y * mm, r * mm, stroke=1, fill=1 if fill is not None else 0)
    c.setDash()
    c.setFillColor(black)


def text(c, x, y, s, size=7, col=black, anchor="l", font="Helvetica", rot=0):
    c.saveState()
    c.setFillColor(col)
    c.setFont(font, size)
    c.translate(x * mm, y * mm)
    if rot:
        c.rotate(rot)
    if anchor == "c":
        c.drawCentredString(0, 0, s)
    elif anchor == "r":
        c.drawRightString(0, 0, s)
    else:
        c.drawString(0, 0, s)
    c.restoreState()


def arrow_head(c, x, y, ang, size=1.6, col=black):
    a1, a2 = ang + math.radians(160), ang - math.radians(160)
    p = c.beginPath()
    p.moveTo(x * mm, y * mm)
    p.lineTo((x + size * math.cos(a1)) * mm, (y + size * math.sin(a1)) * mm)
    p.lineTo((x + size * math.cos(a2)) * mm, (y + size * math.sin(a2)) * mm)
    p.close()
    c.setFillColor(col)
    c.drawPath(p, stroke=0, fill=1)
    c.setFillColor(black)


def dim_h(c, x1, x2, y_ref, y_dim, label, col=BLUE, size=6.5):
    """horizontal dimension between x1 and x2 (page mm), extension lines from y_ref"""
    line(c, x1, y_ref, x1, y_dim + (1.5 if y_dim > y_ref else -1.5), 0.15, col)
    line(c, x2, y_ref, x2, y_dim + (1.5 if y_dim > y_ref else -1.5), 0.15, col)
    line(c, x1, y_dim, x2, y_dim, 0.2, col)
    arrow_head(c, x1, y_dim, math.pi, col=col)
    arrow_head(c, x2, y_dim, 0, col=col)
    text(c, (x1 + x2) / 2, y_dim + 0.8, label, size, col, "c")


def dim_v(c, y1, y2, x_ref, x_dim, label, col=BLUE, size=6.5):
    line(c, x_ref, y1, x_dim + (1.5 if x_dim > x_ref else -1.5), y1, 0.15, col)
    line(c, x_ref, y2, x_dim + (1.5 if x_dim > x_ref else -1.5), y2, 0.15, col)
    line(c, x_dim, y1, x_dim, y2, 0.2, col)
    arrow_head(c, x_dim, y1, -math.pi / 2, col=col)
    arrow_head(c, x_dim, y2, math.pi / 2, col=col)
    text(c, x_dim - 0.8, (y1 + y2) / 2, label, size, col, "c", rot=90)


def title_block(c, title, sheet, note="FIXED: board outline, IN-18 socket positions, mounting holes, socket pads. Other parts reverse-engineered from photos (+/-3 mm)."):
    rect(c, 8, 8, PW - 16, PH - 16, 0.6)
    rect(c, PW - 148, 8, 140, 22, 0.5)
    text(c, PW - 145, 23, title, 10, black, font="Helvetica-Bold")
    text(c, PW - 145, 17, "IN-18 Nixie Clock  |  units: mm  |  " + sheet, 7)
    text(c, PW - 145, 11.5, note, 5.5, GREY)


def rot_pt(x, y, cx, cy, ang):
    a = math.radians(ang)
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


def poly(c, pts, lw=0.3, col=black, fill=None, dash=None):
    c.setStrokeColor(col)
    c.setLineWidth(lw)
    c.setDash(*(dash or []))
    p = c.beginPath()
    p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
    for x, y in pts[1:]:
        p.lineTo(x * mm, y * mm)
    p.close()
    if fill is not None:
        c.setFillColor(fill)
    c.drawPath(p, stroke=1, fill=1 if fill is not None else 0)
    c.setDash()
    c.setFillColor(black)


# --- footprints (board coords -> page via T) --------------------------------


class T:
    """board->page transform"""

    def __init__(self, ox, oy, s=1.0):
        self.ox, self.oy, self.s = ox, oy, s

    def __call__(self, X, Y):
        return self.ox + X * self.s, self.oy + Y * self.s


def fp_dip(c, t, cx, cy, n, label, pads=True, pitch=2.54, row=7.62, body_w=6.4):
    """DIP along X (pin 1 bottom-left), centred at cx,cy"""
    half = n // 2
    L = (half - 1) * pitch
    bl = L + 2.5
    x0, y0 = t(cx - bl / 2, cy - body_w / 2)
    rect(c, x0, y0, bl * t.s, body_w * t.s, 0.3, black, Color(0.92, 0.92, 0.92))
    nx, ny = t(cx - bl / 2, cy)
    circle(c, nx, ny, 0.9 * t.s, 0.25)  # notch
    if pads:
        for i in range(half):
            px = cx - L / 2 + i * pitch
            for py, num in ((cy - row / 2, i + 1), (cy + row / 2, n - i)):
                X, Y = t(px, py)
                circle(c, X, Y, 0.8 * t.s, 0.2, COPPER, Color(0.95, 0.8, 0.6) if num != 1 else COPPER)
                circle(c, X, Y, 0.4 * t.s, 0.1, black, white)
    X, Y = t(cx, cy)
    text(c, X, Y - 1, label, 5.5 * min(1, t.s + 0.3), black, "c")


def fp_socket(c, t, cx, cy, label, pads=True, flange=SOCKET_FLANGE_ANGLE):
    X, Y = t(cx, cy)
    s = t.s
    # flange
    a = flange
    pts = []
    for ang in range(0, 360, 10):
        r = SOCKET_RING_D / 2 + 1.5
        pts.append(rot_pt(cx + r * math.cos(math.radians(ang)), cy + r * math.sin(math.radians(ang)), cx, cy, 0))
    p1 = rot_pt(cx + SOCKET_FLANGE_SCREW, cy, cx, cy, a)
    p2 = rot_pt(cx - SOCKET_FLANGE_SCREW, cy, cx, cy, a)
    for (px, py) in (p1, p2):
        PX, PY = t(px, py)
        circle(c, PX, PY, 4.0 * s, 0.25, GREY, Color(0.9, 0.9, 0.9))
    # connect lobes
    for sign in (1, -1):
        q1 = rot_pt(cx, cy + sign * 9, cx, cy, a)
        q2 = rot_pt(cx + SOCKET_FLANGE_SCREW, cy + sign * 4, cx, cy, a)
        q3 = rot_pt(cx - SOCKET_FLANGE_SCREW, cy + sign * 4, cx, cy, a)
        for q in (q2, q3):
            A, B = t(*q1)
            C, D = t(*q)
            line(c, A, B, C, D, 0.25, GREY)
    circle(c, X, Y, SOCKET_RING_D / 2 * s, 0.4, black, Color(0.8, 0.8, 0.8))
    for (px, py) in (p1, p2):
        PX, PY = t(px, py)
        circle(c, PX, PY, HOLE_D / 2 * s, 0.3, black, white)
        line(c, PX - 2 * s, PY, PX + 2 * s, PY, 0.1)
        line(c, PX, PY - 2 * s, PX, PY + 2 * s, 0.1)
    if pads:
        for i in range(SOCKET_PINS):
            ang = math.radians(socket_pin_angle(i))
            px = cx + SOCKET_PIN_CIRCLE_D / 2 * math.cos(ang)
            py = cy + SOCKET_PIN_CIRCLE_D / 2 * math.sin(ang)
            PX, PY = t(px, py)
            circle(c, PX, PY, 1.0 * s, 0.2, COPPER, Color(0.95, 0.8, 0.6))
            circle(c, PX, PY, 0.5 * s, 0.1, black, white)
    circle(c, X, Y, 4.0 * s, 0.3, black, white)  # centre key/boss hole
    line(c, X - 6 * s, Y, X + 6 * s, Y, 0.1, RED)
    line(c, X, Y - 6 * s, X, Y + 6 * s, 0.1, RED)
    text(c, X, Y + (SOCKET_RING_D / 2 + 2.5) * s, label, 6.5, black, "c", "Helvetica-Bold")


def fp_box(c, t, cx, cy, w, h, label, fill=Color(0.93, 0.93, 0.93), col=black, rot=0, size=5.5, dash=None):
    pts = [rot_pt(cx + dx, cy + dy, cx, cy, rot) for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
    poly(c, [t(*p) for p in pts], 0.3, col, fill, dash)
    X, Y = t(cx, cy)
    for i, ln in enumerate(label.split("\n")):
        text(c, X, Y - 1 + (len(label.split("\n")) / 2 - i - 0.5) * size * 0.42, ln, size, col, "c")


def fp_idc10(c, t, cx, cy, label="J1 IDC-10"):
    fp_box(c, t, cx, cy, 20.3, 8.9, "", Color(0.25, 0.25, 0.25))
    for i in range(5):
        for j in range(2):
            X, Y = t(cx - 5.08 + i * 2.54, cy - 1.27 + j * 2.54)
            circle(c, X, Y, 0.8 * t.s, 0.2, COPPER, Color(0.95, 0.8, 0.6) if (i, j) != (0, 0) else COPPER)
    X, Y = t(cx, cy + 5.5)
    text(c, X, Y, label, 5.5, black, "c")
    X, Y = t(cx - 10.15, cy - 4.45)
    text(c, X - 0.5, Y + 1, "1", 5, RED, "r")


def board_outline(c, t, label, fill=Color(0.96, 0.94, 0.80), center_hole=True):
    x0, y0 = t(0, 0)
    rect(c, x0, y0, BOARD_L * t.s, BOARD_W * t.s, 0.6, black, fill)
    holes = CORNER_HOLES + ([CENTER_HOLE] if center_hole else [])
    for hx, hy in holes:
        X, Y = t(hx, hy)
        circle(c, X, Y, 3.0 * t.s, 0.2, GREY, Color(0.85, 0.85, 0.85))
        circle(c, X, Y, HOLE_D / 2 * t.s, 0.3, black, white)
        line(c, X - 4 * t.s, Y, X + 4 * t.s, Y, 0.1, RED)
        line(c, X, Y - 4 * t.s, X, Y + 4 * t.s, 0.1, RED)
    text(c, x0, y0 + BOARD_W * t.s + 2, label, 9, black, "l", "Helvetica-Bold")


def axes_marker(c, t):
    X, Y = t(0, 0)
    line(c, X, Y, X + 12, Y, 0.4, RED)
    line(c, X, Y, X, Y + 12, 0.4, RED)
    arrow_head(c, X + 12, Y, 0, col=RED)
    arrow_head(c, X, Y + 12, math.pi / 2, col=RED)
    text(c, X + 13, Y - 1, "X", 6, RED)
    text(c, X - 1, Y + 13, "Y", 6, RED, "r")
    text(c, X - 1, Y - 3, "0,0", 5.5, RED, "r")


# =============================================================================
# board drawings
# =============================================================================


def draw_display_board(c, t, pads=True, labels=True):
    board_outline(c, t, "DISPLAY BOARD  (component / tube side up)", center_hole=False)
    fp_idc10(c, t, *IDC_DISP)
    for i, (x, y) in enumerate(ANODE_R):
        fp_box(c, t, x, y, 2.5, 6.5, "", Color(0.85, 0.7, 0.5), rot=0)
        if labels:
            X, Y = t(x + 2, y)
            text(c, X, Y, "R%d" % (i + 1), 4.5, black)
    for i, x in enumerate(TUBE_X):
        fp_socket(c, t, x, TUBE_Y, "V%d IN-18" % (i + 1), pads=pads, flange=SOCKET_FLANGE_ANGLES[i])
    for i, x in enumerate(ID1_X):
        fp_dip(c, t, x, ID1_Y, 16, "U%d K155ID1" % (i + 4), pads=pads, pitch=2.5 if not pads else 2.54)
    for i, x in enumerate(HC595_X):
        fp_dip(c, t, x, HC595_Y, 16, "U%d 74HC595" % (i + 1), pads=pads)
    for j, x in enumerate(SEPARATOR_X):
        X, Y = t(x, TUBE_Y)
        circle(c, X, Y + 6 * t.s, 1.6 * t.s, 0.3, Color(0.9, 0.4, 0.1), Color(1, 0.8, 0.6), dash=None if j else [1, 1])
        circle(c, X, Y - 6 * t.s, 1.6 * t.s, 0.3, Color(0.9, 0.4, 0.1), Color(1, 0.8, 0.6), dash=None if j else [1, 1])
        text(c, X, Y - 11 * t.s, "LA%d" % (j + 1) + (" (opt.)" if j == 0 else ""), 4.8, black, "c")
    fp_box(c, t, HV_IN_DISP[0], HV_IN_DISP[1], 6, 3.5, "J2 HV", Color(1, 0.85, 0.85), HVCOL, size=4.5)
    fp_box(c, t, CAP_DISP[0], CAP_DISP[1], 13, 6.5, "C1 (CD110)", Color(0.3, 0.3, 0.3), black, size=4.5, dash=[1.5, 1])


def draw_controller_board(c, t, pads=True):
    board_outline(c, t, "CONTROLLER / PSU BOARD  (component side up, faces underside of display board)")
    d = CTRL
    fp_idc10(c, t, *d["idc"], label="J1 IDC-10")
    cx, cy, w, h, r = d["gps"]
    fp_box(c, t, cx, cy, w, h, "", Color(0.2, 0.2, 0.2), black, rot=r, size=5)
    X, Y = t(cx, cy)
    text(c, X, Y + 1, "GPS GN-701", 5.5, white, "c")
    text(c, X, Y - 3, "~30 x 30", 5, white, "c")
    cx, cy, w, h = d["dev"]
    fp_box(c, t, cx, cy, w, h, "", Color(0.75, 0.88, 0.78), GREEN)
    X, Y = t(cx, cy)
    text(c, X, Y + 6, "AT91SAM7S64/128/256/512", 5.5, black, "c", "Helvetica-Bold")
    text(c, X, Y + 2, "development board", 5.5, black, "c")
    text(c, X, Y - 2, "~50 x 62  (2 x 1x20 hdr 2.54)", 5, black, "c")
    if pads:
        for side in (-1, 1):
            for i in range(20):
                PX, PY = t(cx + side * (w / 2 - 2.5), cy - 24.13 + i * 2.54)
                c.setFillColor(COPPER)
                c.rect((PX - 0.75) * mm, (PY - 0.75) * mm, 1.5 * mm, 1.5 * mm, stroke=0, fill=1)
                c.setFillColor(black)
    fp_box(c, t, d["usb"][0], d["usb"][1], 12, 11, "USB-B", Color(0.8, 0.8, 0.8), size=5)
    fp_box(c, t, cx + 15, cy + 15, 9, 26, "JTAG\n2x10", Color(0.25, 0.25, 0.25), black, size=4.5)
    # PSU section
    fp_box(c, t, *d["reg"], 10.2, 4.6, "U2 78xx", Color(0.3, 0.3, 0.3), size=4.5)
    X, Y = t(d["reg"][0] - 3.5, d["reg"][1] + 4)
    text(c, X, Y, "TO-220 upright", 4.2)
    fp_dip(c, t, *d["buck_ic"], 8, "U3", pads=pads)
    circle(c, *t(*d["buck_l"]), 5.0 * t.s, 0.3, black, Color(0.35, 0.35, 0.35))
    text(c, *t(d["buck_l"][0], d["buck_l"][1] - 7.5), "L1", 5, black, "c")
    fp_dip(c, t, *d["hv_ic"], 8, "U4 MC34063", pads=pads)
    circle(c, *t(*d["hv_l"]), 5.5 * t.s, 0.3, black, Color(0.35, 0.35, 0.35))
    text(c, *t(d["hv_l"][0] + 7, d["hv_l"][1] + 2), "L2 221", 5, black)
    fp_box(c, t, d["hv_fet"][0], d["hv_fet"][1], 15.5, 10.2, "Q1 FET\n(TO-220 flat)", Color(0.35, 0.35, 0.35), size=4.2)
    circle(c, *t(*d["hv_q"]), 2.4 * t.s, 0.3, black, Color(0.2, 0.2, 0.2))
    text(c, *t(d["hv_q"][0] - 3, d["hv_q"][1] - 1), "Q2", 4.5, black, "r")
    fp_box(c, t, d["hv_d"][0], d["hv_d"][1], 2.7, 6, "", Color(0.2, 0.2, 0.2))
    text(c, *t(d["hv_d"][0] + 2, d["hv_d"][1]), "D2", 4.5)
    fp_box(c, t, *d["trim"], 6.5, 6.5, "RV1", Color(0.5, 0.6, 1.0), size=4.2)
    fp_box(c, t, d["hv_cap"][0], d["hv_cap"][1] + 2, 21, 13, "C_HV (lying)", Color(0.15, 0.15, 0.15), HVCOL, size=4.5, dash=[1.5, 1])
    fp_box(c, t, d["in_cap"][0], d["in_cap"][1] - 3, 20, 10, "C_IN (lying)", Color(0.25, 0.25, 0.25), size=4.5, dash=[1.5, 1])
    fp_box(c, t, d["term"][0], d["term"][1] - 2, 10, 7.5, "J3 DC IN", Color(0.3, 0.7, 0.4), size=4.5)
    for (x, y) in d["caps_small"]:
        circle(c, *t(x, y), 3.2 * t.s, 0.3, black, Color(0.3, 0.3, 0.35))
    fp_box(c, t, 196, 34, 22, 26, "", None, HVCOL, dash=[2, 1.5])
    text(c, *t(185.5, 48.5), "", 4)
    X, Y = t(160, 0.8)
    text(c, X, Y, "HV area (+170 V) - keep 2 mm clearance", 4.5, HVCOL)


# =============================================================================
# annotated photos (measurement evidence)
# =============================================================================


def annotate_photos():
    os.makedirs(ANN, exist_ok=True)
    out = []

    def load(name):
        im = ImageOps.exif_transpose(Image.open(os.path.join(PHOTOS, name)))
        im.thumbnail((1400, 1400))
        return im.convert("RGB")

    try:
        font = ImageFont.truetype("arial.ttf", 26)
        fsm = ImageFont.truetype("arial.ttf", 20)
    except OSError:
        font = fsm = ImageFont.load_default()

    # 1) 155324 : outline + tube centres + IC pin-span reference
    im = load("20261126_155324.jpg")
    d = ImageDraw.Draw(im)
    d.line([(338, 62), (672, 62)], fill=(255, 0, 0), width=4)
    d.line([(372, 1215), (686, 1215)], fill=(255, 0, 0), width=4)
    d.text((690, 40), "board end A (X=0)", fill=(255, 0, 0), font=font)
    d.text((700, 1195), "board end B (X=265)", fill=(255, 0, 0), font=font)
    for y in (165, 335, 545, 735, 960, 1135):
        d.ellipse([(565 - 8, y - 8), (565 + 8, y + 8)], outline=(0, 255, 255), width=4)
    d.text((700, 330), "tube centres:\npair pitch ~40\ngroup pitch ~52", fill=(0, 255, 255), font=font)
    d.rectangle([(440, 395), (478, 475)], outline=(255, 255, 0), width=3)
    d.text((140, 470), "ref: DIP-16\n7 x 2.5 mm\n= 17.5 mm", fill=(255, 255, 0), font=fsm)
    p = os.path.join(ANN, "ann_155324_display_top.jpg")
    im.save(p, quality=88)
    out.append((p, "Photo 155324 - display board, tube side. Red: board ends; cyan: tube centres; yellow: DIP-16 pin-span used as in-plane scale reference."))

    # 2) 155418 : tape lying on the board
    im = load("20261126_155418.jpg")
    d = ImageDraw.Draw(im)
    d.line([(390, 95), (760, 95)], fill=(255, 0, 0), width=4)
    d.line([(450, 1128), (770, 1128)], fill=(255, 0, 0), width=4)
    d.text((660, 60), "edge @ 35.6 cm", fill=(255, 0, 0), font=font)
    d.text((660, 1135), "edge @ 8.6 cm", fill=(255, 0, 0), font=font)
    d.text((40, 600), "tape rests on\nboard: no\nheight parallax\nL = 27.0 cm", fill=(255, 255, 0), font=font)
    p = os.path.join(ANN, "ann_155418_tape_on_board.jpg")
    im.save(p, quality=88)
    out.append((p, "Photo 155418 - tape resting on the board itself (best length reading, ~270 mm)."))

    # 3) 155554 : controller board
    im = load("20261126_155554.jpg")
    d = ImageDraw.Draw(im)
    d.rectangle([(350, 420), (595, 735)], outline=(0, 255, 0), width=4)
    d.text((360, 750), "AT91SAM7S dev board", fill=(0, 255, 0), font=font)
    d.rectangle([(780, 460), (1080, 760)], outline=(255, 60, 60), width=4)
    d.text((800, 770), "PSU: 78xx + 2x DIP-8 (MC34063) + HV boost", fill=(255, 60, 60), font=fsm)
    d.polygon([(140, 430), (270, 380), (325, 500), (190, 560)], outline=(255, 255, 0), width=4)
    d.text((120, 330), "GPS GN-701", fill=(255, 255, 0), font=font)
    d.rectangle([(140, 685), (268, 738)], outline=(0, 200, 255), width=4)
    d.text((120, 760), "IDC-10", fill=(0, 200, 255), font=font)
    p = os.path.join(ANN, "ann_155554_controller.jpg")
    im.save(p, quality=88)
    out.append((p, "Photo 155554 - controller/PSU board, component side."))

    # 4) 155440 : stack side view
    im = load("20261126_155440.jpg")
    d = ImageDraw.Draw(im)
    d.line([(40, 530), (60, 665)], fill=(255, 255, 0), width=5)
    d.text((70, 560), "standoff gap\n~25 mm", fill=(255, 255, 0), font=font)
    p = os.path.join(ANN, "ann_155440_stack.jpg")
    im.save(p, quality=88)
    out.append((p, "Photo 155440 - side view of the stack (display board at bottom with sockets down)."))
    return out


# =============================================================================
# PDF 1 : dimensions
# =============================================================================


def pdf_dimensions(photos):
    c = canvas.Canvas(os.path.join(OUT, "IN18_Clock_Dimensions.pdf"), pagesize=PAGE)
    c.setTitle("IN-18 Clock - Dimensions")

    # ---- sheet 1: method & summary
    title_block(c, "Measurement method & summary", "Sheet 1/5")
    text(c, 15, PH - 20, "IN-18 NIXIE CLOCK - DIMENSIONS RECOVERED FROM PHOTOGRAPHS", 14, black, font="Helvetica-Bold")
    y = PH - 30
    rows = [
        ("Method", ""),
        ("1. Tape-measure readings", "Tape lying ON the board (photo 155418) gives length with negligible parallax: 35.6 - 8.6 = 27.0 cm."),
        ("2. Height-parallax correction", "Where the tape lies on the fabric and the board is raised (~30 mm), apparent size is magnified by D/(D-h)."),
        ("", "Camera distance D ~ 270 mm (26 mm-eq. lens, 4:3, ~360 mm tape across frame) -> factor ~1.12-1.15."),
        ("3. In-plane reference", "Pin span of a KM155ID1 DIP-16 (7 x 2.5 mm = 17.5 mm) measured on the board plane: 4.3 px/mm in 155324."),
        ("4. Keystone / tilt", "Tape-tick spacing varies 42->35 px/cm across frame; local scale used, not frame average."),
        ("5. Ratio check", "Length/width ratio is the same (3.45) in 155324 and 155418, so outline proportions are reliable."),
        ("", ""),
        ("Result", ""),
        ("Board outline (both boards)", "265 x 76 mm FIXED (photo estimates were 260...270 x 74...78), FR4 glass-epoxy, ~1.5 mm, single-sided"),
        ("Mounting", "4 x M3 corner holes 5 mm from edges; controller has extra centre support; hex standoffs ~25 mm"),
        ("Tube sockets", "6 x flanged IN-18 panel sockets, ring dia ~31, 2 x M3 flange screws 34 apart"),
        ("Tube spacing (centres)", "23 / 63 / 115 / 155 / 207 / 247 mm from connector end -> pairs HH MM SS, 40 mm in pair, 52 mm between pairs"),
        ("ICs display board", "6 x KM155ID1 (ceramic, 2.5 mm pitch, in DIP sockets) + 3 x ST 74HC595 (DIP-16)"),
        ("Controller board", "AT91SAM7S64..512 dev board, STOTON GN-701 GPS, 78xx reg, 2 x DIP-8 DC/DC (MC34063-type), HV boost"),
        ("Interconnect", "10-way ribbon (IDC 2x5, 1.27 mm cable) + separate 2-wire HV lead with heat-shrink"),
        ("", ""),
        ("Uncertainty", "FIXED (design constants): board outline, socket positions, mounting holes, socket pads. Other parts +/-3 mm."),
    ]
    for k, v in rows:
        if v == "" and k:
            text(c, 15, y, k, 9.5, BLUE, font="Helvetica-Bold")
        else:
            text(c, 15, y, k, 7.5, black, font="Helvetica-Bold")
            text(c, 75, y, v, 7.5)
        y -= 5.2
    # measurement table
    y -= 2
    text(c, 15, y, "Individual length estimates", 9.5, BLUE, font="Helvetica-Bold")
    y -= 6
    tbl = [
        ("Photo", "Method", "Raw", "Corrected"),
        ("155418", "tape on board", "270 mm", "270 mm"),
        ("155324", "IC pin pitch scale", "1153 px / 4.35 px/mm", "265 mm"),
        ("155324", "tape on fabric + parallax", "300 mm / 1.144", "263 mm"),
        ("155320", "tape on fabric + parallax", "299 mm / 1.15", "260 mm"),
        ("adopted", "", "", "265 mm"),
    ]
    for r in tbl:
        for i, s in enumerate(r):
            text(c, 15 + i * 38, y, s, 7, black, font="Helvetica-Bold" if r[0] in ("Photo", "adopted") else "Helvetica")
        y -= 4.6
    # photos at right
    px, py = 232, PH - 18
    for i, (p, cap) in enumerate(photos[:4]):
        im = Image.open(p)
        w, h = im.size
        bw = 85
        bh = bw * h / w
        if bh > 120:
            bh = 120
            bw = bh * w / h
        col = i % 2
        row = i // 2
        x = px + col * 92
        yy = py - (row + 1) * 128 + (120 - bh)
        c.drawImage(ImageReader(p), x * mm, yy * mm, bw * mm, bh * mm)
        txt = cap
        # wrap caption
        words, ln, lines = txt.split(), "", []
        for wd in words:
            if len(ln + wd) > 60:
                lines.append(ln)
                ln = ""
            ln += wd + " "
        lines.append(ln)
        for j, l in enumerate(lines):
            text(c, x, yy - 3 - j * 2.8, l, 5.2, GREY)
    c.showPage()

    # ---- sheet 2: display board dimensioned (1:1)
    title_block(c, "Display board - dimensions (scale 1:1 on A3)", "Sheet 2/5")
    t = T(60, 150, 1.0)
    draw_display_board(c, t, pads=False)
    axes_marker(c, t)
    x0, y0 = t(0, 0)
    xe, ye = t(BOARD_L, BOARD_W)
    dim_h(c, x0, xe, y0, y0 - 58, "%.0f (fixed)" % BOARD_L)
    dim_v(c, y0, ye, xe, xe + 18, "%.0f (fixed)" % BOARD_W)
    # tube positions chain dims (from X=0)
    for i, x in enumerate(TUBE_X):
        X, _ = t(x, 0)
        dim_h(c, x0, X, ye, ye + 8 + i * 5.5, "%.0f" % x, size=5.5)
    # tube Y
    X, Y = t(TUBE_X[-1], TUBE_Y)
    dim_v(c, y0, Y, xe, xe + 8, "%.0f" % TUBE_Y, size=5.5)
    # IC rows
    for i, x in enumerate(ID1_X):
        X, _ = t(x, 0)
        dim_h(c, x0, X, y0, y0 - 8 - i * 5, "%.0f" % x, col=GREEN, size=5)
    for i, x in enumerate(HC595_X):
        X, _ = t(x, 0)
        dim_h(c, x0, X, y0, y0 - 38 - i * 5, "%.0f" % x, col=Color(0.5, 0.2, 0.6), size=5)
    _, Y1 = t(0, ID1_Y)
    _, Y2 = t(0, HC595_Y)
    dim_v(c, y0, Y1, x0, x0 - 10, "%.0f" % ID1_Y, col=GREEN, size=5.5)
    dim_v(c, y0, Y2, x0, x0 - 18, "%.0f" % HC595_Y, col=Color(0.5, 0.2, 0.6), size=5.5)
    _, Yh = t(0, 5)
    dim_v(c, y0, Yh, x0, x0 - 26, "5", col=RED, size=5.5)
    # pitch annotation
    yy = ye + 45
    for a, b in zip(TUBE_X, TUBE_X[1:]):
        A, _ = t(a, 0)
        B, _ = t(b, 0)
        dim_h(c, A, B, ye + 40, yy, "%.0f" % (b - a), col=RED, size=6)
    text(c, 60, 73, "Legend:  blue = outline, black-red = tube centres (X), green = KM155ID1 centres, purple = 74HC595 centres, red = tube pitch.", 7)
    text(c, 60, 68, "Holes: 4 x dia 3.2 (M3) at 5 mm from edges. Socket flange screws: 2 x M3 per socket, 34 mm apart, flange axis ~-22 deg to X (V1: 0 deg, level).", 7)
    text(c, 60, 63, "Tube grouping HH | MM | SS : neon separator LA2 observed between V4/V5 (X~181); LA1 position (X~89) symmetrical, optional.", 7)
    text(c, 60, 58, "J1 IDC-10 box header at X 7...27, Y 4...13 (ribbon exits over board end X=0). J2 = 2-wire HV lead entry. C1 on underside.", 7)
    text(c, 60, 53, "Component positions +/-%.0f mm (photo estimate). KM155ID1 uses 2.5 mm metric pitch - a 2.54 mm DIP socket fits (0.3 mm over 8 pins)." % TOL_PART, 7)
    c.showPage()

    # ---- sheet 3: controller board dimensioned (1:1)
    title_block(c, "Controller / PSU board - dimensions (1:1 on A3)", "Sheet 3/5")
    t = T(60, 120, 1.0)
    draw_controller_board(c, t, pads=False)
    axes_marker(c, t)
    x0, y0 = t(0, 0)
    xe, ye = t(BOARD_L, BOARD_W)
    dim_h(c, x0, xe, y0, y0 - 40, "%.0f (fixed)" % BOARD_L)
    dim_v(c, y0, ye, xe, xe + 14, "%.0f (fixed)" % BOARD_W)
    d = CTRL
    marks = [("IDC", d["idc"][0]), ("GPS", d["gps"][0]), ("DEV", d["dev"][0]), ("centre hole", CENTER_HOLE[0]),
             ("U2", d["reg"][0]), ("Q1", d["hv_fet"][0]), ("U3", d["buck_ic"][0]), ("U4", d["hv_ic"][0]), ("J3", d["term"][0])]
    for i, (n, x) in enumerate(marks):
        X, _ = t(x, 0)
        dim_h(c, x0, X, ye, ye + 8 + i * 5, "%s %.0f" % (n, x), size=5.2)
    _, Yc = t(0, CENTER_HOLE[1])
    dim_v(c, y0, Yc, x0, x0 - 12, "%.0f" % CENTER_HOLE[1], col=RED, size=5.5)
    text(c, 60, 72, "Holes: 4 corner M3 (match display board) + 1 centre support M3 at (132.5, 38). Additional M3 standoffs carry the GPS module near X 0...40.", 7)
    text(c, 60, 67, "Dev board sits on 2 x 1x20 pin headers (2.54 mm), rows ~45 mm apart; USB-B faces the Y=76 edge; 20-pin JTAG header at its right side.", 7)
    text(c, 60, 62, "PSU block X 150...215: 78xx (TO-220 upright), DIP-8 #1 + L1 (aux converter), DIP-8 #2 MC34063 + L2 (220 uH) + flat TO-220 MOSFET + TO-92 driver + trimmer.", 7)
    text(c, 60, 57, "Large electrolytics are bent over and lie flat (HV output cap overhangs the Y=0 edge, input cap near J3). 2-pin screw terminal J3 at the X=265 end.", 7)
    c.showPage()

    # ---- sheet 4: assembly stack
    title_block(c, "Assembly - stack, side & end views", "Sheet 4/5")
    s = 1.0
    ox, oy = 60, 150
    # side view (looking at Y=0 edge)
    # controller board
    rect(c, ox, oy, BOARD_L * s, BOARD_T * s, 0.4, black, Color(0.9, 0.85, 0.6))
    top_c = oy + BOARD_T
    # parts on controller
    rect(c, ox + 52, top_c + 1, 50, 1.6, 0.3, GREEN, Color(0.75, 0.88, 0.78))  # dev pcb on headers
    rect(c, ox + 52, top_c, 2, 1, 0.2)
    rect(c, ox + 60, top_c + 2.6, 12, 11, 0.3, black, Color(0.8, 0.8, 0.8))  # usb
    rect(c, ox + 10, top_c + 3, 30, 5, 0.3, black, Color(0.2, 0.2, 0.2))  # gps on standoffs
    rect(c, ox + 9, top_c, 20.3, 9, 0.3, black, Color(0.3, 0.3, 0.3))  # idc
    rect(c, ox + 146, top_c, 10.2, 19, 0.3, black, Color(0.3, 0.3, 0.3))  # TO220 upright
    rect(c, ox + 166, top_c, 13, 10, 0.3, black, Color(0.2, 0.2, 0.2))   # HV cap lying
    rect(c, ox + 195, top_c, 20, 10, 0.3, black, Color(0.25, 0.25, 0.25))  # input cap
    rect(c, ox + 231, top_c, 10, 10, 0.3, black, Color(0.3, 0.7, 0.4))  # terminal
    # standoffs
    for x in (5, 132.5, BOARD_L - 5):
        rect(c, ox + x - 2.75, top_c, 5.5, STANDOFF_H, 0.3, black, Color(0.8, 0.8, 0.75))
    # display board
    yb = top_c + STANDOFF_H
    rect(c, ox, yb, BOARD_L, BOARD_T, 0.4, black, Color(0.9, 0.85, 0.6))
    top_d = yb + BOARD_T
    for x in TUBE_X:
        rect(c, ox + x - 15.5, top_d, 31, 16, 0.3, black, Color(0.2, 0.2, 0.2))
        # tube outline (dashed) IN-18: dia 30, ~ 56 high above socket
        rect(c, ox + x - 15, top_d + 16, 30, 56, 0.25, GREY, None, [2, 1.5])
    for x in ID1_X:
        rect(c, ox + x - 11, top_d, 22, 8, 0.3, black, Color(0.45, 0.35, 0.3))
    rect(c, ox + 7, top_d, 20.3, 9, 0.3, black, Color(0.3, 0.3, 0.3))
    # ribbon loop
    c.setStrokeColor(GREY)
    c.setLineWidth(1.2)
    pth = c.beginPath()
    pth.moveTo((ox + 8) * mm, (top_d + 9) * mm)
    pth.curveTo((ox - 12) * mm, (top_d + 12) * mm, (ox - 14) * mm, (top_c + 6) * mm, (ox + 10) * mm, (top_c + 9) * mm)
    c.drawPath(pth)
    text(c, ox - 25, top_c + 20, "10-way", 6, GREY)
    text(c, ox - 25, top_c + 16, "ribbon", 6, GREY)
    # dims
    dim_v(c, oy, top_c, ox + BOARD_L, ox + BOARD_L + 8, "1.5", size=5.5)
    dim_v(c, top_c, yb, ox + BOARD_L, ox + BOARD_L + 16, "%.0f (standoff)" % STANDOFF_H, size=5.5)
    dim_v(c, oy, top_d, ox + BOARD_L, ox + BOARD_L + 26, "%.0f" % (top_d - oy), size=5.5)
    dim_v(c, top_d, top_d + 16, ox + TUBE_X[-1] + 15.5, ox + BOARD_L + 8, "~16 socket", size=5.5)
    dim_v(c, top_d + 16, top_d + 72, ox + TUBE_X[-1] + 15, ox + BOARD_L + 8, "~56 IN-18 (ref.)", size=5.5, col=GREY)
    dim_h(c, ox, ox + BOARD_L, oy, oy - 12, "%.0f" % BOARD_L)
    text(c, ox, oy - 25, "SIDE VIEW (from Y=0 edge). Tubes shown dashed for envelope reference only (IN-18: dia ~30, ~56 above socket) - not in photos.", 7)
    text(c, ox, oy - 30, "Overall stack without tubes ~%.0f mm; with IN-18 fitted ~%.0f mm. Enclosure (wooden box in photos) inner length must exceed 270 mm." % (top_d + 16 - oy, top_d + 72 - oy), 7)
    # end view
    ex, ey = 300, 46
    rect(c, ex, ey, BOARD_W, BOARD_T, 0.4, black, Color(0.9, 0.85, 0.6))
    rect(c, ex, ey + BOARD_T + STANDOFF_H, BOARD_W, BOARD_T, 0.4, black, Color(0.9, 0.85, 0.6))
    for y in (5, BOARD_W - 5):
        rect(c, ex + y - 2.75, ey + BOARD_T, 5.5, STANDOFF_H, 0.3, black, Color(0.8, 0.8, 0.75))
    td = ey + 2 * BOARD_T + STANDOFF_H
    rect(c, ex + TUBE_Y - 15.5, td, 31, 16, 0.3, black, Color(0.2, 0.2, 0.2))
    rect(c, ex + TUBE_Y - 15, td + 16, 30, 56, 0.25, GREY, None, [2, 1.5])
    rect(c, ex + ID1_Y - 4, td, 8, 8, 0.3, black, Color(0.45, 0.35, 0.3))
    rect(c, ex + HC595_Y - 4, td, 8, 5, 0.3, black, Color(0.3, 0.3, 0.3))
    dim_h(c, ex, ex + BOARD_W, ey, ey - 10, "%.0f" % BOARD_W)
    dim_h(c, ex, ex + TUBE_Y, ey + BOARD_T, ey + BOARD_T + STANDOFF_H * 0.6, "%.0f (tube axis)" % TUBE_Y, size=5.5)
    text(c, ex + BOARD_W + 3, ey + 14, "END VIEW", 7, black, font="Helvetica-Bold")
    text(c, ex + BOARD_W + 3, ey + 9, "(from X=265)", 6.5)
    c.showPage()

    # ---- sheet 5: hardware list
    title_block(c, "Mechanical hardware list", "Sheet 5/5")
    text(c, 15, PH - 20, "MECHANICAL PARTS", 13, black, font="Helvetica-Bold")
    rows = [
        ("Qty", "Item", "Spec", "Note"),
        ("2", "PCB", "FR4 1.5 mm, 265 x 76 mm, single-sided 35 um", "display + controller (controller copper side = hatched ground pour)"),
        ("5", "Hex standoff", "M3 F-F, %.0f mm, brass/steel" % STANDOFF_H, "4 corners + 1 centre; measured 23...30 mm from side photos"),
        ("10", "Socket-head screw", "M3 x 6, stainless (Allen)", "board corners (top & bottom)"),
        ("12", "Socket-head screw + nut", "M3 x 8...10, stainless", "2 per IN-18 flange socket"),
        ("6", "IN-18 socket", "flanged panel socket, ~31 mm ring, 2-hole flange 34 mm", "14 contacts on dia 21 circle, 13 x 24.5 deg + 41.5 deg gap (fixed footprint)"),
        ("6", "IN-18 tube", "dia ~30 mm, ~56 mm above socket", ""),
        ("6", "DIP-16 socket", "2.54 mm (fits KM155ID1 2.5 mm pitch)", "KM155ID1 ceramic chips are socketed in the original"),
        ("1+1", "IDC 2x5 box header", "2.54 mm, straight", "one per board"),
        ("2", "IDC 2x5 female", "for 1.27 mm flat cable", ""),
        ("1", "Flat cable", "10-way 1.27 mm, ~90 mm", "loops over X=0 board end"),
        ("1", "2-wire lead", "HV rated, with heat-shrink", "controller -> display (J2)"),
        ("1", "Screw terminal", "2-pole 5.0 mm", "DC input"),
    ]
    y = PH - 32
    for r in rows:
        f = "Helvetica-Bold" if r[0] == "Qty" else "Helvetica"
        for i, xpos in enumerate((15, 30, 70, 175)):
            text(c, xpos, y, r[i], 8, black, font=f)
        y -= 7
    c.showPage()
    c.save()


# =============================================================================
# PDF 2 : schematic
# =============================================================================


def pin(c, x, y, dx, dy, name, num, size=5.5, side="l"):
    """draw a pin stub from box edge (x,y) outward by (dx,dy); label inside box"""
    line(c, x, y, x + dx, y + dy, 0.3)
    if dy == 0:
        # horizontal pin
        if dx < 0:
            text(c, x + 1, y - 0.9, name, size, black, "l")
            text(c, x + dx / 2, y + 0.6, str(num), 4.2, GREY, "c")
        else:
            text(c, x - 1, y - 0.9, name, size, black, "r")
            text(c, x + dx / 2, y + 0.6, str(num), 4.2, GREY, "c")
    else:
        if dy > 0:
            text(c, x, y - 3.2, name, size - 0.5, black, "c")
            text(c, x + 0.6, y + dy / 2, str(num), 4.0, GREY, "l")
        else:
            text(c, x, y + 1.3, name, size - 0.5, black, "c")
            text(c, x + 0.6, y + dy / 2 - 1, str(num), 4.0, GREY, "l")


def netlabel(c, x, y, name, col=BLUE, anchor="l", size=5.2):
    w = len(name) * size * 0.19 + 2
    if anchor == "l":
        poly(c, [(x, y), (x + 1.5, y + 1.6), (x + w, y + 1.6), (x + w, y - 1.6), (x + 1.5, y - 1.6)], 0.25, col, Color(0.93, 0.95, 1))
        text(c, x + 1.8, y - 0.9, name, size, col)
    else:
        poly(c, [(x, y), (x - 1.5, y + 1.6), (x - w, y + 1.6), (x - w, y - 1.6), (x - 1.5, y - 1.6)], 0.25, col, Color(0.93, 0.95, 1))
        text(c, x - 1.8, y - 0.9, name, size, col, "r")


def dot(c, x, y):
    c.setFillColor(black)
    c.circle(x * mm, y * mm, 0.6 * mm, stroke=0, fill=1)


def resistor_v(c, x, y1, y2, label, col=black):
    m = (y1 + y2) / 2
    line(c, x, y1, x, m - 3, 0.3, col)
    line(c, x, m + 3, x, y2, 0.3, col)
    rect(c, x - 1, m - 3, 2, 6, 0.3, col)
    text(c, x + 1.8, m - 0.8, label, 4.8, col)


def resistor_h(c, x1, x2, y, label, col=black):
    m = (x1 + x2) / 2
    line(c, x1, y, m - 3, y, 0.3, col)
    line(c, m + 3, y, x2, y, 0.3, col)
    rect(c, m - 3, y - 1, 6, 2, 0.3, col)
    text(c, m, y + 1.8, label, 4.8, col, "c")


def cap_v(c, x, y1, y2, label, polar=False):
    m = (y1 + y2) / 2
    line(c, x, y1, x, m - 0.8, 0.3)
    line(c, x, m + 0.8, x, y2, 0.3)
    line(c, x - 2.2, m + 0.8, x + 2.2, m + 0.8, 0.5)
    line(c, x - 2.2, m - 0.8, x + 2.2, m - 0.8, 0.5)
    if polar:
        text(c, x - 3.5, m + 1.2, "+", 5)
    text(c, x + 3, m - 0.8, label, 4.8)


def gnd(c, x, y):
    line(c, x, y, x, y - 1.5, 0.3)
    line(c, x - 2, y - 1.5, x + 2, y - 1.5, 0.4)
    line(c, x - 1.2, y - 2.2, x + 1.2, y - 2.2, 0.4)
    line(c, x - 0.5, y - 2.9, x + 0.5, y - 2.9, 0.4)


def diode_h(c, x1, x2, y, label):
    m = (x1 + x2) / 2
    line(c, x1, y, m - 1.5, y, 0.3)
    line(c, m + 1.5, y, x2, y, 0.3)
    poly(c, [(m - 1.5, y + 1.5), (m - 1.5, y - 1.5), (m + 1.5, y)], 0.3, black, black)
    line(c, m + 1.5, y + 1.5, m + 1.5, y - 1.5, 0.4)
    text(c, m, y + 2.2, label, 4.8, black, "c")


def inductor_h(c, x1, x2, y, label):
    m = (x1 + x2) / 2
    line(c, x1, y, m - 6, y, 0.3)
    line(c, m + 6, y, x2, y, 0.3)
    c.setLineWidth(0.3)
    for i in range(4):
        c.arc((m - 6 + i * 3) * mm, (y - 1.5) * mm, (m - 3 + i * 3) * mm, (y + 1.5) * mm, 0, 180)
    text(c, m, y + 2.5, label, 4.8, black, "c")


def ic_box(c, x, y, w, h, ref, val, col=black, ref_inside=False):
    rect(c, x, y, w, h, 0.45, col, Color(1, 1, 0.92))
    if ref_inside:
        text(c, x + w / 2, y + h / 2 + 3, ref, 6.5, col, "c", "Helvetica-Bold")
    else:
        text(c, x + w / 2, y + h + 1.2, ref, 6, col, "c", "Helvetica-Bold")
    text(c, x + w / 2, y + h / 2 - 1, val, 5.5, GREY, "c")


def tube_symbol(c, x, y, w, ref, pins_x):
    """tube body above y; cathode pins at bottom at pins_x; anode at top"""
    h = 26
    c.setStrokeColor(black)
    c.setLineWidth(0.45)
    c.roundRect(x * mm, y * mm, w * mm, h * mm, 6 * mm, stroke=1, fill=0)
    for i, px in enumerate(pins_x):
        line(c, px, y - 3, px, y + 3, 0.3)
        text(c, px, y + 4, str(i), 4.8, black, "c")
    # anode grid
    line(c, x + 4, y + h - 5, x + w - 4, y + h - 5, 0.3, GREY, [1, 0.8])
    line(c, x + w / 2, y + h - 5, x + w / 2, y + h + 3, 0.3)
    text(c, x + w / 2 + 1, y + h - 4, "A", 5)
    text(c, x + w / 2, y + h / 2, ref, 7, black, "c", "Helvetica-Bold")
    text(c, x + w / 2, y + h / 2 - 4, "IN-18", 5.5, GREY, "c")


def pdf_schematic():
    c = canvas.Canvas(os.path.join(OUT, "IN18_Clock_Schematic.pdf"), pagesize=PAGE)
    c.setTitle("IN-18 Clock - Schematic")

    # ---------- sheet 1: block diagram
    title_block(c, "System block diagram & interconnect", "Sheet 1/5")
    text(c, 15, PH - 20, "SYSTEM BLOCK DIAGRAM", 13, black, font="Helvetica-Bold")
    text(c, 15, PH - 26, "Solid = observed in photos.  Dashed = inferred from part types / function (markings unreadable).  Signal assignment on ribbon & MCU pins = proposed.", 7, GREY)

    def block(x, y, w, h, title, lines, col=black, dash=None, fill=Color(0.97, 0.97, 0.97)):
        rect(c, x, y, w, h, 0.5, col, fill, dash)
        text(c, x + 2, y + h - 5, title, 7.5, col, font="Helvetica-Bold")
        for i, l in enumerate(lines):
            text(c, x + 2, y + h - 10 - i * 4, l, 5.8)

    block(20, 175, 70, 50, "J3  DC INPUT", ["2-pole screw terminal", "12 V DC (typ.) wall adapter", "C_IN ~1000 uF bulk (lying)"])
    block(110, 205, 80, 40, "U2  78xx linear reg.", ["TO-220, upright", "-> +5 V logic (595, K155ID1)", "marking unreadable (L7805 likely)"], dash=[2, 1.5])
    block(110, 155, 80, 40, "U3  DIP-8 aux DC/DC + L1", ["MC34063-class (inferred)", "function not determinable:", "pre-regulator / spare"], dash=[2, 1.5])
    block(110, 95, 80, 50, "U4  HV BOOST  (MC34063)", ["DIP-8 + L2 220 uH ('221')", "Q1 MOSFET TO-220 (flat)", "Q2 TO-92 gate driver", "D2 fast diode, RV1 trim", "-> +170 V (adj. 150..190)"], col=HVCOL)
    block(215, 140, 90, 75, "AT91SAM7S64..512 DEV BOARD", ["ARM7TDMI, 18.432 MHz xtal", "USB-B (power/program), JTAG 2x10", "on-board 3.3 V LDO", "2 x 1x20 headers PAx", "", "SPI / GPIO -> shift registers", "USART0 <- GPS NMEA", "PPS -> timer capture"], col=GREEN)
    block(215, 95, 90, 40, "GPS  STOTON GN-701", ["pins: GND VCC TXD RXD PPS EN", "NMEA 9600 Bd, 1 PPS", "patch antenna (faces up/out)"])
    block(330, 120, 75, 110, "DISPLAY BOARD", ["J1 IDC-10 ribbon", "J2 HV 2-wire lead", "", "U1..U3 74HC595 (ST)", "  24-bit static latch", "", "U4..U9 KM155ID1", "  BCD -> 1-of-10 HV", "", "V1..V6 IN-18", "R1..R6 anode res.", "LA1/LA2 neon sep."], col=BLUE)
    # arrows
    def arr(x1, y1, x2, y2, lab="", col=black):
        line(c, x1, y1, x2, y2, 0.5, col)
        ang = math.atan2(y2 - y1, x2 - x1)
        arrow_head(c, x2, y2, ang, 2.2, col)
        if lab:
            text(c, (x1 + x2) / 2, (y1 + y2) / 2 + 1.5, lab, 5.5, col, "c")
    arr(90, 205, 110, 225, "+12V")
    arr(90, 195, 110, 175, "+12V")
    arr(90, 185, 110, 125, "+12V", HVCOL)
    arr(190, 222, 215, 205, "+5V")
    arr(190, 228, 330, 228, "+5V (ribbon)")
    line(c, 190, 100, 205, 100, 0.5, HVCOL)
    line(c, 205, 100, 205, 88, 0.5, HVCOL)
    line(c, 205, 88, 318, 88, 0.5, HVCOL)
    line(c, 318, 88, 318, 130, 0.5, HVCOL)
    arr(318, 130, 330, 130, "", HVCOL)
    text(c, 260, 89.5, "+170 V (J2 2-wire lead)", 5.5, HVCOL, "c")
    arr(305, 190, 330, 190, "SPI", GREEN)
    arr(260, 135, 260, 140, "", GREEN)
    text(c, 262, 136.5, "NMEA / PPS", 5.5, GREEN)
    # ribbon table
    text(c, 20, 80, "J1 RIBBON (IDC 2x5) - proposed pin-out for the reproduction (original not traceable through the flat cable)", 8, BLUE, font="Helvetica-Bold")
    rib = [("1", "+5V"), ("2", "GND"), ("3", "SER (DATA)"), ("4", "GND"), ("5", "SRCLK"), ("6", "GND"), ("7", "RCLK (LATCH)"), ("8", "/OE (PWM dim)"), ("9", "SEP (neon on)"), ("10", "+5V")]
    for i, (n, s) in enumerate(rib):
        text(c, 20 + (i % 5) * 52, 72 - (i // 5) * 6, "%s : %s" % (n, s), 7)
    text(c, 20, 55, "J2 HV LEAD (observed: separate 2-wire, heat-shrunk):  1 = +170 V,  2 = HV GND (tied to GND at controller).", 7)
    text(c, 20, 49, "MCU pins (proposed): PA13 MOSI->SER, PA14 SPCK->SRCLK, PA11 NPCS0->RCLK, PA1 PWM1->/OE, PA2 ->SEP, PA5 RXD0<-GPS TXD, PA6 TXD0->GPS RXD, PA0 TIOA0<-PPS.", 7)
    text(c, 20, 43, "Level note: SAM7S outputs 3.3 V; 74HC595 at 5 V needs VIH >= 3.5 V -> use 74HCT595 (or 3.3 V-tolerant buffer 74AHCT125) in the reproduction.", 7, RED)
    c.showPage()

    # ---------- sheet 2: display board (V1..V6)
    title_block(c, "Display board - drivers & tubes", "Sheet 2/5")
    text(c, 15, PH - 20, "DISPLAY BOARD", 13, black, font="Helvetica-Bold")
    colw = 64
    x0 = 20
    id1_order = [16, 15, 8, 9, 13, 14, 11, 10, 1, 2]   # K155ID1 pins for outputs 0..9
    hv_y = PH - 30
    line(c, 15, hv_y, x0 + 6 * colw, hv_y, 0.6, HVCOL)
    netlabel(c, 15, hv_y, "+170V", HVCOL, "r")
    for n in range(6):
        bx = x0 + n * colw
        # K155ID1
        ix, iy, iw, ih = bx + 6, 140, 48, 22
        ic_box(c, ix, iy, iw, ih, "U%d" % (n + 4), "K155ID1 (74141)", ref_inside=True)
        px = [ix + 4 + k * 4.45 for k in range(10)]
        for k in range(10):
            pin(c, px[k], iy + ih, 0, 4, str(k), id1_order[k])
        # tube
        tube_symbol(c, ix, iy + ih + 12, iw, "V%d" % (n + 1), px)
        for k in range(10):
            line(c, px[k], iy + ih + 4, px[k], iy + ih + 9, 0.3)
        # anode resistor
        ax = ix + iw / 2
        top = iy + ih + 12 + 26 + 3
        resistor_v(c, ax, top, hv_y, "R%d 15k 0.5W" % (n + 1), HVCOL)
        dot(c, ax, hv_y)
        # inputs
        inp = [("A", 3), ("B", 6), ("C", 7), ("D", 4)]
        ipx = [ix + 6 + k * 6 for k in range(4)]
        for k, (nm, num) in enumerate(inp):
            pin(c, ipx[k], iy, 0, -6, nm, num)
        # power
        pin(c, ix + iw - 10, iy, 0, -4, "VCC", 5)
        pin(c, ix + iw - 4, iy, 0, -4, "GND", 12)
        netlabel(c, ix + iw - 10, iy - 4, "+5V", BLUE, "r", 4.5)
        gnd(c, ix + iw - 4, iy - 4)
        # wires down to 595 net labels
        for k in range(4):
            line(c, ipx[k], iy - 6, ipx[k], 112, 0.3)
    # 74HC595 chain
    q_pins = [15, 1, 2, 3, 4, 5, 6, 7]
    for m in range(3):
        bx = x0 + 2 * m * colw
        sx, sy, sw, sh = bx + 6, 80, 2 * colw - 12, 20
        ic_box(c, sx, sy, sw, sh, "U%d" % (m + 1), "74HC595 / 74HCT595  (ST, DIP-16)")
        for k in range(8):
            col_n = 0 if k < 4 else 1
            ix = bx + col_n * colw + 6
            xx = ix + 6 + (k % 4) * 6
            pin(c, xx, sy + sh, 0, 4, "Q%d" % k, q_pins[k])
            line(c, xx, sy + sh + 4, xx, 112, 0.3)
        # left pins: DS SH_CP ST_CP /OE /MR
        left = [("DS", 14), ("SHCP", 11), ("STCP", 12), ("/OE", 13), ("/MR", 10)]
        for k, (nm, num) in enumerate(left):
            yy = sy + sh - 3 - k * 3.6
            pin(c, sx + 18 + k * 13, sy, 0, -6, nm, num)
        pin(c, sx + sw - 18, sy, 0, -6, "Q7'", 9)
        pin(c, sx + sw - 8, sy, 0, -4, "GND", 8)
        gnd(c, sx + sw - 8, sy - 4)
        pin(c, sx + sw - 30, sy, 0, -6, "VCC", 16)
        netlabel(c, sx + sw - 30, sy - 6, "+5V", BLUE, "r", 4.5)
        netlabel(c, sx + 31, sy - 6, "SRCLK", BLUE, "r", 4.5)
        netlabel(c, sx + 44, sy - 6, "RCLK", BLUE, "r", 4.5)
        netlabel(c, sx + 57, sy - 6, "/OE", BLUE, "r", 4.5)
        netlabel(c, sx + 70, sy - 6, "+5V", BLUE, "r", 4.5)
        # DS
        if m == 0:
            netlabel(c, sx + 18, sy - 6, "SER", BLUE, "r", 4.5)
        else:
            netlabel(c, sx + 18, sy - 6, "QH%d" % m, GREEN, "r", 4.5)
        if m < 2:
            netlabel(c, sx + sw - 18, sy - 6, "QH%d" % (m + 1), GREEN, "l", 4.5)
        else:
            text(c, sx + sw - 18, sy - 9, "NC", 4.5, GREY, "c")
    text(c, 20, 56, "Data order: first byte shifted out ends in U3 (V5/V6). U1.Q0..Q3 = V1 BCD (A=LSB), U1.Q4..Q7 = V2, U2 -> V3/V4, U3 -> V5/V6. Static drive, no multiplexing (one K155ID1 per tube observed).", 6.5)
    text(c, 20, 51, "K155ID1 outputs are open-collector, rated ~60 V off-state with internal zener clamp: suitable for direct nixie cathode drive. Anode resistor value not readable: 10...22 k / 0.5 W for ~2 mA at 170 V.", 6.5)
    text(c, 20, 46, "IN-18 physical pin numbers are NOT shown: map cathodes 0..9 and anode per the IN-18 datasheet and your socket.  C1 (CD110 electrolytic, underside): +5V bulk decoupling 100 uF; add 100 nF per IC.", 6.5)
    c.showPage()

    # ---------- sheet 3: display board misc (J1, J2, separators)
    title_block(c, "Display board - connectors & separators", "Sheet 3/5")
    text(c, 15, PH - 20, "DISPLAY BOARD - CONNECTORS, SEPARATOR LAMPS", 13, black, font="Helvetica-Bold")
    # J1
    ic_box(c, 40, 170, 30, 50, "J1", "IDC 2x5")
    rib_names = ["+5V", "GND", "SER", "GND", "SRCLK", "GND", "RCLK", "/OE", "SEP", "+5V"]
    for i, nm in enumerate(rib_names):
        yy = 215 - i * 4.5
        pin(c, 70, yy, 8, 0, "", i + 1)
        if nm == "GND":
            line(c, 78, yy, 84, yy, 0.3)
            text(c, 85, yy - 0.9, "GND", 5)
        else:
            netlabel(c, 78, yy, nm, BLUE, "l", 5)
    cap_v(c, 120, 175, 205, "C1 100uF (CD110)", True)
    netlabel(c, 120, 205, "+5V", BLUE, "l", 5)
    gnd(c, 120, 175)
    # J2
    ic_box(c, 40, 120, 30, 15, "J2", "HV lead")
    pin(c, 70, 131, 8, 0, "", 1)
    netlabel(c, 78, 131, "+170V", HVCOL, "l", 5)
    pin(c, 70, 124, 8, 0, "", 2)
    line(c, 78, 124, 84, 124, 0.3)
    gnd(c, 84, 124)
    # separator neon driver
    sx = 200
    netlabel(c, sx, 225, "+170V", HVCOL, "r", 5)
    line(c, sx, 225, sx + 20, 225, 0.3)
    resistor_v(c, sx + 20, 200, 225, "R7 220k", HVCOL)
    # neon LA2 + LA1 in series? draw parallel with own resistors
    circle(c, sx + 20, 193, 4, 0.4)
    text(c, sx + 26, 192, "LA2 INS-1 (observed V4|V5)", 5.5)
    line(c, sx + 20, 200, sx + 20, 197, 0.3)
    line(c, sx + 20, 189, sx + 20, 180, 0.3)
    resistor_v(c, sx + 80, 200, 225, "R8 220k", HVCOL)
    line(c, sx + 20, 225, sx + 80, 225, 0.3)
    circle(c, sx + 80, 193, 4, 0.4, dash=[1, 1])
    text(c, sx + 86, 192, "LA1 INS-1 (optional V2|V3)", 5.5)
    line(c, sx + 80, 200, sx + 80, 197, 0.3)
    line(c, sx + 80, 189, sx + 80, 180, 0.3)
    line(c, sx + 20, 180, sx + 80, 180, 0.3)
    dot(c, sx + 50, 180)
    line(c, sx + 50, 180, sx + 50, 170, 0.3)
    # MPSA42
    circle(c, sx + 52, 163, 6, 0.4)
    line(c, sx + 50, 170, sx + 50, 167, 0.3)
    line(c, sx + 50, 167, sx + 50, 159, 0.6)
    line(c, sx + 50, 165.5, sx + 54, 168, 0.3)
    line(c, sx + 50, 160.5, sx + 54, 158, 0.3)
    line(c, sx + 54, 158, sx + 54, 150, 0.3)
    gnd(c, sx + 54, 150)
    line(c, sx + 40, 163, sx + 50, 163, 0.3)
    resistor_h(c, sx + 20, sx + 40, 163, "R9 10k")
    netlabel(c, sx + 20, 163, "SEP", BLUE, "r", 5)
    text(c, sx + 60, 163, "Q3 MPSA42 (300 V NPN)", 5.5)
    text(c, sx, 140, "Observed: neon separator wired with flying leads + series resistor in heat-shrink between V4 and V5.", 6.5)
    text(c, sx, 135, "The switching transistor was not visible; MPSA42 low-side switch shown as reproduction proposal.", 6.5)
    c.showPage()

    # ---------- sheet 4: controller & PSU
    title_block(c, "Controller board - MCU, GPS, power, HV boost", "Sheet 4/5")
    text(c, 15, PH - 20, "CONTROLLER / PSU BOARD", 13, black, font="Helvetica-Bold")
    # DC in
    ic_box(c, 20, 215, 18, 14, "J3", "DC IN")
    pin(c, 38, 225, 8, 0, "+", 1)
    pin(c, 38, 219, 8, 0, "-", 2)
    gnd(c, 46, 219)
    line(c, 46, 225, 60, 225, 0.4)
    netlabel(c, 60, 225, "+12V", RED, "l")
    cap_v(c, 52, 207, 225, "C_IN 1000uF/25V", True)
    dot(c, 52, 225)
    gnd(c, 52, 207)
    # 7805
    ic_box(c, 100, 214, 26, 14, "U2", "78xx (7805)", )
    netlabel(c, 90, 222, "+12V", RED, "r")
    pin(c, 100, 222, -10, 0, "IN", 1)
    pin(c, 126, 222, 10, 0, "OUT", 3)
    pin(c, 113, 214, 0, -5, "GND", 2)
    gnd(c, 113, 209)
    netlabel(c, 136, 222, "+5V", BLUE, "l")
    cap_v(c, 94, 206, 222, "100n")
    gnd(c, 94, 206)
    cap_v(c, 140, 206, 222, "220uF", True)
    gnd(c, 140, 206)
    dot(c, 140, 222)
    text(c, 100, 200, "U2 dissipation at 12 V in, ~250 mA: ~1.8 W -> tab needs small heatsink or pre-regulator (U3).", 5.5, GREY)
    # U3 aux
    rect(c, 175, 200, 75, 30, 0.4, GREY, Color(0.97, 0.97, 0.97), [2, 1.5])
    text(c, 178, 224, "U3 + L1  (observed DIP-8 converter, 2nd)", 6.5, GREY, font="Helvetica-Bold")
    text(c, 178, 218, "MC34063-class, inductor, diode, 2 caps.", 5.8, GREY)
    text(c, 178, 213, "Most likely buck pre-regulator 12 V -> ~7.5 V", 5.8, GREY)
    text(c, 178, 208, "feeding U2 to cut its dissipation. Optional in", 5.8, GREY)
    text(c, 178, 203, "reproduction (feed U2 directly from +12V).", 5.8, GREY)

    # HV boost
    bx, by = 30, 95
    ic_box(c, bx + 40, by + 20, 34, 42, "U4", "MC34063A", HVCOL)
    # pins: left side 8 DrvC, 7 Ipk, 6 Vcc, 5 FB ; right side 1 SwC, 2 SwE, 3 Ct, 4 GND
    L = [("DC", 8), ("IPK", 7), ("VCC", 6), ("FB", 5)]
    R = [("SWC", 1), ("SWE", 2), ("CT", 3), ("GND", 4)]
    for k, (nm, num) in enumerate(L):
        pin(c, bx + 40, by + 56 - k * 10, -8, 0, nm, num)
    for k, (nm, num) in enumerate(R):
        pin(c, bx + 74, by + 56 - k * 10, 8, 0, nm, num)
    # Vcc rail
    netlabel(c, bx + 2, by + 80, "+12V", RED, "r")
    line(c, bx + 2, by + 80, bx + 150, by + 80, 0.4)
    line(c, bx + 18, by + 80, bx + 18, by + 56, 0.3)
    dot(c, bx + 18, by + 80)
    line(c, bx + 18, by + 56, bx + 32, by + 56, 0.3)  # DC (pin 8) -> +12V
    netlabel(c, bx + 32, by + 46, "ISNS", BLUE, "r", 5)  # IPK (pin 7)
    line(c, bx + 32, by + 36, bx + 26, by + 36, 0.3)  # VCC
    line(c, bx + 26, by + 36, bx + 26, by + 40, 0.3)
    line(c, bx + 26, by + 40, bx + 10, by + 40, 0.3)
    line(c, bx + 10, by + 40, bx + 10, by + 80, 0.3)
    dot(c, bx + 10, by + 80)
    line(c, bx + 82, by + 56, bx + 90, by + 56, 0.3)  # SWC -> +12
    line(c, bx + 90, by + 56, bx + 90, by + 80, 0.3)
    dot(c, bx + 90, by + 80)
    cap_v(c, bx + 86, by + 10, by + 36, "Ct 1nF")
    line(c, bx + 82, by + 36, bx + 86, by + 36, 0.3)
    gnd(c, bx + 86, by + 10)
    line(c, bx + 82, by + 26, bx + 82, by + 20, 0.3)
    gnd(c, bx + 82, by + 20)
    # SWE -> gate driver
    line(c, bx + 82, by + 46, bx + 104, by + 46, 0.3)
    resistor_v(c, bx + 94, by + 18, by + 46, "1k")
    dot(c, bx + 94, by + 46)
    gnd(c, bx + 94, by + 18)
    diode_h(c, bx + 104, bx + 118, by + 46, "D3 1N4148")
    # PNP Q2
    circle(c, bx + 112, by + 36, 5, 0.35)
    text(c, bx + 104, by + 30, "Q2 PNP (TO-92)", 5)
    text(c, bx + 104, by + 26.5, "BC557/2N3906", 4.6, GREY)
    line(c, bx + 104, by + 46, bx + 104, by + 36, 0.3)
    line(c, bx + 104, by + 36, bx + 110, by + 36, 0.3)
    arrow_head(c, bx + 111.5, by + 39.5, math.radians(225), 1.4)
    line(c, bx + 110, by + 39, bx + 110, by + 33, 0.6)
    line(c, bx + 110, by + 38, bx + 118, by + 46, 0.3)
    line(c, bx + 110, by + 34, bx + 116, by + 28, 0.3)
    gnd(c, bx + 116, by + 28)
    dot(c, bx + 104, by + 46)
    # gate
    line(c, bx + 118, by + 46, bx + 128, by + 46, 0.3)
    dot(c, bx + 118, by + 46)
    # MOSFET
    gx = bx + 128
    line(c, gx, by + 42, gx, by + 50, 0.6)
    line(c, gx + 2, by + 40, gx + 2, by + 52, 0.6)
    line(c, gx + 2, by + 50, gx + 8, by + 50, 0.3)
    line(c, gx + 2, by + 42, gx + 8, by + 42, 0.3)
    line(c, gx + 8, by + 50, gx + 8, by + 62, 0.3)  # drain up
    line(c, gx + 8, by + 42, gx + 8, by + 34, 0.3)  # source down
    text(c, gx + 10, by + 45, "Q1 IRF840 / IRF740", 5, HVCOL)
    text(c, gx + 10, by + 41, "(TO-220 lying flat)", 4.6, GREY)
    resistor_v(c, gx + 8, by + 12, by + 34, "Rs 0.1R (opt.)")
    gnd(c, gx + 8, by + 12)
    # inductor from +12 to drain
    resistor_v(c, bx + 150, by + 66, by + 80, "")
    text(c, bx + 148, by + 72.5, "Rsc 0.33R", 4.8, black, "r")
    dot(c, bx + 150, by + 80)
    dot(c, bx + 150, by + 66)
    line(c, bx + 150, by + 66, bx + 156, by + 66, 0.3)
    line(c, bx + 156, by + 66, bx + 156, by + 72, 0.3)
    netlabel(c, bx + 156, by + 72, "ISNS", BLUE, "l", 5)
    c.saveState()
    inductor_h(c, gx + 8, bx + 150, by + 66, "")
    c.restoreState()
    line(c, gx + 8, by + 62, gx + 8, by + 66, 0.3)
    text(c, gx + 6, by + 69, "L2 220uH ('221', >=1 A)", 5, black, "r")
    # diode to HV
    line(c, gx + 8, by + 62, gx + 30, by + 62, 0.3)
    dot(c, gx + 8, by + 62)
    diode_h(c, gx + 30, gx + 50, by + 62, "D2 UF4007 / BYV26")
    line(c, gx + 50, by + 62, gx + 80, by + 62, 0.5, HVCOL)
    netlabel(c, gx + 80, by + 62, "+170V", HVCOL, "l")
    cap_v(c, gx + 58, by + 30, by + 62, "C_HV 4.7uF/250V", True)
    dot(c, gx + 58, by + 62)
    gnd(c, gx + 58, by + 30)
    cap_v(c, gx + 72, by + 30, by + 62, "100n/400V")
    dot(c, gx + 72, by + 62)
    gnd(c, gx + 72, by + 30)
    # feedback
    fx = gx + 90
    line(c, gx + 80, by + 62, fx, by + 62, 0.3, HVCOL)
    resistor_v(c, fx, by + 30, by + 62, "1.5M (2x750k)", HVCOL)
    dot(c, fx, by + 30)
    resistor_v(c, fx, by + 4, by + 30, "RV1 5k + 8.2k")
    gnd(c, fx, by + 4)
    line(c, fx, by + 30, fx + 20, by + 30, 0.3)
    netlabel(c, fx + 20, by + 30, "FB", BLUE, "l")
    netlabel(c, bx + 32 - 8, by + 26, "FB", BLUE, "r")
    line(c, bx + 32, by + 26, bx + 24, by + 26, 0.3)
    text(c, bx, by - 8, "Vout = 1.25 V x (1 + Rtop/Rbottom) -> 1.5M / (8.2k...13.2k) = 143...230 V, set 170 V with RV1.  fsw ~ 30 kHz (Ct 1 nF).", 6.2)
    text(c, bx, by - 13, "Topology identified from photos: DIP-8 + 220 uH inductor + flat TO-220 + TO-92 + fast diode + blue trimmer + large electrolytic = classic MC34063/MOSFET nixie booster.", 6.2)
    text(c, bx, by - 18, "Component values are standard design values for this topology - original values not readable.", 6.2, RED)

    # MCU + GPS
    mx, my = 300, 140
    ic_box(c, mx, my, 50, 85, "MCU", "AT91SAM7S dev board", GREEN)
    mp = [("PA13 MOSI", "SER"), ("PA14 SPCK", "SRCLK"), ("PA11 NPCS0", "RCLK"), ("PA1 PWM1", "/OE"), ("PA2", "SEP")]
    for k, (pn, net) in enumerate(mp):
        yy = my + 78 - k * 6
        pin(c, mx + 50, yy, 8, 0, pn, "")
        netlabel(c, mx + 58, yy, net, BLUE, "l", 5)
    gp = [("PA5 RXD0", "GPS_TX"), ("PA6 TXD0", "GPS_RX"), ("PA0 TIOA0", "PPS")]
    for k, (pn, net) in enumerate(gp):
        yy = my + 40 - k * 6
        pin(c, mx, yy, -8, 0, pn, "")
        netlabel(c, mx - 8, yy, net, GREEN, "r", 5)
    pin(c, mx + 50, my + 30, 8, 0, "5V/VIN", "")
    netlabel(c, mx + 58, my + 30, "+5V", BLUE, "l", 5)
    pin(c, mx + 50, my + 22, 8, 0, "3V", "")
    netlabel(c, mx + 58, my + 22, "+3V3", BLUE, "l", 5)
    pin(c, mx + 50, my + 10, 8, 0, "GND", "")
    gnd(c, mx + 58, my + 10)
    ic_box(c, mx - 10, my - 50, 50, 32, "GPS", "STOTON GN-701")
    gpins = [("GND", ""), ("VCC", "+3V3"), ("TXD", "GPS_TX"), ("RXD", "GPS_RX"), ("PPS", "PPS"), ("EN", "+3V3")]
    for k, (nm, net) in enumerate(gpins):
        yy = my - 22 - k * 4.6
        pin(c, mx + 40, yy, 8, 0, nm, k + 1)
        if nm == "GND":
            gnd(c, mx + 48, yy)
        else:
            netlabel(c, mx + 48, yy, net, GREEN if net.startswith("GPS") or net == "PPS" else BLUE, "l", 4.8)
    # J1 on controller
    ic_box(c, 245, 35, 20, 40, "J1", "IDC 2x5")
    for i, nm in enumerate(rib_names):
        yy = 71 - i * 3.6
        pin(c, 265, yy, 6, 0, "", i + 1)
        if nm == "GND":
            line(c, 271, yy, 275, yy, 0.3)
            text(c, 276, yy - 0.9, "GND", 4.5)
        else:
            netlabel(c, 271, yy, nm, BLUE, "l", 4.5)
    c.showPage()

    # ---------- sheet 5: BOM
    title_block(c, "Bill of materials", "Sheet 5/5")
    text(c, 15, PH - 20, "BILL OF MATERIALS", 13, black, font="Helvetica-Bold")
    bom = [
        ("Ref", "Qty", "Part", "Package", "Status", "Note"),
        ("V1-V6", "6", "IN-18 nixie tube", "flanged socket", "observed", "sockets observed; tubes removed in photos"),
        ("U4-U9 (disp)", "6", "K155ID1 / KM155ID1 (74141)", "DIP-16 ceramic", "observed", "marked KM155ID1 9004, socketed"),
        ("U1-U3 (disp)", "3", "74HC595 -> use 74HCT595", "DIP-16", "observed (ST)", "marking unreadable; 16-pin ST logic, chain"),
        ("R1-R6", "6", "15k 0.5W", "axial", "observed/val. est.", "anode resistors next to sockets"),
        ("LA1, LA2", "1-2", "INS-1 neon + 220k", "wire", "1 observed", "separator, flying leads"),
        ("Q3", "1", "MPSA42", "TO-92", "proposed", "separator switch"),
        ("C1 (disp)", "1", "100uF 16V (CD110)", "radial", "observed", "underside"),
        ("J1 x2", "2", "IDC 2x5 box header + cable", "2.54", "observed", ""),
        ("MCU", "1", "AT91SAM7S64/128/256/512 dev board", "module ~50x62", "observed", "USB-B, JTAG 2x10, 18.432 MHz"),
        ("GPS", "1", "STOTON GN-701", "module ~30x30", "observed", "GND VCC TXD RXD PPS EN"),
        ("U2", "1", "L7805CV (78xx)", "TO-220", "observed/inferred", "marking unreadable"),
        ("U3 + L1", "1", "MC34063A + inductor + Schottky", "DIP-8", "observed/inferred", "aux converter, optional"),
        ("U4", "1", "MC34063A", "DIP-8", "inferred", "HV boost controller"),
        ("L2", "1", "220 uH >=1 A drum", "radial 10mm", "observed ('221')", ""),
        ("Q1", "1", "IRF840 (500 V)", "TO-220", "observed/inferred", "lying flat"),
        ("Q2", "1", "BC557 / 2N3906", "TO-92", "observed/inferred", "gate turn-off"),
        ("D2", "1", "UF4007 / BYV26C", "DO-41", "observed", "fast recovery"),
        ("D3", "1", "1N4148", "DO-35", "observed", ""),
        ("RV1", "1", "5k trimmer", "3296-style", "observed (blue)", "HV adjust"),
        ("C_HV", "1", "4.7uF 250V 105C", "radial 10x16", "observed", "lying"),
        ("C_IN", "1", "1000uF 25V", "radial", "observed", "lying"),
        ("Rsc", "1", "0.33R 0.5W", "axial", "proposed", "current sense"),
        ("Ct", "1", "1nF", "ceramic", "observed (yellow)", ""),
        ("J3", "1", "2-pole screw terminal 5mm", "", "observed (green)", "DC in"),
        ("J2", "1", "2-wire HV lead", "", "observed", "heat-shrink"),
    ]
    y = PH - 32
    xs = (15, 50, 65, 140, 185, 230)
    for r in bom:
        f = "Helvetica-Bold" if r[0] == "Ref" else "Helvetica"
        for i, xpos in enumerate(xs):
            text(c, xpos, y, r[i], 7, black, font=f)
        y -= 6.5
    c.showPage()
    c.save()


# =============================================================================
# PDF 3 : 1:1 PCB templates
# =============================================================================


def scale_bar(c, x, y):
    rect(c, x, y, 100, 3, 0.4)
    for i in range(11):
        line(c, x + i * 10, y, x + i * 10, y + (5 if i % 5 == 0 else 4), 0.3)
    text(c, x, y + 6, "0", 6)
    text(c, x + 100, y + 6, "100 mm", 6, black, "c")
    text(c, x, y - 4, "Print at 100 % / 'actual size'. Check this bar = 100.0 mm before using as a drilling template.", 6, RED)


def drill_table(c, x, y, rows):
    text(c, x, y, "DRILL TABLE", 8, black, font="Helvetica-Bold")
    y -= 5
    for r in rows:
        text(c, x, y, r, 6.5)
        y -= 4.2


def pdf_pcb():
    c = canvas.Canvas(os.path.join(OUT, "IN18_Clock_PCB_1to1.pdf"), pagesize=PAGE)
    c.setTitle("IN-18 Clock - PCB 1:1")

    # display - top
    title_block(c, "Display board - component side, 1:1", "Sheet 1/4")
    t = T(70, 150, 1.0)
    draw_display_board(c, t, pads=True)
    axes_marker(c, t)
    scale_bar(c, 70, 120)
    drill_table(c, 70, 105, [
        "dia 3.2   x 4   corner mounting (M3), 5 mm from edges",
        "dia 3.2   x 12  socket flange screws (2 per socket, 34 mm apart, axis ~-22 deg; V1 level)",
        "dia 1.0   x %d  socket contacts (%d per socket on dia %.0f circle, fixed)" % (6 * SOCKET_PINS, SOCKET_PINS, SOCKET_PIN_CIRCLE_D),
        "dia 8.0   x 6   socket centre boss / key clearance (fixed)",
        "dia 0.8   x 144 DIP-16 (9 x 16)",
        "dia 1.0   x 10  IDC-10 header",
        "dia 0.8   x 12  anode resistors; + separator lamp / HV lead pads",
    ])
    text(c, 250, 105, "Pads are drawn on the true 2.54 mm grid. Original board was hand-routed single-sided", 6.5)
    text(c, 250, 100, "with many wire links (photos 155535/155554), so copper tracks are not reproduced:", 6.5)
    text(c, 250, 95, "use this placement + the schematic netlist to route a new board (KiCad / EasyEDA).", 6.5)
    text(c, 250, 88, "Keep >= 2 mm between +170 V nets and logic; HV feeds anode resistors along Y = 65...72.", 6.5, HVCOL)
    c.showPage()

    # display - bottom (mirrored drill view)
    title_block(c, "Display board - solder side view (mirrored), 1:1", "Sheet 2/4")
    c.saveState()
    c.translate((70 + BOARD_L) * mm, 0)
    c.scale(-1, 1)
    t = T(0, 150, 1.0)
    board_outline(c, t, "", Color(0.95, 0.85, 0.7), center_hole=False)
    for n, x in enumerate(TUBE_X):
        for i in range(SOCKET_PINS):
            ang = math.radians(socket_pin_angle(i))
            X, Y = t(x + SOCKET_PIN_CIRCLE_D / 2 * math.cos(ang), TUBE_Y + SOCKET_PIN_CIRCLE_D / 2 * math.sin(ang))
            circle(c, X, Y, 1.1, 0.2, COPPER, COPPER)
            circle(c, X, Y, 0.5, 0.1, black, white)
        for sgn in (1, -1):
            px, py = rot_pt(x + sgn * SOCKET_FLANGE_SCREW, TUBE_Y, x, TUBE_Y, SOCKET_FLANGE_ANGLES[n])
            X, Y = t(px, py)
            circle(c, X, Y, HOLE_D / 2, 0.3, black, white)
        X, Y = t(x, TUBE_Y)
        circle(c, X, Y, 4.0, 0.3, black, white)
    for xs, n in ((ID1_X, ID1_Y), (HC595_X, HC595_Y)):
        for x in xs:
            for i in range(8):
                for py in (n - 3.81, n + 3.81):
                    X, Y = t(x - 8.89 + i * 2.54, py)
                    circle(c, X, Y, 0.8, 0.2, COPPER, COPPER)
                    circle(c, X, Y, 0.4, 0.1, black, white)
    for i in range(5):
        for j in range(2):
            X, Y = t(IDC_DISP[0] - 5.08 + i * 2.54, IDC_DISP[1] - 1.27 + j * 2.54)
            circle(c, X, Y, 0.8, 0.2, COPPER, COPPER)
    c.restoreState()
    text(c, 70, 150 + BOARD_W + 3, "DISPLAY BOARD - SOLDER SIDE (seen from below, mirrored: X=0 at right)", 9, black, font="Helvetica-Bold")
    scale_bar(c, 70, 120)
    text(c, 70, 100, "Use this sheet glued to the copper side as drilling / toner-transfer alignment template.", 6.5)
    c.showPage()

    # controller - top
    title_block(c, "Controller / PSU board - component side, 1:1", "Sheet 3/4")
    t = T(70, 150, 1.0)
    draw_controller_board(c, t, pads=True)
    axes_marker(c, t)
    scale_bar(c, 70, 120)
    drill_table(c, 70, 105, [
        "dia 3.2   x 5   M3: 4 corners + centre (132.5, 38)",
        "dia 3.2   x 3   M3 GPS-module standoffs (near X 0...40, position from photo +/-3)",
        "dia 1.0   x 40  dev-board headers 2 x 1x20 (2.54)",
        "dia 0.8   x 16  2 x DIP-8",
        "dia 1.0   x 10  IDC-10 header",
        "dia 1.3   x 2   screw terminal J3",
        "dia 1.0         TO-220 x 2, inductors, electrolytics, trimmer: per part",
    ])
    text(c, 250, 105, "Original controller copper side: hatched (cross-hatch) ground pour with", 6.5)
    text(c, 250, 100, "isolated tracks under the PSU and around the dev-board headers (photos 155434/155439).", 6.5)
    text(c, 250, 95, "Reproduce with a hatched or solid GND pour on the bottom layer.", 6.5)
    c.showPage()

    # netlist sheet
    title_block(c, "Netlist for routing", "Sheet 4/4")
    text(c, 15, PH - 20, "NETLIST (display board)", 12, black, font="Helvetica-Bold")
    id1_order = [16, 15, 8, 9, 13, 14, 11, 10, 1, 2]
    lines_ = []
    lines_.append("+5V   : J1.1, J1.10, U1..U3 pin16, U1..U3 pin10 (/MR), U4..U9 pin5, C1+")
    lines_.append("GND   : J1.2, J1.4, J1.6, J2.2, U1..U3 pin8, U4..U9 pin12, C1-, Q3.E")
    lines_.append("SER   : J1.3 -> U1.14        SRCLK : J1.5 -> U1..U3 pin11        RCLK : J1.7 -> U1..U3 pin12")
    lines_.append("/OE   : J1.8 -> U1..U3 pin13 (10k pull-up to +5V recommended)     SEP : J1.9 -> R9 -> Q3.B")
    lines_.append("QH1   : U1.9 -> U2.14          QH2 : U2.9 -> U3.14")
    lines_.append("+170V : J2.1 -> R1..R6 (one end), R7, R8")
    q = [15, 1, 2, 3, 4, 5, 6, 7]
    for n in range(6):
        u = 1 + n // 2
        base = 0 if n % 2 == 0 else 4
        lines_.append("V%d BCD: U%d.%d->U%d.3(A)  U%d.%d->U%d.6(B)  U%d.%d->U%d.7(C)  U%d.%d->U%d.4(D)   anode: R%d -> V%d.A" % (
            n + 1, u, q[base], n + 4, u, q[base + 1], n + 4, u, q[base + 2], n + 4, u, q[base + 3], n + 4, n + 1, n + 1))
        lines_.append("        cathodes: " + "  ".join("K%d<-U%d.%d" % (k, n + 4, id1_order[k]) for k in range(10)))
    lines_.append("LA2   : R7 -> LA2 -> Q3.C       LA1 (opt.): R8 -> LA1 -> Q3.C")
    y = PH - 30
    for l in lines_:
        text(c, 15, y, l, 7, black, font="Courier")
        y -= 5.2
    y -= 5
    text(c, 15, y, "NETLIST (controller board)", 12, black, font="Helvetica-Bold")
    y -= 8
    cl = [
        "+12V  : J3.1, C_IN+, U2.1 (or U3 output if pre-regulator fitted), Rsc, U4.6, U4.1, L2",
        "+5V   : U2.3, dev-board 5V/VIN, J1.1, J1.10",
        "+3V3  : dev-board 3V pin -> GPS VCC, GPS EN",
        "GND   : J3.2, all grounds, J1.2/4/6, J2.2, GPS GND",
        "SER/SRCLK/RCLK//OE/SEP : PA13/PA14/PA11/PA1/PA2 -> J1.3/5/7/8/9",
        "GPS   : GPS.TXD -> PA5 (RXD0), GPS.RXD <- PA6 (TXD0), GPS.PPS -> PA0 (TIOA0)",
        "HV    : U4.7 <- Rsc <- +12V; U4.8 -> +12V; U4.2 -> D3 -> Q1.G, U4.2 -> 1k -> GND, Q2(PNP) B=U4.2 E=Q1.G C=GND",
        "        U4.3 -> Ct -> GND; U4.4 GND; L2: +12V -> Q1.D; Q1.S -> GND; D2: Q1.D -> +170V; C_HV, 100n/400V on +170V",
        "        U4.5 <- divider 1.5M (from +170V) / (8.2k + RV1 5k) to GND;  +170V -> J2.1",
    ]
    for l in cl:
        text(c, 15, y, l, 7, black, font="Courier")
        y -= 5.2
    c.showPage()
    c.save()


def main():
    os.makedirs(OUT, exist_ok=True)
    photos = annotate_photos()
    pdf_dimensions(photos)
    pdf_schematic()
    pdf_pcb()
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".pdf"):
            print(f, os.path.getsize(os.path.join(OUT, f)))


if __name__ == "__main__":
    main()

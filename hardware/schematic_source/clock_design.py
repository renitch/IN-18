"""
Single-board IN-18 clock, THROUGH-HOLE ONLY (axial / DIP, plus TO-92 / TO-220 / SIP where no
axial or DIP part exists): ESP32-C3 SuperMini + DS3231 Raspberry-Pi RTC module + GN-701 GPS,
3x 74HC(T)595 -> 6x K155ID1 -> 6x IN-18, NE555 HV boost from 12 V (hardware regulated by a
TL431, ESP only enables it and measures it), WS2812D-F5 under each tube.

This module holds the DESIGN DATA (placement, footprints, netlist). The frozen board outline,
socket positions and mounting holes are imported from generate_drawings.py. Socket pad
POSITIONS are frozen too; only the pad copper shape is reduced here (user decision).

Board coordinates: top (component) view, X along the board (0 = left end), Y across
(0 = bottom long edge). Copper is on the BOTTOM side only; every part is on the top side
except the WS2812D-F5 LEDs, which go into the socket centre hole from the copper side
and have their leads bent onto lap pads.

Routing topology (why the parts are where they are):
  * the 595 serial chain is ESP -> U3 -> U2 -> U1 with the ESP right of U3: with a single
    copper layer the SER/CLK band along the bottom edge is then crossing-free;
  * every tube's LED + K155ID1 get +5V/GND through the socket centre (ring interior) and the
    channel between the cathode fans; +5V also runs over each tube between the anode resistor
    and the HV bus (the "over-tube passage"), GND threads through the ring interiors;
  * the HV (boost, coil, rectifier) sits between tubes 2 and 3, the HV bus runs along the top edge.
"""
import math
import os
from collections import OrderedDict

# design variant (env CLOCK_VARIANT): "full" = every cathode wired (date display possible);
# "time" = time-only clock HH:MM:SS: hour tens 0-2, minute tens 0-5, second tens 0-5 (user decision)
VARIANT = os.environ.get("CLOCK_VARIANT", "full")
USED_DIGITS = {1: "012", 3: "012345", 5: "012345"} if VARIANT == "time" else {}
DECOUPLED_TUBES = (1, 3, 5)

# design set (env CLOCK_SET): "" = the KiCadPro / default design; "pro2" = KiCadPro2 attempt. A set reads its
# overrides from tools/_set_<name>.json (ESP GPIOs, 595 bit map, part positions, extra preroutes) and keeps its own
# fan map and placement cache, so the other versions are not touched.
SET = os.environ.get("CLOCK_SET", "")
_HERE = os.path.dirname(os.path.abspath(__file__))
OVR = {}
if SET:
    import json as _json0
    _of = os.environ.get("CLOCK_SET_FILE") or os.path.join(_HERE, "_set_%s.json" % SET)
    if os.path.exists(_of):
        OVR = _json0.load(open(_of))     # one 100n per tube pair (user decision: C52/C54/C56 removed)

from generate_drawings import (BOARD_L, BOARD_W, CORNER_HOLES, CENTER_HOLE, HOLE_D, TUBE_X, TUBE_Y,
                               SOCKET_FLANGE_SCREW, SOCKET_FLANGE_ANGLE, SOCKET_FLANGE_ANGLES, SOCKET_PIN_CIRCLE_D, SOCKET_PINS,
                               socket_pin_angle,
                               SOCKET_RING_D)

# =============================================================================
# design parameters (may be adjusted; frozen geometry is imported above)
# =============================================================================
ROT = 4                      # tube pin 1 sits on pad ROT (first pad counter-clockwise after the 41.5 deg gap)
# IN-18 pins 1..14 (tube-tester.com, RSh31 base). Bottom view: numbered clockwise from the gap, so seen from the
# component side (board frame, pads CCW with rising index) they run counter-clockwise: pin k on pad (k - 1 + ROT) mod 14.
# Fixed 2026-12-02: the old list (judge2005 order) ran the other way round, i.e. it was mirrored.
# "A" = anode pin 4, "A2" = 2nd anode pin 12 (left open), "NC"/"NC2" = getter pins 1 / 8.
IN18_ORDER = ["NC", "4", "5", "A", "6", "7", "3", "NC2", "8", "2", "1", "A2", "0", "9"]
SOCKET_PAD_W, SOCKET_PAD_L, SOCKET_DRILL = 1.6, 2.4, 1.0   # oval, long axis radial (positions frozen)
SUPERMINI_ROW = 15.24        # SuperMini header row spacing - VERIFY with calipers
COIL_PITCH = 13.2            # Bourns 2312-V-RC lead spacing - VERIFY with the datasheet
LED_R = 6.4                  # WS2812D-F5 bent-lead pad radius inside the socket ring
SCREW_KEEP_R = 3.5           # copper keep-out radius around the M3 board / GPS screws (head + washer)
FLANGE_KEEP_R = 3.2          # socket flange screws (M3 nut, no washer)
LED_HOLE_KEEP_R = 4.3        # centre hole r=4.0 + 0.3

ID1_Y = 31.0
ID1_X = [23.0, 56.0, 120.0, 151.0, 212.0, 233.0]
HC595_Y = 11.0
HC595_X = [(ID1_X[0] + ID1_X[1]) / 2, (ID1_X[2] + ID1_X[3]) / 2, 215.0]   # U3 right of J2 (see MOVABLE)
# design-set overrides of the driver / 595 columns (pro3: every part except the IN-18 sockets may move)
ID1_X = list(OVR.get("id1_x", ID1_X))
HC595_X = list(OVR.get("hc595_x", HC595_X))
ID1_DY = list(OVR.get("id1_dy", [0.0] * 6))     # per-driver y offset from ID1_Y (pro8: U16 hand-placed at y 30.8)
RA_Y = 69.28                 # anode resistors stand across the top 'highway' (pads 64.2 / 74.36)
HV_BUS_Y = 74.36

# GPS module (GN-701, outline estimated from the photos) - sits flat on the component side
GPS_C, GPS_W, GPS_H = (181.0, 22.0), 30.0, 30.0   # on 12 mm M3 standoffs above the PSU
GPS_C = tuple(OVR.get("gps_c", GPS_C))
# one M3 clamp hole at the middle of each side (user decision): the screw washers clamp the module edges
GPS_HOLES = [(GPS_C[0] - 16.5, GPS_C[1]), (GPS_C[0] + 16.5, GPS_C[1]), (GPS_C[0], GPS_C[1] - 16.5), (GPS_C[0], GPS_C[1] + 16.5)]

# per tube: which LED lead goes where. 'n' = data enters left (DIN 135 deg), 'm' = mirrored
LED_ORIENT = ["m"] * 6       # single chain 6 -> 1: data enters on the right (R port), leaves left
LED_ORIENT = list(OVR.get("led_orient", LED_ORIENT))

# =============================================================================
# footprint primitives
# =============================================================================


class Pad:
    __slots__ = ("num", "x", "y", "shape", "w", "h", "ang", "drill", "net", "ref", "smd")

    def __init__(self, num, x, y, shape, w, h, ang=0.0, drill=0.0, smd=False):
        self.num, self.x, self.y, self.shape, self.w, self.h = num, x, y, shape, w, h
        self.ang, self.drill, self.smd = ang, drill, smd
        self.net, self.ref = None, None


class Comp:
    def __init__(self, ref, value, fp, x, y, rot=0.0, side="top", pads=(), body=None,
                 desc="", status="new", elevated=False, part=""):
        self.ref, self.value, self.fp, self.x, self.y, self.rot, self.side = ref, value, fp, x, y, rot, side
        self.desc, self.status, self.elevated, self.part = desc, status, elevated, part
        self.lpads = list(pads)          # local pads
        self.body = body                 # ('rect', w, h[, ox, oy]) / ('circle', r[, ox, oy]) / ('poly', pts) local
        self.pads = []
        self._place()

    def xf(self, lx, ly):
        if self.side == "bot":
            lx = -lx
        a = math.radians(self.rot)
        return (self.x + lx * math.cos(a) - ly * math.sin(a), self.y + lx * math.sin(a) + ly * math.cos(a))

    def _place(self):
        self.pads = []
        for p in self.lpads:
            x, y = self.xf(p.x, p.y)
            ang = p.ang + self.rot if self.side == "top" else -p.ang + self.rot
            q = Pad(p.num, x, y, p.shape, p.w, p.h, ang, p.drill, p.smd)
            q.ref = self.ref
            self.pads.append(q)

    def pad(self, num):
        for p in self.pads:
            if str(p.num) == str(num):
                return p
        raise KeyError("%s.%s" % (self.ref, num))

    def body_world(self):
        if self.body is None:
            return None
        k = self.body[0]
        if k == "rect":
            w, h = self.body[1], self.body[2]
            ox, oy = (self.body[3], self.body[4]) if len(self.body) > 3 else (0, 0)
            pts = [(ox - w / 2, oy - h / 2), (ox + w / 2, oy - h / 2), (ox + w / 2, oy + h / 2), (ox - w / 2, oy + h / 2)]
            return ("poly", [self.xf(*p) for p in pts])
        if k == "circle":
            ox, oy = (self.body[2], self.body[3]) if len(self.body) > 2 else (0, 0)
            return ("circle", self.xf(ox, oy), self.body[1])
        return ("poly", [self.xf(*p) for p in self.body[1]])


def fp_dip(n, pitch=2.54, row=7.62, pw=1.2, ph=2.2, drill=0.7):
    # 1.2 mm wide pads leave a 1.34 mm gap: two 0.20 mm tracks pass between pins (PCB24 0.2/0.2 rules)
    half = n // 2
    L = (half - 1) * pitch
    pads = []
    for i in range(half):
        pads.append(Pad(i + 1, -L / 2 + i * pitch, -row / 2, "oval", pw, ph, 0, drill))
        pads.append(Pad(n - i, -L / 2 + i * pitch, row / 2, "oval", pw, ph, 0, drill))
    return pads, ("rect", L + 2.6, row - 1.6)


def fp_inline(n, pitch=2.54, d=1.8, drill=1.0, shape="circle", w=None, h=None):
    L = (n - 1) * pitch
    return [Pad(i + 1, -L / 2 + i * pitch, 0, shape, w or d, h or d, 0, drill) for i in range(n)]


def fp_axial(span, d=1.8, drill=0.8):
    return [Pad(1, -span / 2, 0, "circle", d, d, 0, drill), Pad(2, span / 2, 0, "circle", d, d, 0, drill)]


def fp_to92():
    return fp_inline(3, 2.54, 1.5, 0.8)       # PCB24 drill step 0.1 mm


def fp_to220():
    return fp_inline(3, 2.54, None, 1.1, "oval", 1.5, 2.5)


# =============================================================================
# components
# =============================================================================
COMPS = OrderedDict()


def add(ref, value, fp, x, y, rot=0.0, side="top", pads=(), body=None, desc="", status="new", elevated=False, part=""):
    c = Comp(ref, value, fp, x, y, rot, side, pads, body, desc=desc, status=status, elevated=elevated, part=part)
    COMPS[ref] = c
    return c


def axial(ref, value, x, y, span=7.62, rot=0.0, d=1.8, drill=0.8, body_l=None, body_d=2.5, desc="", part="", fp=None):
    """generic axial part (resistor, diode, axial capacitor, fuse); rot 90 = vertical"""
    bl = body_l if body_l is not None else min(span - 2.6, 6.3)
    return add(ref, value, fp or ("AXIAL_%.2f" % span), x, y, rot, pads=fp_axial(span, d, drill),
               body=("rect", bl, body_d), desc=desc, part=part)


def to92(ref, value, x, y, rot=0.0, desc="", part="", flat=-1):
    """TO-92 standing; flat side towards local -y (flat=-1) or +y"""
    return add(ref, value, "TO92", x, y, rot, pads=fp_to92(), body=("rect", 4.8, 3.8, 0, 0.6 * -flat * -1), desc=desc, part=part)


def socket_pads():
    pads = []
    for i in range(SOCKET_PINS):
        th = math.radians(socket_pin_angle(i))      # 13 x 24.6 deg + one 40.2 deg gap (see generate_drawings)
        pads.append(Pad("P%d" % i, SOCKET_PIN_CIRCLE_D / 2 * math.cos(th), SOCKET_PIN_CIRCLE_D / 2 * math.sin(th),
                        "oval", SOCKET_PAD_W, SOCKET_PAD_L, math.degrees(th) - 90.0, SOCKET_DRILL))
    return pads


def pad_angle(i):
    return socket_pin_angle(i)


def pad_function(i):
    """tube pin function on socket pad i"""
    return IN18_ORDER[(i - ROT) % SOCKET_PINS]


LED_ANG = {"n": {"DIN": 135, "DOUT": 45, "VDD": 225, "GND": 315},
           "m": {"DIN": 45, "DOUT": 135, "VDD": 315, "GND": 225}}


def led_pads(orient):
    pads = []
    for k, a in LED_ANG[orient].items():
        r = math.radians(a)
        pads.append(Pad(k, LED_R * math.cos(r), LED_R * math.sin(r), "oval", 1.5, 2.0, a - 90, smd=True))
    return pads


def screw_points(cx, cy, n=None):
    """flange screws of the socket at (cx, cy); n = tube index 0..5 (default: nearest tube)"""
    if n is None:
        n = min(range(len(TUBE_X)), key=lambda k: abs(TUBE_X[k] - cx))
    a = math.radians(SOCKET_FLANGE_ANGLES[n])
    return [(cx + s * SOCKET_FLANGE_SCREW * math.cos(a), cy + s * SOCKET_FLANGE_SCREW * math.sin(a)) for s in (1, -1)]


def hairpin(ref, value, x, y, rot=90.0, desc="", part="", body_d=2.5):
    """axial part standing upright (2.54 mm lead spacing); rot 90 = pads along Y, pad 1 at the bottom.
    The body stands on pad 1."""
    return add(ref, value, "AXIAL_STANDING", x, y, rot, pads=fp_axial(2.54, 1.6, 0.8),
               body=("circle", body_d / 2, -1.27, 0), desc=desc, part=part)


TALL = set()              # parts too tall to sit under a raised module (ESP / GPS / RTC)
MOVABLE = OrderedDict()   # ref -> (target x, y, rot): positioned by legalize() after the netlist is built

# ---- tubes, LEDs, anode resistors, drivers --------------------------------------------------
for n, tx in enumerate(TUBE_X, 1):
    o = LED_ORIENT[n - 1]
    add("V%d" % n, "IN-18 + socket", "IN18_SOCKET", tx, TUBE_Y, pads=socket_pads(), body=("circle", SOCKET_RING_D / 2),
        desc="IN-18 nixie tube in panel socket (frozen positions, pads reduced to 1.6 x 2.4 oval)", status="observed")
    add("LED%d" % n, "WS2812D-F5", "LED_BENT", tx, TUBE_Y, side="bot", pads=led_pads(o),
        body=("circle", 2.6), desc="5 mm addressable RGB LED, through the socket centre hole from the copper side, "
                                   "leads bent onto lap pads")
    add("RA%d" % n, "10k 0.6W", "AXIAL_10.16", tx, RA_Y, 90, pads=fp_axial(10.16, 1.6, 0.8), body=("rect", 6.3, 2.5, 0.7, 0),
        desc="anode resistor across the top channel, body pushed up out of the socket outline (start value; set the tube current with the HV module trimmer)",
        part="Vishay MBB0207 10k 0.6 W")
    p, b = fp_dip(16)
    add("U%d" % (10 + n), "K155ID1", "DIP16", ID1_X[n - 1], ID1_Y + ID1_DY[n - 1], pads=p, body=b,
        desc="BCD->decimal nixie driver (KM155ID1 ceramic: 2.5 mm pitch, fits 2.54)", status="observed")
    if n in DECOUPLED_TUBES:
        axial("C%d" % (50 + n), "100n", tx - 10.0, 65.2, 5.08, body_l=3.0, body_d=2.0,
              desc="WS2812 + K155ID1 decoupling for tubes %d and %d (axial MLCC X7R)" % (n, n + 1))

for k, mx in enumerate(HC595_X, 1):
    p, b = fp_dip(16)
    add("U%d" % k, "74HCT595", "DIP16", mx, HC595_Y, rot=180, pads=p, body=b, desc="shift register (HCT: 3.3 V input levels)")
    hairpin("C%d" % (30 + k), "100n", mx - 11.6, HC595_Y, desc="74HCT595 + K155ID1 decoupling (axial MLCC, standing)")
    MOVABLE["C%d" % (30 + k)] = (mx - 11.6, HC595_Y, 90)
# U3 sits between D1 and U15 (user decision); the RTC module took its old spot
MOVABLE["U3"] = (215.0, 11.0, 180)      # right of J2 (user decision)
MOVABLE["C33"] = (226.6, 11.0, 90)      # right end of U3, before the RTC header

# ---- ESP32-C3 SuperMini, USB-C towards the right board edge -----------------------------------
ESP_X, ESP_Y = 252.0, 14.0      # moved down/left, away from U16 (was 258.3, 17.0)
# SuperMini pinout (espboards.dev diagram, component side, USB-C up): left column 5 6 7 8 9 10 20 21, right column
# 5V GND 3V3 4 3 2 1 0, both from the USB end. Local frame: index i runs along +y away from the USB end (body extends
# 4.2 mm beyond i = 0), so seen from the component side the 5V column is at local -x and the GPIO5 column at +x.
# Fixed 2026-12-03: the columns were swapped (mirrored footprint: 5V would have met GPIO5) in every set before pro10.
_esp_l = ["5", "6", "7", "8", "9", "10", "20", "21"]          # GPIO5 column, local +x
_esp_r = ["5V", "GND", "3V3", "4", "3", "2", "1", "0"]       # power column, local -x
_ep = []
for i, nm in enumerate(_esp_l):
    _ep.append(Pad("G" + nm, SUPERMINI_ROW / 2, i * 2.54, "oval", 1.6, 2.0, -90, 1.0))
for i, nm in enumerate(_esp_r):
    _ep.append(Pad(nm if not nm.isdigit() else "G" + nm, -SUPERMINI_ROW / 2, i * 2.54, "oval", 1.6, 2.0, -90, 1.0))
add("U4", "ESP32-C3 SuperMini", "SUPERMINI", ESP_X, ESP_Y, rot=90, pads=_ep, body=("rect", 18.0, 22.52, 0, 22.52 / 2 - 4.2),
    desc="ESP32-C3 SuperMini on 2x 1x8 female headers (8.5 mm; standing parts sit under it)", elevated=True)
KX = [ESP_X - 2.54 * (7 - k) for k in range(8)]      # SuperMini pin columns, left to right
# standing parts between the two header rows
hairpin("D3", "1N5819", KX[7], ESP_Y + 3.43, desc="Schottky +5V -> SuperMini 5V (blocks USB back-feed), standing")

# ---- RTC: Raspberry-Pi DS3231 module on a 1x5 header; module body hangs over U3 ---------------
add("J3", "DS3231 Pi RTC module", "HDR1x5", 230.5, 11.0, rot=90, pads=fp_inline(5), body=("rect", 13.0, 2.6),
    desc="1x5 long-pin header from the component side; the Raspberry-Pi DS3231 module plugs onto the pins from the copper side "
         "(Pi pins 1,3,5,7,9 = 3V3 SDA SCL GPIO4 GND) - VERIFY")
add("RTC1", "DS3231 module body", "MODULE_OUTLINE", 238.5, 11.0, side="bot", body=("rect", 15.0, 14.0), elevated=True,
    desc="outline of the plugged-in RTC module, mounted on the COPPER side, body towards the ESP (right of J3)")

# ---- GPS header, LED level shifter (above the ESP) ---------------------------------------------
add("J2", "GPS wires", "HDR1x3", 200.5, 10.0, rot=90, pads=fp_inline(3), body=("rect", 7.8, 2.6),
    desc="1x3 2.54 header next to the GN-701, wires GND VCC TXD (GPS RXD not used)", status="observed")
MOVABLE["J2"] = (200.5, 10.0, 90)       # low, between the GPS module and U3
to92("Q3", "2N7000", 250.5, 32.6, desc="WS2812 data level shifter (inverting; idle low)")
hairpin("R7", "2k2", 256.5, 32.6, rot=270, desc="LED data pull-up to +5V")  # rot 270: frees LDA0 (was jumper W14 in KiCadPro)
hairpin("R9", "10k", 245.0, 32.6, desc="Q3 gate pull-up (keeps the LED data line defined at reset)")

# ---- GPS module (elevated) and its 4 clamp holes ------------------------------------------------
add("GPS1", "GN-701 GPS module", "GPS_30x30", GPS_C[0], GPS_C[1], body=("rect", GPS_W, GPS_H), elevated=True,
    desc="GPS module on 4x M3x12 standoffs above the PSU; the screw washers clamp the middle of each side", status="observed")

# ---- PSU (under the GPS, between tubes 4 and 5) --------------------------------------------------
add("J1", "12V in", "TERM_2_5.08", 171.0, 4.6, pads=fp_inline(2, 5.08, 2.6, 1.3), body=("rect", 10.2, 7.5, 0, -1.5),
    desc="2-pin 5.08 screw terminal, wires leave over the bottom edge")
axial("F1", "T1A", 168.46, 13.0, 10.16, rot=90, body_l=7.0, body_d=2.6, desc="axial fuse 1 A slow, standing across the bottom band",
      part="Littelfuse 0263001 (axial pico)")
axial("D1", "1N5822", 185.0, 20.5, 12.7, d=2.4, drill=1.3, body_l=9.5, body_d=5.3, desc="reverse-polarity Schottky 3 A")
axial("D2", "P6KE15A", 191.0, 25.0, 10.16, d=2.0, drill=1.0, body_l=7.6, body_d=3.6, desc="TVS on +12V: keeps spikes below the HV module 16 V limit (with F1)", part="Littelfuse P6KE15A")
axial("C1", "100u 35V", 177.0, 30.5, 17.78, d=2.0, drill=1.0, body_l=12.0, body_d=8.0, desc="input bulk, axial electrolytic 105 C")
add("U7", "R-78E5.0-1.0", "SIP3", 194.0, 31.0, pads=fp_inline(3, 2.54, 1.8, 1.0), body=("rect", 11.6, 10.6, 0, 6.8),
    desc="5 V 1 A switching regulator, in 7..28 V, LYING FLAT on the board (leads bent 90 deg)", part="RECOM R-78E5.0-1.0")
axial("C3", "10u", 196.0, 15.0, 7.62, body_l=3.8, body_d=2.5, desc="regulator output (axial MLCC 10u/16V)")
for r in ("D1", "D2", "C1", "U7", "C3"):
    MOVABLE[r] = (COMPS[r].x, COMPS[r].y, COMPS[r].rot)
TALL |= {"C1", "U7", "J1", "D1"}

# ---- HV: ready-made MAX1771 boost module (kosmodrom MAX1771-MODUL, 39 x 29 x 12 mm, 9..16 V in, 150..220 V out) ----
# Module lies flat (components up) on one M3 standoff through its corner hole; its two JST-XH sockets are joined
# with the supplied XH-XH cables to J4 (input) and J5 (HV output) on this board. SHDN is tied low = always on;
# the module regulates HV on its own (no ESP monitor).
HVM_W, HVM_H = 39.0, 29.0
HVM_C = (89.0, 22.0)                                    # module centre; connector edge towards +y (the HV bus)
HVM_C = tuple(OVR.get("hvm_c", HVM_C))
HVM_HOLE = (HVM_C[0] - HVM_W / 2 + 2.8, HVM_C[1] - HVM_H / 2 + 3.9)   # VERIFY on the real module (from photo)
add("HVM1", "MAX1771 HV module", "HV_MODULE_39x29", HVM_C[0], HVM_C[1], body=("rect", HVM_W, HVM_H),
    desc="12 V -> 150..220 V boost module (HV ADJ trimmer on the module), ~25 mA at 170 V; M3 standoff ~6 mm in the "
         "corner hole; XH cables to J4/J5", part="kosmodrom MAX1771-MODUL (AliExpress 'MAX1771 nixie boost 12V 150-220V')")
TALL.add("HVM1")
add("J4", "HV module in", "XH3", 91.0, 40.5, pads=fp_inline(3, 2.5, 1.7, 1.0), body=("rect", 9.9, 5.75, 0, 1.2),
    desc="JST XH 3-pin 2.5 mm (B3B-XH-A): SHDN, GND, +12V (same order as the module INPUT socket)", part="JST B3B-XH-A")
add("J5", "HV module out", "XH2", 82.0, 58.5, pads=fp_inline(2, 2.5, 1.5, 0.9), body=("rect", 7.4, 5.75, 0, -1.2),
    desc="JST XH 2-pin 2.5 mm (B2B-XH-A): HV, GND (module OUTPUT socket); 2.5 mm pin gap is fine for 220 V (keep clean / coat)",
    part="JST B2B-XH-A")
TALL |= {"J4", "J5"}
# series resistors in CLK / SER towards U1: other tracks cross the bottom band between their pads
axial("RC1", "100", 88.0, 2.0, 10.16, body_l=3.6, body_d=2.0, desc="CLK series to U1 (damping; tracks cross between its pads)")
axial("RS1", "100", 88.0, 4.6, 10.16, body_l=3.6, body_d=2.0, desc="SER series to U1 (damping; tracks cross between its pads)")

# =============================================================================
# netlist
# =============================================================================
NETS = OrderedDict()       # net -> list of (ref, pin)


def conn(net, *pins):
    NETS.setdefault(net, [])
    for rp in pins:
        ref, pin = rp.split(".", 1)
        NETS[net].append((ref, pin))


# which of the two anode pins (4 = "A", 12 = "A2", both anode in the datasheet) is wired; the other stays open.
# pro8: pin 12, which faces the anode resistors in the top channel (pin 4 faces the drivers and is boxed in by the fan)
ANODE_PIN = OVR.get("anode_pin", "A")
ANODE_PAD0 = [i for i in range(SOCKET_PINS) if pad_function(i) == ANODE_PIN][0]
# ID1 pin of each output digit
ID1_OUT = {"0": 16, "1": 15, "2": 8, "3": 9, "4": 13, "5": 14, "6": 11, "7": 10, "8": 1, "9": 2}
ID1_PIN_OUT = {v: k for k, v in ID1_OUT.items()}
# planar fan: socket pads from the outermost-left to the outermost-right track, and the K155ID1 pins
# in the same planar order (1 and 2 leave around the left end, 8 around the right end)
# cathode pads counter-clockwise, starting just after the anode pad (the fan is cut at the anode)
FAN_PADS = [(ANODE_PAD0 + k) % SOCKET_PINS for k in range(1, SOCKET_PINS) if pad_function((ANODE_PAD0 + k) % SOCKET_PINS).isdigit()]
FAN_PINS = [1, 2, 16, 15, 14, 13, 11, 10, 9, 8]

CATHODE_MAP = {}     # tube n -> {tube digit: K155ID1 output digit}
ANODE_PAD = ANODE_PAD0
# per-tube rotation / reversal of the pad->pin order (keeps the fan planar when the K155ID1 sits beside the tube);
# chosen by tools/fan_search.py, stored in tools/_fan_map.json  {tube: [shift, reverse]}
_FAN_FILE = os.environ.get("FAN_MAP_FILE", os.path.join(_HERE, "_fan_map%s.json" % ("_" + SET if SET else "")))
FAN_VARIANT = {}
if os.path.exists(_FAN_FILE):
    import json as _json
    FAN_VARIANT = {int(k): v for k, v in _json.load(open(_FAN_FILE)).items()}


def fan_pins(n):
    shift, rev = FAN_VARIANT.get(n, (0, False))
    pins = FAN_PINS[::-1] if rev else list(FAN_PINS)
    return pins[shift:] + pins[:shift]


for n in range(1, 7):
    mp = {}
    for pi, pin in zip(FAN_PADS, fan_pins(n)):
        f = pad_function(pi)
        assert f.isdigit(), (pi, f)
        if n not in USED_DIGITS or f in USED_DIGITS[n]:
            conn("K%d_%s" % (n, f), "V%d.P%d" % (n, pi), "U%d.%d" % (10 + n, pin))
        mp[f] = ID1_PIN_OUT[pin]
    CATHODE_MAP[n] = mp
    conn("ANODE%d" % n, "V%d.P%d" % (n, ANODE_PAD), "RA%d.1" % n)
    conn("HV", "RA%d.2" % n)

# 595 (rot 180): top row L->R = pins 8..1 (GND Q7..Q1), bottom row L->R = 9..16 (Q7' MR SRCLK RCLK OE SER Q0 VCC)
Q_PIN = {"Q0": 15, "Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "Q5": 5, "Q6": 6, "Q7": 7}
BIT_MAP = {}      # 595 index -> {Qx: (tube, input)}
for k in range(1, 4):
    L, R = 2 * k - 1, 2 * k
    bm = {"Q7": (L, "A"), "Q6": (L, "D"), "Q5": (L, "B"), "Q4": (L, "C"),
          "Q3": (R, "A"), "Q2": (R, "D"), "Q1": (R, "B"), "Q0": (R, "C")}
    bm = {q: tuple(v) for q, v in OVR.get("bit_map", {}).get(str(k), bm).items()}
    BIT_MAP[k] = bm
    for q, (tube, inp) in bm.items():
        pin = {"A": 3, "B": 6, "C": 7, "D": 4}[inp]
        conn("D%d%s" % (tube, inp), "U%d.%d" % (k, Q_PIN[q]), "U%d.%d" % (10 + tube, pin))
    conn("GND", "U%d.8" % k, "U%d.13" % k, "C%d.2" % (30 + k))
    conn("+5V", "U%d.16" % k, "U%d.10" % k, "C%d.1" % (30 + k))
# ESP GPIO per signal (a set may swap them; LSA stays on the GPIO2 strap with its R9 pull-up)
ESP_PIN = {"SER0": "G21", "CLK": "G20", "LSA": "G2", "GPS_TX": "G4", "SDA": "G8", "SCL": "G9"}
ESP_PIN.update(OVR.get("esp_pins", {}))
# serial chain ESP -> U3 -> U2 -> U1 (each Q7' leaves at the chip's left end)
ESP_LEFT = bool(OVR.get("esp_left"))
if ESP_LEFT:
    # ESP at the LEFT end (set option): the chain order stays U3 -> U2 -> U1 (same firmware bit map); SER0 runs the
    # whole bottom band below the CLK bus to U3, so the band stays crossing-free. RS1 / RC1 (x 88) sit in SER0 and in
    # the CLK branch to U2 / U3.
    conn("SER0", "U4." + ESP_PIN["SER0"], "RS1.1")
    conn("SER0B", "RS1.2", "U3.14")
    conn("SER1", "U3.9", "U2.14")
    conn("SER2", "U2.9", "U1.14")
    conn("CLK", "U4." + ESP_PIN["CLK"], "U1.11", "U1.12", "RC1.1")
    conn("CLKB", "RC1.2", "U2.11", "U2.12", "U3.11", "U3.12")
else:
    conn("SER0", "U4." + ESP_PIN["SER0"], "U3.14")
    conn("SER1", "U3.9", "U2.14")
    conn("SER2", "U2.9", "RS1.2")
    conn("SER2B", "RS1.1", "U1.14")
    conn("CLK", "U4." + ESP_PIN["CLK"], "U3.11", "U3.12", "U2.11", "U2.12", "RC1.2")
    conn("CLKB", "RC1.1", "U1.11", "U1.12")
CHAIN = [3, 2, 1]          # first chip in the chain first

for n in range(1, 7):
    cg = ("C%d.2" % (50 + n),) if n in DECOUPLED_TUBES else ()
    cv = ("C%d.1" % (50 + n),) if n in DECOUPLED_TUBES else ()
    conn("GND", "U%d.12" % (10 + n), "LED%d.GND" % n, *cg)
    conn("+5V", "U%d.5" % (10 + n), "LED%d.VDD" % n, *cv)

# one LED chain: GPIO2 -> Q3 -> tube 6 -> 5 -> 4 -> 3 -> 2 -> 1
CHAINS = {"A": [int(t) for t in OVR.get("led_chain", [6, 5, 4, 3, 2, 1])]}
_lc = CHAINS["A"]
conn("LDA0", "Q3.3", "R7.1", "LED%d.DIN" % _lc[0])
for i in range(5):
    conn("LDA%d" % (i + 1), "LED%d.DOUT" % _lc[i], "LED%d.DIN" % _lc[i + 1])
conn("+5V", "R7.2")
conn("LSA", "U4." + ESP_PIN["LSA"], "Q3.2", "R9.1")
conn("GND", "Q3.1")

# ESP power / misc
conn("GND", "U4.GND")
conn("5V_ESP", "U4.5V", "D3.2")
conn("+5V", "D3.1")
conn("3V3", "U4.3V3", "J2.2", "R9.2", "J3.1")
conn("SDA", "U4." + ESP_PIN["SDA"], "J3.2")          # pull-ups: on the RTC module / ESP internal
conn("SCL", "U4." + ESP_PIN["SCL"], "J3.3")
conn("GND", "J2.1", "J3.5")
conn("GPS_TX", "J2.3", "U4." + ESP_PIN["GPS_TX"])

# HV module: J4 = SHDN (tied low: always on), GND, +12V; J5 = HV, GND.
conn("+12V", "J4.3")
conn("GND", "J4.1", "J4.2", "J5.2")
conn("HV", "J5.1")

# PSU
conn("VIN_RAW", "J1.1", "F1.1")
conn("VIN_F", "F1.2", "D1.1")
conn("+12V", "D1.2", "D2.2", "C1.2", "U7.1")
conn("GND", "J1.2", "D2.1", "C1.1", "U7.2", "C3.2")
conn("+5V", "U7.3", "C3.1")

# hand-routed HV bus along the top edge: every anode resistor and the HV output parts end on it
PREROUTE = [("HV", [(TUBE_X[0], HV_BUS_Y), (TUBE_X[-1], HV_BUS_Y)], 0.6)]
PREROUTE += [(n, [tuple(q) for q in pts], w) for n, pts, w in OVR.get("preroute", [])]

HV_NETS = {"HV"} | {"ANODE%d" % n for n in range(1, 7)}

# net classes: preferred widths (mm), the router steps down to 0.20 if needed
WIDTH = {"GND": 1.0, "+12V": 1.0, "VIN_RAW": 1.2, "VIN_F": 1.2, "SW": 1.0, "+5V": 0.8, "5V_ESP": 0.6,
         "HV": 0.6, "GATE": 0.8, "DRV_OUT": 0.8, "DRV_VDD": 0.6, "3V3": 0.5}
for n in range(1, 7):
    WIDTH["ANODE%d" % n] = 0.5

# ---- optional routing margin (CLOCK_MARGIN, mm): the outline grows by this on every side; every part, hole,
# socket and the HV bus keeps its physical place (all coordinates move by +MARGIN in the new board frame).
MARGIN = float(os.environ.get("CLOCK_MARGIN") or OVR.get("margin", 0) or 0)   # a design set may set "margin"
if MARGIN:
    _M = MARGIN
    BOARD_L, BOARD_W = BOARD_L + 2 * _M, BOARD_W + 2 * _M
    TUBE_X, TUBE_Y = [x + _M for x in TUBE_X], TUBE_Y + _M
    CORNER_HOLES = [(x + _M, y + _M) for x, y in CORNER_HOLES]
    CENTER_HOLE = (CENTER_HOLE[0] + _M, CENTER_HOLE[1] + _M)
    GPS_HOLES = [(x + _M, y + _M) for x, y in GPS_HOLES]
    GPS_C, HVM_C = (GPS_C[0] + _M, GPS_C[1] + _M), (HVM_C[0] + _M, HVM_C[1] + _M)
    HVM_HOLE = (HVM_HOLE[0] + _M, HVM_HOLE[1] + _M)
    HV_BUS_Y, RA_Y, ID1_Y, HC595_Y = HV_BUS_Y + _M, RA_Y + _M, ID1_Y + _M, HC595_Y + _M
    ID1_X, HC595_X = [x + _M for x in ID1_X], [x + _M for x in HC595_X]
    for _c in COMPS.values():
        _c.x, _c.y = _c.x + _M, _c.y + _M
        _c._place()
    MOVABLE = {k: (x + _M, y + _M, r) for k, (x, y, r) in MOVABLE.items()}
    PREROUTE = [(n, [(x + _M, y + _M) for x, y in pts], w) for n, pts, w in PREROUTE]


def assign_nets():
    for c in COMPS.values():
        for p in c.pads:
            p.net = None
    for net, pins in NETS.items():
        for ref, pin in pins:
            p = COMPS[ref].pad(pin)
            if p.net is not None and p.net != net:
                raise ValueError("pad %s.%s in %s and %s" % (ref, pin, p.net, net))
            p.net = net


def mount_holes():
    """non-plated mechanical holes: (x, y, d, what)"""
    h = [(x, y, HOLE_D, "board M3") for x, y in CORNER_HOLES + [CENTER_HOLE]]
    h += [(x, y, HOLE_D, "GPS clamp M3") for x, y in GPS_HOLES]
    h.append((HVM_HOLE[0], HVM_HOLE[1], HOLE_D, "HV module M3 standoff"))
    for tx in TUBE_X:
        h += [(sx, sy, HOLE_D, "socket flange") for sx, sy in screw_points(tx, TUBE_Y)]
        h.append((tx, TUBE_Y, 8.0, "LED / socket centre"))
    return h


def keepouts():
    """mechanical copper keep-outs: (x, y, r)"""
    k = [(x, y, SCREW_KEEP_R) for x, y in CORNER_HOLES + [CENTER_HOLE] + GPS_HOLES + [HVM_HOLE]]
    for tx in TUBE_X:
        k += [(sx, sy, FLANGE_KEEP_R) for sx, sy in screw_points(tx, TUBE_Y)]
        k.append((tx, TUBE_Y, LED_HOLE_KEEP_R))
    return k


# =============================================================================
# automatic legalisation of the small parts (nearest legal spot to the target)
# =============================================================================
def pad_zones():
    """areas where a movable part may not put a pad: tube fan-out, top channel, bottom band, 595 fan-out"""
    from shapely.geometry import Point, box
    z = [Point(tx, TUBE_Y).buffer(13.2) for tx in TUBE_X]
    M = MARGIN
    z.append(box(8 + M, 62.6 + M, BOARD_L - 8 - M, 74.0 + M))       # top channel (highway)
    z.append(box(0, 0, BOARD_L, 5.2 + M))                           # bottom band
    for k, mx in enumerate(HC595_X):
        l, r = ID1_X[2 * k], ID1_X[2 * k + 1]
        z.append(box(min(l, mx) - 8.0, 16.0 + M, max(r, mx) + 8.0, 26.4 + M))
    return z


def _assign_comp(c):
    for p in c.pads:
        p.net = None
    for net, pins in NETS.items():
        for rr, pin in pins:
            if rr == c.ref:
                c.pad(pin).net = net


def legalize(verbose=False):
    import clock_geom as G
    from shapely.geometry import Point
    from shapely.ops import unary_union
    zones = unary_union(pad_zones())
    ko = unary_union(G.keepout_geoms())
    inner = G.board_poly().buffer(-0.6)
    rings = unary_union([Point(tx, TUBE_Y).buffer(SOCKET_RING_D / 2, 48) for tx in TUBE_X])
    heads = unary_union([Point(x, y).buffer(3.6) for x, y in CORNER_HOLES + [CENTER_HOLE] + GPS_HOLES + [HVM_HOLE]])
    placed = [c for c in COMPS.values() if c.ref not in MOVABLE]

    def ok(c):
        pg = [G.pad_geom(p) for p in c.pads]
        for g in pg:
            if not inner.contains(g) or g.intersects(ko) or g.intersects(zones):
                return False
        bg = G.body_geom(c)
        if bg is not None and (bg.intersection(rings).area > 0.05 or bg.intersects(heads)):
            return False
        for o in placed:
            if abs(o.x - c.x) > 45:
                continue
            for p, g in zip(c.pads, pg):
                for q in o.pads:
                    if abs(p.x - q.x) > 6 or abs(p.y - q.y) > 6:
                        continue
                    if p.net is not None and p.net == q.net:
                        need = 0.3
                    else:
                        need = 1.6 if (p.net in HV_NETS or q.net in HV_NETS) else 0.95
                    if g.distance(G.pad_geom(q)) < need:
                        return False
            # no pad of a movable part under another flat part's body (e.g. a lead between the rows of a DIP)
            if o.side == "top" and not o.elevated and not o.fp.startswith("IN18") and o.body is not None:
                ob = G.body_geom(o)
                if ob is not None and any(ob.intersects(g) for g in pg):
                    return False
            if c.side == "top" and o.side == "top" and not o.fp.startswith("IN18") and o.body is not None and bg is not None:
                if (o.elevated and c.ref not in TALL) or (c.elevated and o.ref not in TALL):
                    continue
                if bg.intersection(G.body_geom(o)).area > 0.02:
                    return False
        return True

    moved = []
    for ref, (tx, ty, trot) in MOVABLE.items():
        c = COMPS[ref]
        found = False
        for r in range(0, 60):
            rad = r * 0.5
            nstep = max(1, int(2 * math.pi * rad / 0.5)) if rad else 1
            for i in range(nstep):
                a = 2 * math.pi * i / nstep
                for rot in (trot, trot + 90):
                    c.x, c.y, c.rot = tx + rad * math.cos(a), ty + rad * math.sin(a), rot
                    c._place()
                    _assign_comp(c)
                    if ok(c):
                        found = True
                        break
                if found:
                    break
            if found:
                break
        if not found:
            c.x, c.y, c.rot = tx, ty, trot
            c._place()
            print("legalize: no spot for", ref)
        elif abs(c.x - tx) > 0.01 or abs(c.y - ty) > 0.01 or c.rot != trot:
            moved.append("%s (%.1f,%.1f,%g)" % (ref, c.x, c.y, c.rot))
        _assign_comp(c)
        placed.append(c)
    assign_nets()
    if verbose and moved:
        print("legalize moved:", ", ".join(moved))


# extra movable parts of a design set: {ref: [target x, y, rot]} (legalize() finds the nearest legal spot)
# (set coordinates are in the 265 x 76 frame: with CLOCK_MARGIN they move by +MARGIN like everything else)
for _r, _t in OVR.get("movable", {}).items():
    MOVABLE[_r] = (_t[0] + MARGIN, _t[1] + MARGIN, _t[2])
# part position overrides of a design set: {ref: [x, y, rot]} (movable parts: new legalize target)
for _r, (_x, _y, _rot) in OVR.get("place", {}).items():
    _x, _y = _x + MARGIN, _y + MARGIN
    if _r in MOVABLE:
        MOVABLE[_r] = (_x, _y, _rot)
    _c = COMPS[_r]
    _c.x, _c.y, _c.rot = _x, _y, _rot
    _c._place()
# "freeze_all": every part stays exactly where the set puts it (pro8 after the hand-routed manual3.kicad_pcb)
if OVR.get("freeze_all"):
    MOVABLE.clear()
# pad size overrides of a design set: {"REF.PAD": [w, h]} (pro6: U4 G9/G10 narrowed by hand in manual.kicad_pcb)
for _k, (_w, _h) in OVR.get("pad_size", {}).items():
    _r, _n = _k.split(".", 1)
    _c = COMPS[_r]
    _c.lpads = [Pad(p.num, p.x, p.y, p.shape, _w, _h, p.ang, p.drill, p.smd) if str(p.num) == _n else p
                for p in _c.lpads]
    _c._place()
assign_nets()
_CACHE = os.path.join(_HERE, "_placement_cache%s.json" % ("_" + SET if SET else ""))
if os.environ.get("CLOCK_SET_FILE"):        # trial override file: its own cache next to it (parallel trials)
    _CACHE = os.environ["CLOCK_SET_FILE"].replace(".json", ".cache.json")


def _load_or_legalize():
    import json
    sig = repr(sorted(MOVABLE.items())) + repr(sorted((c.ref, round(c.x, 3), round(c.y, 3), c.rot)
                                                     for c in COMPS.values() if c.ref not in MOVABLE))
    try:
        with open(_CACHE) as f:
            d = json.load(f)
        if d.get("sig") == sig:
            for ref, (x, y, rot) in d["pos"].items():
                c = COMPS[ref]
                c.x, c.y, c.rot = x, y, rot
                c._place()
            assign_nets()
            return
    except Exception:
        pass
    legalize(verbose=True)
    with open(_CACHE, "w") as f:
        json.dump({"sig": sig, "pos": {r: (COMPS[r].x, COMPS[r].y, COMPS[r].rot) for r in MOVABLE}}, f)


_load_or_legalize()


if __name__ == "__main__":
    print(len(COMPS), "components,", len(NETS), "nets")
    for n in range(1, 7):
        print("tube", n, CATHODE_MAP[n])

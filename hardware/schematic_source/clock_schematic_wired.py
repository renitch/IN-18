"""Wired schematic (one A2 sheet): every connection of the clock_design netlist is drawn as a wire.

No net labels carry connections: power rails, HV rail, clock/data buses and every cathode line are drawn wires.
Net names printed next to wires are only annotation. After drawing, the wires are checked against the netlist
(union-find over wire geometry; a wire end on another wire = junction, a crossing = no connection), so the sheet
cannot silently differ from the PCB netlist. Off-board modules (HV module, RTC module, GPS) are dashed and
connect through their board connectors J3/J4/J5/J2 (cables dashed, not part of the board netlist).

    CLOCK_SET=pro10 python hardware/schematic_source/clock_schematic_wired.py --outdir .
"""
import argparse
import os
import sys
from collections import defaultdict

from reportlab.lib.colors import Color, black, white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_design as D          # noqa: E402

PW, PH = 594.0, 420.0             # A2 landscape, mm
STUB = 3.0
SYM = Color(0.55, 0.0, 0.0)       # symbol outlines
WIRE = Color(0.0, 0.35, 0.0)
HVW = Color(0.85, 0.0, 0.0)
TXT = Color(0.0, 0.0, 0.55)
NETC = Color(0.1, 0.3, 0.75)
GREY = Color(0.45, 0.45, 0.45)

ID1 = {1: "8", 2: "9", 3: "A", 4: "D", 5: "VCC", 6: "B", 7: "C", 8: "2", 9: "3", 10: "7", 11: "6",
       12: "GND", 13: "4", 14: "5", 15: "1", 16: "0"}
HC595 = {1: "Q1", 2: "Q2", 3: "Q3", 4: "Q4", 5: "Q5", 6: "Q6", 7: "Q7", 8: "GND", 9: "Q7'", 10: "/MR",
         11: "SRCLK", 12: "RCLK", 13: "/OE", 14: "SER", 15: "Q0", 16: "VCC"}


class PinDict(dict):
    """(ref, num) keys; num is normalised to str"""
    def __getitem__(self, k):
        return dict.__getitem__(self, (k[0], str(k[1])))


class Sheet:
    def __init__(self, path):
        self.c = canvas.Canvas(path, pagesize=(PW * mm, PH * mm))
        self.c.setTitle("IN-18 clock (ESP32-C3) - wired schematic, set %s" % (D.SET or "main"))
        self.pins = PinDict()     # (ref, num) -> (x, y)
        self.wires = []           # list of (points, colour)
        self.nc = []
        self.drawn = set()

    # ---- primitives (y down, mm)
    def P(self, x, y):
        return x * mm, (PH - y) * mm

    def line(self, x1, y1, x2, y2, col=SYM, w=0.3, dash=None):
        c = self.c
        c.setStrokeColor(col)
        c.setLineWidth(w * mm)
        c.setDash(dash, 0) if dash else c.setDash([], 0)
        c.line(*self.P(x1, y1), *self.P(x2, y2))
        c.setDash([], 0)

    def rect(self, x1, y1, x2, y2, col=SYM, w=0.35, fill=None, dash=None, r=0):
        c = self.c
        c.setStrokeColor(col)
        c.setLineWidth(w * mm)
        if dash:
            c.setDash(dash, 0)
        if fill is not None:
            c.setFillColor(fill)
        x, y = self.P(min(x1, x2), max(y1, y2))
        if r:
            c.roundRect(x, y, abs(x2 - x1) * mm, abs(y2 - y1) * mm, r * mm, stroke=1, fill=1 if fill else 0)
        else:
            c.rect(x, y, abs(x2 - x1) * mm, abs(y2 - y1) * mm, stroke=1, fill=1 if fill else 0)
        c.setDash([], 0)

    def text(self, x, y, s, size=1.8, col=TXT, anchor="l", bold=False, rot=0):
        c = self.c
        c.setFillColor(col)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size * mm)
        c.saveState()
        c.translate(*self.P(x, y))
        c.rotate(rot)
        fn = {"l": c.drawString, "c": c.drawCentredString, "r": c.drawRightString}[anchor]
        fn(0, -size * 0.35 * mm, s)
        c.restoreState()

    def poly(self, pts, col=SYM, w=0.3, fill=None):
        c = self.c
        p = c.beginPath()
        p.moveTo(*self.P(*pts[0]))
        for q in pts[1:]:
            p.lineTo(*self.P(*q))
        p.close()
        c.setStrokeColor(col)
        c.setLineWidth(w * mm)
        if fill is not None:
            c.setFillColor(fill)
        c.drawPath(p, stroke=1, fill=1 if fill is not None else 0)

    def dot(self, x, y, r=0.55, col=WIRE):
        self.c.setFillColor(col)
        self.c.circle(*self.P(x, y), r * mm, stroke=0, fill=1)

    # ---- connectivity
    def pin(self, ref, num, x, y):
        self.pins[(ref, str(num))] = (round(x, 3), round(y, 3))
        self.drawn.add(ref)

    def wire(self, *pts, col=WIRE):
        pts = [(round(x, 3), round(y, 3)) for x, y in pts]
        for a, b in zip(pts, pts[1:]):
            assert a[0] == b[0] or a[1] == b[1], "non-orthogonal wire %s-%s" % (a, b)
        self.wires.append((pts, col))

    def pw(self, a, *mid, b=None, col=WIRE):
        """wire from pin a=(ref,num) through mid points to pin b (or to the last mid point)"""
        pts = [self.pins[(a[0], str(a[1]))]] + list(mid)
        if b:
            pts.append(self.pins[(b[0], str(b[1]))])
        self.wire(*pts, col=col)

    def noconn(self, ref, num):
        x, y = self.pins[(ref, str(num))]
        self.nc.append((ref, str(num)))
        self.line(x - 0.9, y - 0.9, x + 0.9, y + 0.9, col=SYM, w=0.3)
        self.line(x - 0.9, y + 0.9, x + 0.9, y - 0.9, col=SYM, w=0.3)

    # ---- symbols
    def ic(self, ref, value, x1, y1, x2, y2, pins, name_size=1.6, title_at=None, sub=None, numbers=True):
        """pins: (num, name, side T/B/L/R, position along side). Connection point = stub end."""
        self.rect(x1, y1, x2, y2, fill=Color(1, 1, 0.92))
        for num, name, side, pos in pins:
            if side == "T":
                px, py, ex, ey = pos, y1, pos, y1 - STUB
            elif side == "B":
                px, py, ex, ey = pos, y2, pos, y2 + STUB
            elif side == "L":
                px, py, ex, ey = x1, pos, x1 - STUB, pos
            else:
                px, py, ex, ey = x2, pos, x2 + STUB, pos
            self.line(px, py, ex, ey, w=0.3)
            self.pin(ref, num, ex, ey)
            sn = str(num) if numbers else ""
            if side in "TB":
                self.text(pos + 0.5, (py + ey) / 2 + (-0.2 if side == "T" else 0.4), sn, 1.3, GREY)
                if name:
                    self.text(pos, py + (1.6 if side == "T" else -1.5), name, name_size, TXT, "c")
            else:
                self.text((px + ex) / 2, pos - 1.0, sn, 1.3, GREY, "c")
                if name:
                    self.text(px + (0.8 if side == "L" else -0.8), pos, name, name_size, TXT,
                              "l" if side == "L" else "r")
        tx, ty = title_at or ((x1 + x2) / 2, (y1 + y2) / 2 - 1.2)
        self.text(tx, ty, ref, 2.4, black, "c", bold=True)
        self.text(tx, ty + 2.8, value, 1.8, black, "c")
        if sub:
            self.text(tx, ty + 5.2, sub, 1.4, GREY, "c")

    def res_v(self, ref, val, x, ytop, ybot, top_pin=1, side="r", hv=False):
        ym = (ytop + ybot) / 2
        self.line(x, ytop, x, ym - 3.5)
        self.line(x, ym + 3.5, x, ybot)
        self.rect(x - 1.1, ym - 3.5, x + 1.1, ym + 3.5, fill=white)
        self.pin(ref, top_pin, x, ytop)
        self.pin(ref, 3 - top_pin, x, ybot)
        dx, a = (2.0, "l") if side == "r" else (-2.0, "r")
        self.text(x + dx, ym - 1.2, ref, 1.9, black, a, bold=True)
        self.text(x + dx, ym + 1.2, val, 1.6, black, a)

    def res_h(self, ref, val, x1, x2, y, left_pin=1):
        xm = (x1 + x2) / 2
        self.line(x1, y, xm - 3.5, y)
        self.line(xm + 3.5, y, x2, y)
        self.rect(xm - 3.5, y - 1.1, xm + 3.5, y + 1.1, fill=white)
        self.pin(ref, left_pin, x1, y)
        self.pin(ref, 3 - left_pin, x2, y)
        self.text(xm, y - 2.6, ref, 1.9, black, "c", bold=True)
        self.text(xm, y + 2.8, val, 1.6, black, "c")

    def cap_v(self, ref, val, x, ytop, ybot, top_pin=1, plus=False, side="r", label=True):
        ym = (ytop + ybot) / 2
        self.line(x, ytop, x, ym - 0.6)
        self.line(x, ym + 0.6, x, ybot)
        self.line(x - 1.8, ym - 0.6, x + 1.8, ym - 0.6, w=0.45)
        self.line(x - 1.8, ym + 0.6, x + 1.8, ym + 0.6, w=0.45)
        if plus:
            self.text(x - 2.6, ym - 1.6, "+", 1.8, black, "c", bold=True)
        self.pin(ref, top_pin, x, ytop)
        self.pin(ref, 3 - top_pin, x, ybot)
        if label:
            dx, a = (2.4, "l") if side == "r" else (-2.4, "r")
            self.text(x + dx, ym - 0.9, ref, 1.7, black, a, bold=True)
            self.text(x + dx, ym + 1.3, val, 1.4, black, a)

    def diode(self, ref, val, x1, x2, y=None, x=None, kind="", vertical=False, k_first=False, sub=""):
        """pin 1 = anode, pin 2 = cathode. Horizontal: x1..x2 at y; vertical: y-span x1..x2 at x"""
        def P2(a, b):        # along, across -> x, y
            return (x + b, a) if vertical else (a, y + b)
        a0, a1 = x1, x2
        m = (a0 + a1) / 2
        d = -1 if k_first else 1            # direction anode -> cathode along the axis
        ta, tk = m - d * 1.4, m + d * 1.4
        self.line(*P2(a0, 0), *P2(ta if d > 0 else tk, 0))
        self.line(*P2(tk if d > 0 else ta, 0), *P2(a1, 0))
        self.poly([P2(ta, -1.5), P2(ta, 1.5), P2(tk, 0)], fill=white)
        self.line(*P2(tk, -1.6), *P2(tk, 1.6), w=0.4)
        if kind == "S":                     # Schottky hooks
            self.line(*P2(tk, -1.6), *P2(tk - d * 0.6, -1.6), w=0.4)
            self.line(*P2(tk, 1.6), *P2(tk + d * 0.6, 1.6), w=0.4)
        if kind == "Z":                     # TVS / zener flag
            self.line(*P2(tk, 1.6), *P2(tk - d * 0.7, 2.1), w=0.4)
            self.line(*P2(tk, -1.6), *P2(tk + d * 0.7, -2.1), w=0.4)
        pa, pk = (a0, a1) if d > 0 else (a1, a0)
        self.pin(ref, 1, *P2(pa, 0))
        self.pin(ref, 2, *P2(pk, 0))
        if vertical:
            self.text(x + 3.4, m - 1.0, ref, 1.9, black, "l", bold=True)
            self.text(x + 3.4, m + 1.4, val, 1.5, black, "l")
            if sub:
                self.text(x + 3.4, m + 3.4, sub, 1.3, GREY, "l")
        else:
            self.text(m, y - 3.0, ref, 1.9, black, "c", bold=True)
            self.text(m, y + 3.2, val, 1.5, black, "c")
            if sub:
                self.text(m, y + 5.2, sub, 1.3, GREY, "c")

    def fuse_h(self, ref, val, x1, x2, y):
        xm = (x1 + x2) / 2
        self.line(x1, y, xm - 3.5, y)
        self.line(xm + 3.5, y, x2, y)
        self.rect(xm - 3.5, y - 1.0, xm + 3.5, y + 1.0, fill=white)
        self.line(xm - 3.5, y, xm + 3.5, y)
        self.pin(ref, 1, x1, y)
        self.pin(ref, 2, x2, y)
        self.text(xm, y - 2.5, ref, 1.9, black, "c", bold=True)
        self.text(xm, y + 2.8, val, 1.5, black, "c")

    def nmos(self, ref, val, xg, yg):
        """2N7000: gate pin at (xg, yg) left; drain pin up, source pin down"""
        xb = xg + 5.0            # gate plate
        xc = xb + 1.0            # channel
        self.line(xg, yg, xb, yg)
        self.line(xb, yg - 2.5, xb, yg + 2.5, w=0.35)
        for y0 in (yg - 2.6, yg - 0.6, yg + 1.4):
            self.line(xc, y0, xc, y0 + 1.2, w=0.45)
        xd = xc + 3.0
        self.line(xc, yg - 2.0, xd, yg - 2.0)
        self.line(xd, yg - 2.0, xd, yg - 6.0)
        self.line(xc, yg + 2.0, xd, yg + 2.0)
        self.line(xd, yg + 2.0, xd, yg + 6.0)
        self.line(xc, yg, xd, yg)
        self.line(xd, yg, xd, yg + 2.0)
        self.poly([(xc + 0.2, yg), (xc + 1.4, yg - 0.6), (xc + 1.4, yg + 0.6)], fill=SYM)
        self.c.setStrokeColor(SYM)
        self.c.setLineWidth(0.3 * mm)
        self.c.circle(*self.P(xc + 0.8, yg), 4.2 * mm, stroke=1, fill=0)
        self.pin(ref, 2, xg, yg)
        self.pin(ref, 3, xd, yg - 6.0)
        self.pin(ref, 1, xd, yg + 6.0)
        self.text(xd + 2.0, yg - 4.0, "D", 1.4, GREY)
        self.text(xd + 2.0, yg + 4.6, "S", 1.4, GREY)
        self.text(xg + 0.5, yg - 1.0, "G", 1.4, GREY)
        self.text(xd + 3.0, yg - 0.8, ref, 1.9, black, "l", bold=True)
        self.text(xd + 3.0, yg + 1.6, val, 1.5, black, "l")

    def tube(self, ref, x1, y1, x2, y2, cath_x, anode_x, tag):
        """IN-18 with socket. cath_x: pad index -> x of its bottom pin (in driver output order)."""
        self.rect(x1, y1, x2, y2, r=4, fill=Color(1, 0.96, 0.9))
        comp = D.COMPS[ref]
        nets = {str(p.num): p.net for p in comp.pads}
        for pad, x in cath_x.items():
            self.line(x, y2, x, y2 + STUB)
            self.pin(ref, "P%d" % pad, x, y2 + STUB)
            self.text(x, y2 - 2.0, D.pad_function(pad), 2.0, black, "c", bold=True)
            self.text(x + 0.5, y2 + 1.4, str(tube_pin(pad)), 1.3, GREY)
        ap = "P%d" % D.ANODE_PAD0
        self.line(anode_x, y1, anode_x, y1 - STUB)
        self.pin(ref, ap, anode_x, y1 - STUB)
        self.text(anode_x + 0.5, y1 - 1.3, str(tube_pin(D.ANODE_PAD0)), 1.3, GREY)
        self.text(anode_x, y1 + 2.0, "A", 1.8, black, "c", bold=True)
        # unused socket pins on the sides, with no-connect marks
        unused = [int(n[1:]) for n, net in nets.items() if net is None]
        ys = [y1 + 9, y1 + 15, y1 + 21]
        for i, pad in enumerate(sorted(unused, key=tube_pin)):
            left = i % 2 == 0
            yy = ys[i // 2] if left else ys[i // 2] + 3
            xe = x1 - STUB if left else x2 + STUB
            self.line(x1 if left else x2, yy, xe, yy)
            self.pin(ref, "P%d" % pad, xe, yy)
            self.text((x1 if left else x2) + (1.0 if left else -1.0), yy, D.pad_function(pad), 1.5, TXT,
                      "l" if left else "r")
            self.text(((x1 if left else x2) + xe) / 2, yy - 1.0, str(tube_pin(pad)), 1.3, GREY, "c")
            self.noconn(ref, "P%d" % pad)
        cx = (x1 + x2) / 2
        self.text(cx, y1 + 8.5, ref, 3.0, black, "c", bold=True)
        self.text(cx, y1 + 12.0, "IN-18 + socket", 1.8, black, "c")
        self.text(cx, y1 + 14.6, tag, 1.6, GREY, "c")

    # ---- verification
    def verify(self):
        parent = {}

        def find(a):
            parent.setdefault(a, a)
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b):
            parent[find(a)] = find(b)

        segs = []
        for wi, (pts, _) in enumerate(self.wires):
            for a, b in zip(pts, pts[1:]):
                segs.append((wi, a, b))
            for p in pts:
                union(("w", wi), ("p", p))
        nodes = set(p for pts, _ in self.wires for p in pts) | set(self.pins.values())

        def on_seg(p, a, b):
            if a[0] == b[0] == p[0]:
                return min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
            if a[1] == b[1] == p[1]:
                return min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            return False
        touch = defaultdict(int)            # node -> number of wire ends / pass-throughs (for dots)
        for wi, a, b in segs:
            for p in nodes:
                if on_seg(p, a, b):
                    union(("w", wi), ("p", p))
                    touch[p] += 1 if p in (a, b) else 2
        for k, p in self.pins.items():
            union(("pin", k), ("p", p))
            touch[p] += 1
        # merge segment-end counting: a polyline vertex counts once per adjoining segment (already done)
        groups = defaultdict(set)
        for k in self.pins:
            groups[find(("pin", k))].add(k)
        errors = []
        net_of = {}
        for ref, c in D.COMPS.items():
            for p in c.pads:
                net_of[(ref, str(p.num))] = p.net
        for k in net_of:
            if k[0] in self.drawn and k not in self.pins:
                errors.append("pin %s.%s not drawn" % k)
        for ref in D.COMPS:
            if ref not in self.drawn and D.COMPS[ref].pads:
                errors.append("part %s not drawn" % ref)
        nets_seen = defaultdict(set)
        gnet = {}
        for g, ks in groups.items():
            ns = {net_of.get(k) for k in ks if k in net_of}
            real = {n for n in ns if n}
            if len(real) > 1:
                errors.append("short: %s joined (%s)" % (sorted(real), sorted("%s.%s" % k for k in ks)[:8]))
            if None in ns and len(ks) > 1:
                errors.append("unconnected pin wired: %s" % sorted("%s.%s" % k for k in ks if net_of.get(k) is None))
            for n in real:
                nets_seen[n].add(g)
            gnet[g] = sorted(real)[0] if real else None
        all_nets = {n for n in net_of.values() if n}
        for n in sorted(all_nets):
            if len(nets_seen[n]) != 1:
                parts = [sorted("%s.%s" % k for k in groups[g]) for g in nets_seen[n]]
                errors.append("net %s split into %d pieces: %s" % (n, len(nets_seen[n]), parts))
        for k, n in net_of.items():
            if n is None and k in self.pins and k not in self.nc:
                errors.append("unused pin %s.%s without no-connect mark" % k)
        # collinear overlap between different groups (would look connected)
        wgroup = {wi: gnet.get(find(("w", wi))) for wi in range(len(self.wires))}
        for i, (wi, a, b) in enumerate(segs):
            for wj, c2, d2 in segs[i + 1:]:
                if wgroup[wi] == wgroup[wj]:
                    continue
                if a[0] == b[0] == c2[0] == d2[0]:
                    lo, hi = max(min(a[1], b[1]), min(c2[1], d2[1])), min(max(a[1], b[1]), max(c2[1], d2[1]))
                    if hi - lo > 1e-6:
                        errors.append("overlap %s/%s at x=%.2f" % (wgroup[wi], wgroup[wj], a[0]))
                elif a[1] == b[1] == c2[1] == d2[1]:
                    lo, hi = max(min(a[0], b[0]), min(c2[0], d2[0])), min(max(a[0], b[0]), max(c2[0], d2[0]))
                    if hi - lo > 1e-6:
                        errors.append("overlap %s/%s at y=%.2f" % (wgroup[wi], wgroup[wj], a[1]))
        dots = [p for p, n in touch.items() if n >= 3]
        return errors, dots, wgroup, len(all_nets)

    def draw_wires(self, dots, wgroup):
        for wi, (pts, col) in enumerate(self.wires):
            c = self.c
            net = wgroup.get(wi)
            c.setStrokeColor(HVW if net == "HV" or (net or "").startswith("ANODE") else col)
            c.setLineWidth((0.45 if net in ("+5V", "GND", "+12V", "HV", "3V3") else 0.3) * mm)
            p = c.beginPath()
            p.moveTo(*self.P(*pts[0]))
            for q in pts[1:]:
                p.lineTo(*self.P(*q))
            c.drawPath(p, stroke=1, fill=0)
        for x, y in dots:
            self.dot(x, y)


def tube_pin(pad):
    return (pad - D.ROT) % D.SOCKET_PINS + 1


def net(ref, num):
    for p in D.COMPS[ref].pads:
        if str(p.num) == str(num):
            return p.net
    raise KeyError((ref, num))


def pin_of_net(ref, n):
    return [str(p.num) for p in D.COMPS[ref].pads if p.net == n]


# =============================================================================
def build(path):
    S = Sheet(path)
    CW, X0 = 72.0, 150.0
    TAGS = ["tens of hours", "hours", "tens of minutes", "minutes", "tens of seconds", "seconds"]
    ID1_OUT = [16, 15, 8, 9, 13, 14, 11, 10, 1, 2]          # Q0..Q9
    Y_HV, Y_TUBE0, Y_TUBE1, Y_DRV0, Y_DRV1 = 24.0, 52.0, 80.0, 100.0, 122.0
    Y_5A, Y_GA = 131.0, 136.0
    TRK = [141.0, 145.0, 149.0, 153.0]
    Y_595T, Y_595B = 163.0, 183.0
    Y_5B, Y_GB, Y_CLK, Y_CLKB, Y_S1, Y_S2, Y_S0 = 192.0, 197.0, 203.0, 208.0, 213.0, 218.0, 223.0
    Y_5C, Y_LED0, Y_LED1, Y_GC = 232.0, 240.0, 256.0, 264.0
    X_5T, X_GT = 140.0, 144.0                                # +5V / GND trunks

    # ---------------- tubes, anode resistors, K155ID1 drivers
    drv_in_x = {}
    for k in range(6):
        cx = X0 + k * CW
        t, u, ra = "V%d" % (k + 1), "U%d" % (11 + k), "RA%d" % (k + 1)
        xs = [cx + 16 + i * 4.5 for i in range(10)]
        cath = {}
        for i, dp in enumerate(ID1_OUT):
            n = net(u, dp)
            pad = int([p.num for p in D.COMPS[t].pads if p.net == n][0][1:])
            cath[pad] = xs[i]
        ax = cx + 36.0
        S.tube(t, cx + 11, Y_TUBE0, cx + 61.5, Y_TUBE1, cath, ax, TAGS[k])
        S.res_v(ra, D.COMPS[ra].value, ax, Y_HV, Y_TUBE0 - STUB, top_pin=2, hv=True)
        pins = [(dp, ID1[dp], "T", xs[i]) for i, dp in enumerate(ID1_OUT)]
        inx = {"A": cx + 24, "B": cx + 29, "C": cx + 34, "D": cx + 39}
        pins += [(3, "A", "B", inx["A"]), (6, "B", "B", inx["B"]), (7, "C", "B", inx["C"]), (4, "D", "B", inx["D"]),
                 (5, "VCC", "B", cx + 14), (12, "GND", "B", cx + 57)]
        S.ic(u, "K155ID1", cx + 10, Y_DRV0, cx + 62, Y_DRV1, pins, title_at=(cx + 48, Y_DRV1 - 9.5),
             sub="BCD -> 1 of 10, open collector")
        for i, dp in enumerate(ID1_OUT):
            pad = [p for p, x in cath.items() if x == xs[i]][0]
            S.pw((t, "P%d" % pad), b=(u, dp))
        S.pw((u, 5), (cx + 14, Y_5A))
        S.pw((u, 12), (cx + 57, Y_GA))
        for nm, num in (("A", 3), ("B", 6), ("C", 7), ("D", 4)):
            drv_in_x[net(u, num)] = (u, num, inx[nm])
    S.wire((X0 + 36, Y_HV), (X0 + 5 * CW + 36, Y_HV))        # HV rail (J5 end added below)
    # decoupling at the drivers: C51 / C53 / C55 between the driver rails
    for k, cref in ((0, "C51"), (2, "C53"), (4, "C55")):
        x = X0 + k * CW + 67
        S.cap_v(cref, D.COMPS[cref].value, x, Y_5A, Y_GA, top_pin=1)
    S.wire((X_5T, Y_5A), (X0 + 5 * CW + 14, Y_5A))
    S.wire((X_GT, Y_GA), (X0 + 5 * CW + 57, Y_GA))

    # ---------------- 74HCT595 shift registers
    sr_bot = {}
    for j, u in enumerate(["U1", "U2", "U3"]):
        cxL = X0 + 2 * j * CW
        comp = D.COMPS[u]
        outs = [n for n in (15, 1, 2, 3, 4, 5, 6, 7)]
        # left group = outputs to the left driver, right group = right driver, each in destination x order
        dest = {q: drv_in_x[net(u, q)] for q in outs}
        left = sorted([q for q in outs if dest[q][0] == "U%d" % (11 + 2 * j)], key=lambda q: dest[q][2])
        right = sorted([q for q in outs if dest[q][0] != "U%d" % (11 + 2 * j)], key=lambda q: dest[q][2])
        order = left + right
        x_top = {q: cxL + 51.75 + i * 4.5 for i, q in enumerate(order)}
        bot = [16, 10, 14, 11, 12, 13, 9, 8]
        x_bot = {q: cxL + 50 + i * 5 for i, q in enumerate(bot)}
        pins = [(q, HC595[q], "T", x_top[q]) for q in order] + [(q, HC595[q], "B", x_bot[q]) for q in bot]
        S.ic(u, comp.value, cxL + 46, Y_595T, cxL + 89, Y_595B, pins, name_size=1.35,
             title_at=(cxL + 67.5, Y_595T + 9.0))
        # channel: left group, leftmost source on the lowest track; right group mirrored
        for i, q in enumerate(left):
            ty = TRK[len(left) - 1 - i]
            du, dn, dx = dest[q]
            S.pw((u, q), (x_top[q], ty), (dx, ty), b=(du, dn))
        for i, q in enumerate(right):
            ty = TRK[i]
            du, dn, dx = dest[q]
            S.pw((u, q), (x_top[q], ty), (dx, ty), b=(du, dn))
        sr_bot[u] = x_bot
        S.pw((u, 16), (x_bot[16], Y_5B))
        S.pw((u, 10), (x_bot[10], Y_5B))
        S.pw((u, 13), (x_bot[13], Y_GB))
        S.pw((u, 8), (x_bot[8], Y_GB))
        cref = "C3%d" % (j + 1)
        S.cap_v(cref, D.COMPS[cref].value, cxL + 44, Y_5B, Y_GB, top_pin=1, side="l")
    S.wire((X_5T, Y_5B), (sr_bot["U3"][10], Y_5B))
    S.wire((X_GT, Y_GB), (sr_bot["U3"][8], Y_GB))
    # clocks: CLK to U1 and RC1, CLKB from RC1 to U2/U3
    xr1 = X0 + 2 * CW - 34
    S.res_h("RC1", D.COMPS["RC1"].value, xr1, xr1 + 14, Y_CLK, left_pin=1)
    for u in ("U1",):
        for q in (11, 12):
            S.pw((u, q), (sr_bot[u][q], Y_CLK))
    for u in ("U2", "U3"):
        for q in (11, 12):
            S.pw((u, q), (sr_bot[u][q], Y_CLKB))
    S.pw(("RC1", 2), (xr1 + 16, Y_CLK), (xr1 + 16, Y_CLKB), (sr_bot["U3"][12], Y_CLKB))
    # serial chain U3 -> U2 -> U1
    S.pw(("U3", 9), (sr_bot["U3"][9], Y_S1), (sr_bot["U2"][14], Y_S1), b=("U2", 14))
    S.pw(("U2", 9), (sr_bot["U2"][9], Y_S2), (sr_bot["U1"][14], Y_S2), b=("U1", 14))
    S.noconn("U1", 9)

    # ---------------- WS2812D-F5 underlight chain
    for k in range(6):
        cx = X0 + k * CW
        r = "LED%d" % (k + 1)
        S.ic(r, "WS2812D-F5", cx + 20, Y_LED0, cx + 52, Y_LED1,
             [("DIN", "DIN", "L", 248.0), ("DOUT", "DOUT", "R", 248.0), ("VDD", "VDD", "T", cx + 30),
              ("GND", "GND", "B", cx + 42)], title_at=(cx + 36, 246.0), sub="under %s, copper side" % ("V%d" % (k + 1)))
        S.pw((r, "VDD"), (cx + 30, Y_5C))
        S.pw((r, "GND"), (cx + 42, Y_GC))
        if k:
            S.pw(("LED%d" % k, "DOUT"), b=(r, "DIN"))
    S.noconn("LED6", "DOUT")
    S.wire((X_5T, Y_5C), (X0 + 5 * CW + 30, Y_5C))

    # ---------------- ESP32-C3 SuperMini
    ex1, ex2, ey1 = 50.0, 80.0, 120.0
    L = ["G5", "G6", "G7", "G8", "G9", "G10", "G20", "G21"]
    R = ["5V", "GND", "3V3", "G4", "G3", "G2", "G1", "G0"]
    ys = [ey1 + 5 + i * 5 for i in range(8)]
    nm = lambda p: ("GPIO" + p[1:]) if p.startswith("G") and p != "GND" else p   # noqa: E731
    pins = [(p, nm(p), "L", ys[i]) for i, p in enumerate(L)] + [(p, nm(p), "R", ys[i]) for i, p in enumerate(R)]
    S.ic("U4", "ESP32-C3 SuperMini", ex1, ey1, ex2, ey1 + 45, pins, name_size=1.5, title_at=(65, ey1 - 6.5),
         sub="on 2 x 8 headers, USB-C up", numbers=False)
    S.text(65, ey1 + 2.2, "USB-C", 1.4, GREY, "c")
    for p in L + R:
        if net("U4", p) is None:
            S.noconn("U4", p)
    y5, yg, y3, ysda, yscl = (S.pins[("U4", p)][1] for p in ("5V", "GND", "3V3", "G4", "G3"))
    # 5V via D3 from +5V
    S.diode("D3", D.COMPS["D3"].value, 95, 109, y=y5, kind="S", k_first=True)
    S.pw(("U4", "5V"), b=("D3", 2))
    S.pw(("D3", 1), (X_5T, y5))
    S.pw(("U4", "GND"), (X_GT, yg))
    # RTC module on J3 (pins on the left, header facing the ESP)
    jx = 95.0
    jy = [84.0, 89.0, 94.0, 99.0, 104.0]
    S.ic("J3", "", jx, 80, jx + 8, 108, [(i + 1, "", "L", jy[i]) for i in range(5)], title_at=(jx + 4, 75))
    for i, s in enumerate(["3V3", "SDA", "SCL", "NC", "GND"]):
        S.text(jx + 1, jy[i], s, 1.4, TXT)
    S.rect(jx + 9.5, 78, jx + 30, 110, col=GREY, dash=[4, 2], w=0.3)
    S.text(jx + 19.8, 88, "RTC1", 2.2, GREY, "c", bold=True)
    S.text(jx + 19.8, 92, "DS3231", 1.6, GREY, "c")
    S.text(jx + 19.8, 95, "Pi RTC module", 1.4, GREY, "c")
    S.text(jx + 19.8, 98, "plugs onto J3", 1.4, GREY, "c")
    S.text(jx + 19.8, 101, "(copper side)", 1.4, GREY, "c")
    S.noconn("J3", 4)
    S.pw(("U4", "3V3"), (86, y3), (86, jy[0]), b=("J3", 1))
    S.pw(("U4", "G4"), (88, ysda), (88, jy[1]), b=("J3", 2))
    S.pw(("U4", "G3"), (90, yscl), (90, jy[2]), b=("J3", 3))
    S.pw(("J3", 5), (92.5, jy[4]), (92.5, yg))
    # GPS on J2
    gy = [95.0, 100.0, 105.0]           # TXD (3), VCC (2), GND (1)
    S.ic("J2", "", 17, 91, 25, 109, [(3, "", "R", gy[0]), (2, "", "R", gy[1]), (1, "", "R", gy[2])],
         title_at=(21, 113))
    for i, s in enumerate(["TXD", "VCC", "GND"]):
        S.text(24, gy[i], s, 1.3, TXT, "r")
    S.rect(12, 60, 40, 84, col=GREY, dash=[4, 2], w=0.3)
    S.text(26, 67, "GPS1", 2.2, GREY, "c", bold=True)
    S.text(26, 71, "GN-701 GPS module", 1.4, GREY, "c")
    S.text(26, 74, "on standoffs, 3 wires", 1.4, GREY, "c")
    S.text(26, 77, "to J2 (TXD, VCC, GND)", 1.4, GREY, "c")
    S.line(21, 84, 21, 91, col=GREY, dash=[2, 1.2])
    S.pw(("J2", 3), (40, gy[0]), (40, S.pins[("U4", "G8")][1]), b=("U4", "G8"))
    S.pw(("J2", 2), (32, gy[1]), (32, 112))
    S.wire((32, 112), (86, 112))                                   # 3V3 line over the ESP (T at 86)
    S.pw(("J2", 1), (30, gy[2]), (30, Y_GC))
    # LSA: GPIO -> R9 pull-up -> Q3 gate
    ylsa = S.pins[("U4", D.ESP_PIN["LSA"])][1]
    S.res_v("R9", D.COMPS["R9"].value, 36, 112, ylsa - 2, top_pin=2, side="l")
    S.pw(("R9", 1), (36, ylsa), b=("U4", D.ESP_PIN["LSA"]))
    yq = 250.0
    S.nmos("Q3", "2N7000", 62, yq)
    S.pw(("R9", 1), (36, yq), b=("Q3", 2))
    qd = S.pins[("Q3", "3")]
    S.pw(("Q3", 3), (qd[0], 238), (160, 238), (160, 248), b=("LED1", "DIN"))
    S.pw(("Q3", 1), (S.pins[("Q3", "1")][0], Y_GC))
    S.res_v("R7", D.COMPS["R7"].value, 100, 228, 238, top_pin=2)
    S.pw(("R7", 2), (X_5T, 228))
    S.text(44, 226, "level shifter 3.3 V -> 5 V (inverting:", 1.4, GREY)
    S.text(44, 228.4, "firmware sends inverted WS2812 data)", 1.4, GREY)
    S.wire((30, Y_GC), (X_GT, Y_GC), (X0 + 5 * CW + 42, Y_GC))     # GND rail C (LEDs, Q3, GPS), T on the trunk
    # SER0 via RS1, CLK
    ys0 = S.pins[("U4", D.ESP_PIN["SER0"])][1]
    yclk = S.pins[("U4", D.ESP_PIN["CLK"])][1]
    S.res_v("RS1", D.COMPS["RS1"].value, 105, 175, 190, top_pin=1)
    S.pw(("U4", D.ESP_PIN["SER0"]), (105, ys0), b=("RS1", 1))
    S.pw(("RS1", 2), (105, Y_S0), (sr_bot["U3"][14], Y_S0), b=("U3", 14))
    S.pw(("U4", D.ESP_PIN["CLK"]), (112, yclk), (112, Y_CLK), b=("RC1", 1))

    # ---------------- HV module (off board) on J4 / J5
    S.rect(15, 14, 72, 50, col=GREY, dash=[4, 2], w=0.3)
    S.text(43.5, 22, "HVM1", 2.4, GREY, "c", bold=True)
    S.text(43.5, 26, "MAX1771 nixie boost module", 1.6, GREY, "c")
    S.text(43.5, 29, "12 V in -> 170-180 V out", 1.5, GREY, "c")
    S.text(43.5, 32, "(off board, XH cables)", 1.4, GREY, "c")
    S.ic("J5", "", 100, 18, 108, 32, [(1, "", "R", 24.0), (2, "", "R", 28.0)], title_at=(104, 36))
    S.text(99, 24, "HV", 1.4, TXT, "r")
    S.text(99, 28, "GND", 1.4, TXT, "r")
    S.ic("J4", "", 100, 38, 108, 54, [(1, "", "R", 42.0), (2, "", "R", 46.0), (3, "", "R", 50.0)],
         title_at=(104, 58))
    for yy, s in ((42, "SHDN"), (46, "GND"), (50, "VIN")):
        S.text(99, yy, s, 1.4, TXT, "r")
    for yy in (24, 28, 42, 46, 50):
        S.line(72, yy, 100, yy, col=GREY, w=0.25, dash=[2, 1.2])
    S.text(86, 22.6, "HV", 1.3, GREY, "c")
    S.wire(S.pins[("J5", 1)], (X0 + 36, Y_HV))
    S.pw(("J5", 2), (X_GT, 28))
    S.pw(("J4", 2), (X_GT, 46))
    S.pw(("J4", 1), (118, 42), (118, 46))
    S.wire((X_GT, 28), (X_GT, 320))                                # GND trunk
    S.wire((X_5T, y5), (X_5T, 300))                                # +5V trunk
    S.text(X_5T - 0.6, 170, "+5V", 1.6, NETC, "r")
    S.text(X_GT + 0.8, 100, "GND", 1.6, NETC, "l")

    # ---------------- power input (bottom left)
    yp, yg2 = 300.0, 320.0
    S.ic("J1", "", 16, 294, 24, 326, [(1, "", "R", yp), (2, "", "R", yg2)], title_at=(20, 331))
    S.text(23, yp, "+12V", 1.3, TXT, "r")
    S.text(23, yg2, "GND", 1.3, TXT, "r")
    S.text(20, 335, "12 V DC in", 1.5, black, "c")
    S.fuse_h("F1", D.COMPS["F1"].value, 34, 50, yp)
    S.pw(("J1", 1), b=("F1", 1))
    S.diode("D1", D.COMPS["D1"].value, 58, 72, y=yp, kind="S", sub="reverse polarity")
    S.pw(("F1", 2), b=("D1", 1))
    S.cap_v("C1", D.COMPS["C1"].value, 84, yp, yg2, top_pin=2, plus=True)
    S.diode("D2", D.COMPS["D2"].value, yg2, yp, x=100, kind="Z", vertical=True, sub="TVS")
    S.ic("U7", D.COMPS["U7"].value, 106, 293, 132, 311,
         [(1, "VIN", "L", yp), (2, "GND", "B", 119.0), (3, "VOUT", "R", yp)], name_size=1.4,
         title_at=(119, 303.0))
    S.text(119, 291, "5 V switching regulator", 1.4, GREY, "c")
    S.pw(("D1", 2), b=("U7", 1))
    S.pw(("U7", 2), (119, yg2))
    S.cap_v("C3", D.COMPS["C3"].value, 155, yp, yg2, top_pin=1)
    S.pw(("U7", 3), b=("C3", 1))
    S.pw(("J1", 2), b=("C3", 2))
    # +12V up to J4 VIN
    S.pw(("J4", 3), (122, 50), (122, 282), (92, 282), (92, yp))
    S.text(123, 70, "+12V", 1.6, NETC, "l")

    # ---------------- net names (annotation only)
    ann = [("HV  (~180 V)", X0 + 90, Y_HV - 1.0, HVW), ("+5V", X0 + CW + 64, Y_5A - 0.8, NETC),
           ("GND", X0 + CW + 64, Y_GA - 0.8, NETC), ("+5V", 300, Y_5B - 0.8, NETC),
           ("GND", 300, Y_GB - 0.8, NETC), ("CLK", 125, Y_CLK - 0.8, NETC), ("CLKB", xr1 + 19, Y_CLKB - 0.8, NETC),
           ("SER1", sr_bot["U2"][14] + 2, Y_S1 - 0.8, NETC), ("SER2", sr_bot["U1"][14] + 2, Y_S2 - 0.8, NETC),
           ("SER0B", 125, Y_S0 - 0.8, NETC), ("+5V", X0 + 5 * CW + 31, Y_5C - 0.8, NETC),
           ("GND", X0 + 5 * CW + 30, Y_GC - 0.8, NETC), ("LDA0", 125, 237.2, NETC), ("3V3", 50, 111.2, NETC),
           ("SDA", 84, ysda - 0.8, NETC), ("SCL", 84, yscl - 0.8, NETC), ("GPS_TX", 41, 117, NETC),
           ("LSA", 37, 200, NETC), ("+12V", 76, yp - 0.8, NETC), ("+5V", 143, yp - 0.8, NETC),
           ("GND", 60, yg2 - 0.8, NETC), ("VIN_RAW", 28.5, yp - 0.8, NETC), ("SER0", 92, ys0 - 0.8, NETC),
           ("CLK", 92, yclk - 0.8, NETC), ("5V_ESP", 86, y5 - 0.8, NETC)]
    for k in range(1, 6):
        ann.append(("LDA%d" % k, X0 + (k - 1) * CW + 57, 247.2, NETC))
    for k in range(6):
        cx = X0 + k * CW
        ann.append(("ANODE%d" % (k + 1), cx + 37, Y_TUBE0 - 4.2, HVW))
    for s, x, y, col in ann:
        S.text(x, y, s, 1.5, col)
    return S


def frame(S, n_nets, n_parts, ok):
    c = S
    c.rect(6, 6, PW - 6, PH - 6, col=black, w=0.5)
    x1, y1, x2, y2 = PW - 200, PH - 44, PW - 6, PH - 6
    c.rect(x1, y1, x2, y2, col=black, w=0.4)
    c.line(x1, y1 + 12, x2, y1 + 12, col=black, w=0.3)
    c.text(x1 + 3, y1 + 6, "IN-18 x6 NIXIE CLOCK, ESP32-C3 - WIRED SCHEMATIC", 4.2, black, bold=True)
    c.text(x1 + 3, y1 + 17, "Design set %s (%s). Generated by tools/clock_schematic_wired.py from the "
           "clock_design.py netlist (same netlist as the PCB)." % (D.SET or "main", "KiCadPro10" if D.SET == "pro10"
                                                                  else D.SET), 1.8, black)
    c.text(x1 + 3, y1 + 21, "Every connection is a drawn wire; net names are annotation only. Checked automatically: "
           "%d nets, %d parts, %s." % (n_nets, n_parts, "0 shorts, 0 open nets" if ok else "ERRORS - see console"), 1.8, black)
    c.text(x1 + 3, y1 + 25, "Dot = junction; crossing wires without a dot are NOT connected. Grey number at a pin = "
           "pin/pad number (IN-18: tube pin 1-14, RSh31).", 1.8, black)
    c.text(x1 + 3, y1 + 29, "Dashed = off-board module / cable. Red = HV (~180 V DC). Cathode order: driver output "
           "Q0..Q9 left to right; digit in the tube.", 1.8, black)
    c.text(x1 + 3, y1 + 33, "Driver outputs are wired to the digit the PCB fan map gives (CATHODE_MAP, "
           "firmware/display_map.h), so they are not 0->0.", 1.8, black)
    c.text(x2 - 3, y2 - 3, "A2  sheet 1/1  2026-12-21", 1.8, black, "r")
    # notes block
    nx, ny = 175, PH - 44
    notes = ["NOTES",
             "Power: 12 V DC on J1 -> F1 -> D1 (reverse polarity) -> +12V; D2 TVS and C1 at +12V. U7 makes +5V for the",
             "logic, drivers and LEDs; +12V also feeds the HV module on J4. HV from J5 feeds the six anode resistors.",
             "ESP32-C3: 5V pin fed from +5V through D3 (USB-C on the module can be plugged in while the clock runs).",
             "74HCT595 chain: ESP SER -> RS1 -> U3 -> U2 -> U1 (Q7' -> SER); CLK drives SRCLK and RCLK together",
             "(U1 direct, U2/U3 through RC1). /OE = GND, /MR = +5V. Each 595 drives two K155ID1 (BCD A-D).",
             "WS2812D-F5: data from ESP through Q3 (inverting) with R7 pull-up to 5 V, LED1 -> LED6 chained."]
    for i, s in enumerate(notes):
        S.text(nx, ny + 4 + i * 3.6, s, 1.9 if i else 2.2, black, bold=(i == 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="output")
    ap.add_argument("--name", default="IN18_ESP32_Schematic_wired.pdf")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    path = os.path.join(a.outdir, a.name)
    S = build(path)
    errors, dots, wgroup, n_nets = S.verify()
    for e in errors:
        print("ERROR", e)
    S.draw_wires(dots, wgroup)
    frame(S, n_nets, len([r for r in D.COMPS if D.COMPS[r].pads]), not errors)
    S.c.showPage()
    S.c.save()
    print("written %s: %d wires, %d junctions, %d nets, %d errors" % (path, len(S.wires), len(dots), n_nets, len(errors)))
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()

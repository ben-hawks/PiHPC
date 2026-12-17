#!/usr/bin/env python3
"""Draw the PiHPC packing diagrams and the printable case cards.

    python3 docs/packing/build.py            # SVGs + cards.html
    python3 docs/packing/build.py --pdf      # also cards.pdf (needs Playwright + Chromium)

Every size is in inches, top view, looking down into the open base with the
hinge (back) at the top of the drawing. Sizes are taken from the BOM; the ones
marked "about" are typical for that kind of part, so check yours before
cutting foam or drilling the plate.
"""
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "hardware", "plate"))
import plate as PLATE  # noqa: E402  (part positions are shared with the laser-cut plate)
S = 30  # pixels per inch in the SVGs

COL = {
    "compute": ("#d6e6f7", "#2f6aa8"),
    "network": ("#d9efdc", "#2e7d43"),
    "power": ("#fbe4c8", "#b5651d"),
    "storage": ("#e8e2f6", "#6a4fb0"),
    "cable": ("#eeeeee", "#6b7280"),
    "console": ("#f6dde6", "#a33b63"),
    "user": ("#d2f1ee", "#0f766e"),
    "keepclear": ("#ffffff", "#9ca3af"),
}
LEGEND = [("compute", "Pi boards"), ("network", "Cluster network"), ("user", "Attendee network (blue cables)"),
          ("power", "Power"),
          ("storage", "Storage"), ("console", "Console / demo"), ("cable", "Cables and tools")]


def esc(t):
    return html.escape(str(t), quote=True)


class Svg:
    def __init__(self, w_in, h_in, pad=1.2, top=1.0, bottom=1.6):
        self.pad, self.top = pad, top
        self.w = (w_in + 2 * pad) * S
        self.h = (h_in + bottom + top) * S
        self.parts = []

    def X(self, x):
        return (x + self.pad) * S

    def Y(self, y):
        return (y + self.top) * S

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, t, size=12, anchor="middle", weight="normal", color="#1f2933", px=False):
        X, Y = (x, y) if px else (self.X(x), self.Y(y))
        self.add(f'<text x="{X:.1f}" y="{Y:.1f}" font-size="{size}" text-anchor="{anchor}" '
                 f'font-weight="{weight}" fill="{color}">{esc(t)}</text>')

    def rect(self, x, y, w, h, kind, label=None, sub=None, num=None, dash=False, r=4):
        fill, stroke = COL[kind]
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.add(f'<rect x="{self.X(x):.1f}" y="{self.Y(y):.1f}" width="{w*S:.1f}" height="{h*S:.1f}" '
                 f'rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>')
        cx, cy = x + w / 2, y + h / 2
        lines = [label] if label else []
        if sub:
            lines += sub if isinstance(sub, list) else [sub]
        size = 12 if min(w, h) >= 2.0 else 10
        y0 = cy - (len(lines) - 1) * (size + 2) / 2 / S
        for i, t in enumerate(lines):
            self.text(cx, y0 + i * (size + 2) / S + 4 / S, t, size=size if i else size + 1,
                      weight="bold" if i == 0 else "normal")
        if num is not None:
            self.badge(x + 0.28, y + 0.28, num)

    def circle(self, cx, cy, r, kind, label, sub=None, num=None):
        fill, stroke = COL[kind]
        self.add(f'<circle cx="{self.X(cx):.1f}" cy="{self.Y(cy):.1f}" r="{r*S:.1f}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="1.5"/>')
        self.text(cx, cy, label, size=13, weight="bold")
        if sub:
            self.text(cx, cy + 0.55, sub, size=11)
        if num is not None:
            self.badge(cx - r * 0.72, cy - r * 0.72, num)

    def badge(self, x, y, n):
        self.add(f'<circle cx="{self.X(x):.1f}" cy="{self.Y(y):.1f}" r="10" fill="#1f2933"/>')
        self.add(f'<text x="{self.X(x):.1f}" y="{self.Y(y)+4:.1f}" font-size="11" text-anchor="middle" '
                 f'font-weight="bold" fill="#ffffff">{n}</text>')

    def case(self, w, h, title, note):
        self.add(f'<rect x="{self.X(0)-8:.1f}" y="{self.Y(0)-8:.1f}" width="{w*S+16:.1f}" height="{h*S+16:.1f}" '
                 f'rx="14" fill="#3b4048"/>')
        self.add(f'<rect x="{self.X(0):.1f}" y="{self.Y(0):.1f}" width="{w*S:.1f}" height="{h*S:.1f}" '
                 f'rx="8" fill="#f4f5f7" stroke="#3b4048"/>')
        self.text(0, -0.45, title, size=17, anchor="start", weight="bold")
        self.text(w, -0.45, note, size=12, anchor="end", color="#4b5563")
        if w > 25:
            self.text(w / 2, -0.45, "HINGE (back)", size=11, color="#6b7280")
        self.text(w / 2, h + 0.62, "LATCHES (front)  ·  handle and wheels on the right" if w > 25
                  else "LATCHES (front)  ·  hinge at the top of the drawing", size=10, color="#6b7280")
        self.dim(0, h + 1.3, w, f"{w:g} in interior")

    def dim(self, x, y, w, label):
        X0, X1, Y = self.X(x), self.X(x + w), self.Y(y)
        self.add(f'<path d="M{X0:.1f},{Y:.1f} H{X1:.1f} M{X0:.1f},{Y-5:.1f} v10 M{X1:.1f},{Y-5:.1f} v10" '
                 f'stroke="#6b7280" fill="none"/>')
        self.text(x + w / 2, y - 0.2, label, size=10, color="#4b5563")

    def legend(self, x, y, keys=None):
        keys = keys or [k for k, _ in LEGEND]
        cx = x
        for k, name in LEGEND:
            if k not in keys:
                continue
            fill, stroke = COL[k]
            self.add(f'<rect x="{self.X(cx):.1f}" y="{self.Y(y)-10:.1f}" width="14" height="14" rx="3" '
                     f'fill="{fill}" stroke="{stroke}"/>')
            self.text(cx + 0.62, y + 0.02, name, size=11, anchor="start", color="#374151")
            cx += 0.62 + len(name) * 0.2 + 0.5

    def done(self, path):
        body = "\n".join(self.parts)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w:.0f} {self.h:.0f}" '
               f'width="{self.w:.0f}" height="{self.h:.0f}" font-family="Helvetica, Arial, sans-serif">\n'
               f'<rect width="100%" height="100%" fill="#ffffff"/>\n{body}\n</svg>\n')
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        return svg


# ---------------------------------------------------------------- compute case
# Verified sizes (manufacturer specs, checked 2026-12-16):
#   Pelican 1615 Air interior 29.59 x 15.50 x 9.38 in: base 7.38, lid 2.00
#   TP-Link TL-SG2218 / SG2218 440 x 180 x 44 mm (17.32 x 7.09 x 1.73 in), internal AC supply
#   Anker A2123 99 x 70 x 26 mm (3.90 x 2.76 x 1.02 in), C7 figure-8 cord
#   Printed 4-blade rack (hardware/3d) 71.5 x 126 x 111 mm, blade tabs to 120 mm; + 25 mm fan
CW, CH = 29.59, 15.5
BASE, LID = 7.38, 2.00
RACK_L, RACK_D, RACK_H = 4.96, 2.81, 4.72      # one rack module: length, depth, height with tabs
FAN_D = 1.0                                   # 80 mm fan + guard behind each rack
SW_L, SW_D, SW_H = 17.32, 7.09, 1.73
CHG_L, CHG_D = 3.90, 2.76

CASES = {
    "A": {"racks": [["nid0001", "nid0002", "nid0003", "login01"],
                    ["nid0004", "nid0005", "nid0006", "nid0007"],
                    ["nid0008", "nid0009", "nid0010", "nid0011"],
                    ["nid0012", "nid0013", "nid0014", "login02"]],
          "ports": ["ports 1-16: boards in stack order",
                    "SFP 17 (RJ45 module): uplink to core port 1"]},
    "B": {"racks": [["nid0015", "nid0016", "nid0017", "nid0018"],
                    ["nid0019", "nid0020", "nid0021", "nid0022"],
                    ["nid0023", "nid0024", "nid0025", "nid0026"],
                    ["nid0027", "nid0028", "(hot spare)", "(hot spare)"]],
          "ports": ["ports 1-15: boards in stack order", "16: uplink to core port 2"]},
}


STACK_W, STACK_D, STACK_H = 2.83, 3.94, 4.72   # GeeekPi 4-layer stack: 72 x 100 x 120 mm (vendor spec)
STACK_PITCH = PLATE.STACK_PITCH                  # stack + room for the micro-USB/HDMI plugs beside it
STACK_X0 = PLATE.STACK_X0
STACK_Y0 = PLATE.STACK_CY_IN - STACK_D / 2       # stack centred on its printed base
BASE_W_IN = PLATE.BASE_W / 25.4                  # printed stack base with its bolt flanges
BASE_L_IN = (PLATE.BASE_L + 2 * PLATE.BASE_FLANGE) / 25.4


def compute_case(letter, variant="stacks"):
    c = CASES[letter]
    s = Svg(CW, CH, top=1.3, bottom=2.4)
    s.case(CW, CH, f"PiHPC compute case {letter} · Pelican 1615 Air" if variant == "stacks"
           else "Option: printed blade racks", "top view of the base, lid open")
    s.rect(0.3, 0.3, CW - 0.6, CH - 0.6, "keepclear", dash=True)
    s.badge(20.8, 0.32, 1)   # the dashed outline is the mounting plate
    if variant == "stacks":
        for i, nodes in enumerate(c["racks"]):
            x = STACK_X0 + i * STACK_PITCH
            # printed stack base (130.8 x 78.8 mm with its bolt flanges), drawn under the stack
            s.rect(x + STACK_W / 2 - BASE_W_IN / 2, PLATE.STACK_CY_IN - BASE_L_IN / 2, BASE_W_IN, BASE_L_IN,
                   "cable", None, dash=True)
            s.rect(x, STACK_Y0, STACK_W, STACK_D, "compute", f"Stack {i+1}",
                   [f"4 {nodes[3]}", f"3 {nodes[2]}", f"2 {nodes[1]}", f"1 {nodes[0]}"],
                   num=2 if i == 0 else None)
        s.text(STACK_X0 + 2 * STACK_PITCH, 6.22, "Ethernet faces the switch · "
               "power and HDMI plugs go in the gaps between stacks", size=10, color="#374151")
        s.text(STACK_X0 + 2 * STACK_PITCH, 6.6, "layer 1 = bottom of the stack · "
               "dashed outline = printed stack base", size=10, color="#6b7280")
        s.rect(16.6, 0.5, 4.0, 5.1, "keepclear", "Keep clear", ["airflow and", "finger room"], dash=True)
    else:
        y0 = 0.4 + FAN_D
        for i, nodes in enumerate(c["racks"]):
            x = 0.6 + i * RACK_L
            s.rect(x + 0.5, 0.4, RACK_L - 1.0, FAN_D, "keepclear", None, None, dash=True)
            s.text(x + RACK_L / 2, 0.4 + FAN_D / 2 + 0.12, "80 mm fan", size=9, color="#6b7280")
            s.rect(x, y0, RACK_L, RACK_D, "compute", f"Rack {i+1}",
                   [" · ".join(nodes[:2]), " · ".join(nodes[2:])], num=2 if i == 0 else None)
        s.text(0.6 + 2 * RACK_L, y0 + RACK_D + 0.42, "power and HDMI plugs face the front · "
               "Ethernet leaves the top with 90° plugs", size=10, color="#374151")
    s.rect(PLATE.SW_X_IN, PLATE.SW_Y_IN, SW_L, SW_D, "network", "Cabinet switch", ["SG2218 (or TL-SG2218), 440 x 180 x 44 mm",
           *c["ports"], "4 printed corner clamps"], num=3)
    for i, chg in enumerate(PLATE.CHG):
        s.rect(*chg, "power", f"Charger {i+1}",
               ["Anker 60 W", ["S1 + S2 low", "S2 high + S3", "S4"][i]], num=4 if i == 0 else None)
    s.rect(*PLATE.STRIP, "power", "Strip", ["6 outlet", "", "3 chargers", "+ switch", "", "2 free"], num=5)
    s.rect(*PLATE.CABLE_WELL, "cable", "Cable well", ["strip's mains cord, coiled", "3 m Cat6 uplink",
           *(["2 blue 3 m: login01/02 → user switch"] if letter == "A" else []),
           "2 spare patch + 2 micro-USB"], num=6)
    s.legend(0, CH + 2.0, ["compute", "network", "power", "cable"])
    return s


def compute_elevation():
    w, h = CW, BASE + LID
    s = Svg(w, h, top=1.0, bottom=1.4)
    s.add(f'<rect x="{s.X(0)-8:.1f}" y="{s.Y(0)-8:.1f}" width="{w*S+16:.1f}" height="{h*S+16:.1f}" '
          f'rx="14" fill="#3b4048"/>')
    s.add(f'<rect x="{s.X(0):.1f}" y="{s.Y(0):.1f}" width="{w*S:.1f}" height="{h*S:.1f}" rx="8" fill="#f4f5f7"/>')
    s.text(0, -0.45, "Side view from the front (compute case)", size=15, anchor="start", weight="bold")
    s.text(w, -0.45, f"lid {LID:.2f} in + base {BASE:.2f} in (Pelican spec)", size=12, anchor="end", color="#4b5563")
    s.rect(0.2, 0.2, w - 0.4, LID - 0.4, "keepclear", "Lid foam (convoluted)", None, dash=True)
    s.add(f'<path d="M{s.X(0):.1f},{s.Y(LID):.1f} H{s.X(w):.1f}" stroke="#3b4048" stroke-width="2" '
          f'stroke-dasharray="10 5"/>')
    floor = h
    s.rect(0.0, floor - 1.0, w, 1.0, "keepclear", "Bottom foam, 1 in", None)
    s.rect(0.3, floor - 1.25, w - 0.6, 0.25, "cable", None)
    top = floor - 1.25
    for i in range(4):
        x = STACK_X0 + i * STACK_PITCH
        s.rect(x, top - STACK_H - 0.16, STACK_W, STACK_H, "compute", f"Stack {i+1}", ["4 layers", "4.72 in"])
        s.rect(x - 0.12, top - 0.16, STACK_W + 0.24, 0.16, "cable", None)
    s.text(16.0, top - STACK_H - 0.4, "printed stack base under each stack, strap over the top",
           size=10, color="#374151")
    s.rect(21.0, top - 1.02, CHG_L, 1.02, "power", "Charger", None)
    s.rect(26.9, top - 1.6, 2.2, 1.6, "power", "Strip", None)
    gap = BASE - 1.25 - 0.16 - STACK_H
    s.text(w - 0.4, LID + 0.45, f"{gap:.2f} in spare under the base rim", size=11, anchor="end",
           color="#b42318", weight="bold")
    s.text(0, h + 0.65, "Mounting plate: laser-cut 2.3-2.5 mm aluminium (hardware/plate) or 3/16 in ABS, on 1 in of foam. "
           "The switch (1.73 in) sits in front of the stacks and is not in this section.",
           size=11, anchor="start", color="#374151")
    s.text(0, h + 1.05, "Stack 72 x 100 x 120 mm (vendor spec); case depths from Pelican. "
           "Nothing rises above the base, so the lid closes on air.", size=11, anchor="start",
           color="#374151")
    return s


# ---------------------------------------------------------------- service case
# Pelican 1615 Air, same shell as the compute cases: interior 29.59 x 15.50, base 7.38, lid 2.00.
# Layer 1 takes the bottom 5.2 in of the base, the lift-out tray the top 2.2 in.
SW, SH = CW, CH


def service_layer(n):
    s = Svg(SW, SH, top=1.3, bottom=2.4)
    if n == 1:
        s.case(SW, SH, "Service case · layer 1 (bottom, 5.2 in)", "Pelican 1615 Air, pick-and-pluck foam")
        s.circle(4.3, 4.3, 3.65, "power", "Extension cord", "25 ft, 14 AWG", num=1)
        s.circle(12.1, 4.3, 3.65, "user", "Cat6 50 ft", "blue · 2 stacked", num=2)
        s.circle(19.9, 4.3, 3.65, "user", "Cat6 50 ft", "blue · 2 stacked")
        s.rect(24.0, 0.6, 5.0, 3.5, "console", "Gamepad 1", None, num=3)
        s.rect(24.0, 4.4, 5.0, 3.5, "console", "Gamepad 2", None)
        s.rect(0.6, 8.6, 11.5, 2.2, "power", "Power strip (service)", "head PSU · both switches · monitor PD", num=4)
        s.rect(0.6, 11.0, 11.5, 4.1, "user", "Table kit", ["4 TL-SG108, stacked flat (6.2 x 4.0 in)", "4 x 9 V adapters",
               "4 x USB-C PD 9 V barrel cords"], num=5)
        s.rect(12.6, 8.6, 5.4, 6.3, "compute", "Spares box", ["1 Pi 3B (bagged)", "printed SD box (8)", "3 micro-USB"], num=6)
        s.rect(18.4, 8.6, 5.2, 6.3, "user", "Table cables", ["28 x 2 m blue, slim", "velcro bundles", "of 7"], num=7)
        s.rect(24.0, 8.6, 5.0, 6.3, "user", "Loaner kit", ["6 USB-C Ethernet", "1 spare AX88179", "1 spare SFP", "module"], num=8)
        s.legend(0, SH + 2.0, ["compute", "power", "user", "console"])
    elif n == 2:
        s.case(SW, SH, "Service case · layer 2 (lift-out tray, 2.2 in)", "lift out by the tabs to reach layer 1")
        s.rect(0.6, 0.6, 7.8, 4.0, "compute", None, num=9)
        s.text(4.5, 1.12, "Head module (one velcro plate)", size=11, weight="bold")
        s.rect(0.9, 1.35, 4.6, 2.6, "compute", "head01", ["Pi 4 + RTC HAT", "+ USB-Eth (eth1)"])
        s.rect(5.75, 1.6, 2.56, 1.97, "storage", "SSD", "X9 1 TB")
        s.rect(8.8, 0.6, 6.2, 4.0, "network", "Core switch", ["TL-SG108E · grey cables", "1 cab A  2 cab B  3 head01",
               "4 admin laptop  5 spare"], num=10)
        s.rect(15.4, 0.6, 6.2, 4.0, "user", "User switch", ["TL-SG108 · blue cables", "1 head01  2 login01",
               "3 login02  4-7 tables"], num=11)
        s.rect(22.0, 0.6, 3.5, 4.0, "power", "Pi 4 PSU", "15 W USB-C", num=12)
        s.rect(25.8, 0.6, 3.2, 4.0, "power", "PD 30 W", "monitor")
        s.rect(0.6, 5.0, 11.0, 4.3, "console", "Keyboard", "compact USB", num=13)
        s.rect(11.9, 5.0, 3.2, 5.6, "cable", "Pouch", ["HDMI x2", "micro-HDMI", "mouse", "router*"], num=14)
        s.rect(15.4, 5.0, 4.4, 5.6, "cable", "Tool roll", ["screwdrivers", "power meter", "serial x2", "SD reader x2",
               "screws, velcro", "gaffer tape"], num=15)
        s.rect(20.2, 5.0, 8.8, 4.3, "cable", "Cat6 3 m", ["3 grey: head01, admin laptop,", "spare (uplinks: cable wells)",
               "1 blue: head01 → user switch"], num=16)
        s.rect(0.6, 9.7, 11.0, 5.2, "cable", "Sign folder", ["quick-start cards, one per seat",
               "fingerprint sign (print before you go)", "table numbers 1-4"], num=17)
        s.rect(11.9, 11.0, 17.1, 3.9, "keepclear", "Free", "small items only (17 x 3.9 in)", dash=True)
        s.text(20.2, 10.4, "* travel router only for gateway or flat mode", size=10, anchor="start", color="#6b7280")
        s.legend(0, SH + 2.0, ["compute", "network", "user", "power", "storage", "console", "cable"])
    else:
        s.case(SW, SH, "Service case · lid (2.0 in)", "monitor rides in the lid foam")
        s.rect(7.75, 3.6, 14.04, 8.28, "console", "Portable monitor", ["MSI PRO MP165 E6, 14.04 x 8.28 x 0.55 in",
               "in its sleeve, screen faces the lid,", "strap across the cut-out"], num=18)
        s.rect(0.4, 0.4, 2.2, 14.7, "cable", None, dash=True)
        s.text(1.5, 7.8, "cards", size=11, color="#6b7280")
        s.legend(0, SH + 2.0, ["console", "cable"])
    return s


# ---------------------------------------------------------------- booth layout
def booth():
    w, h = 30.0, 19.2
    s = Svg(w, h, top=1.0)
    s.text(0, -0.45, "At the booth: power and the two networks", size=17, anchor="start", weight="bold")

    def box(x, y, bw, bh, kind, title, lines):
        s.rect(x, y, bw, bh, kind, title, lines)

    def wire(points, color, dash=False, label=None, lx=None, ly=None):
        d = "M" + " L".join(f"{s.X(px):.1f},{s.Y(py):.1f}" for px, py in points)
        da = ' stroke-dasharray="8 5"' if dash else ""
        s.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3"{da}/>')
        if label:
            s.text(lx, ly, label, size=10, color=color, weight="bold")

    orange, green, blue, purple = "#b5651d", "#2e7d43", "#0f766e", "#a33b63"
    box(0.3, 5.6, 3.4, 2.4, "power", "Venue", ["3 outlets", "or a quad box"])
    box(4.4, 5.6, 4.2, 2.4, "power", "Extension", ["25 ft, only if", "venue allows"])
    box(11.0, 0.3, 8.0, 4.0, "compute", "Compute case A", ["16 boards, strip + switch inside",
        "login01 = stack 1, layer 4", "login02 = stack 4, layer 4"])
    box(11.0, 5.0, 8.0, 4.0, "network", "Service case", ["head01, core + user switch,", "monitor, own power strip"])
    box(11.0, 9.7, 8.0, 4.0, "compute", "Compute case B", ["14 boards + 2 hot spares", "strip + switch inside"])
    box(22.5, 0.3, 7.1, 2.8, "console", "Kiosk monitor", ["SPH / PiBrot demos", "+ 2 gamepads"])
    box(22.5, 3.8, 7.1, 2.8, "cable", "Admin laptop", ["core switch port 4", "ssh / portal"])
    box(22.5, 7.2, 7.1, 2.6, "cable", "Venue network", ["only in gateway mode"])
    box(22.5, 10.7, 7.1, 3.0, "user", "User switch", ["TL-SG108, in front of", "the service case"])
    # mains
    wire([(3.7, 6.8), (4.4, 6.8)], orange)
    wire([(8.6, 6.2), (10.0, 6.2), (10.0, 2.0), (11.0, 2.0)], orange, label="mains", lx=9.3, ly=4.0)
    wire([(8.6, 6.8), (11.0, 6.8)], orange)
    wire([(8.6, 7.4), (10.0, 7.4), (10.0, 11.8), (11.0, 11.8)], orange)
    # cluster network (grey cables)
    wire([(15.0, 4.3), (15.0, 5.0)], green, label="SFP 17 → core 1", lx=17.1, ly=4.8)
    wire([(15.0, 9.7), (15.0, 9.0)], green, label="port 16 → core 2", lx=17.1, ly=9.5)
    wire([(19.0, 5.6), (22.5, 5.6)], green, label="core 4", lx=20.7, ly=5.4)
    wire([(19.0, 7.6), (22.5, 7.6)], green, dash=True)
    wire([(19.0, 1.4), (22.5, 1.4)], purple, label="HDMI 1 m", lx=20.7, ly=1.2)
    # attendee network (blue cables)
    wire([(19.0, 3.2), (21.4, 3.2), (21.4, 11.6), (22.5, 11.6)], blue)
    s.text(20.3, 2.95, "login01 + 02", size=10, color=blue, weight="bold")
    wire([(19.0, 8.6), (20.4, 8.6), (20.4, 12.8), (22.5, 12.8)], blue, label="head01 eth1", lx=21.45, ly=13.4)
    tables = [0.3, 7.7, 15.1, 22.5]
    wire([(26.0, 13.7), (26.0, 14.9), (3.85, 14.9), (3.85, 15.7)], blue)
    for tx in tables[1:]:
        wire([(tx + 3.55, 14.9), (tx + 3.55, 15.7)], blue)
    s.text(13.0, 14.7, "50 ft blue runs to the tables, taped down", size=11, color=blue, weight="bold")
    for i, tx in enumerate(tables):
        box(tx, 15.7, 7.1, 3.2, "user", f"Table {i+1}", ["TL-SG108: 1 uplink + 7 seats",
            "laptops: Wi-Fi stays on", "for the internet"])
    notes = [("Two networks, never joined:", True), ("green = cluster (core switch),", False),
             ("blue = attendees (user switch).", False), ("No cable between the two switches.", True),
             ("No venue network needed.", False), ("Peak draw about 180 W.", False),
             ("Run with the lids open.", True)]
    for i, (t, bold) in enumerate(notes):
        s.text(0.3, 9.4 + i * 0.5, t, size=12, anchor="start", weight="bold" if bold else "normal")
    s.text(0.3, 13.2, "Lines: ", size=11, anchor="start", color="#374151")
    s.text(1.4, 13.2, "mains", size=11, anchor="start", color=orange, weight="bold")
    s.text(2.7, 13.2, "cluster", size=11, anchor="start", color=green, weight="bold")
    s.text(4.2, 13.2, "attendee", size=11, anchor="start", color=blue, weight="bold")
    s.text(6.0, 13.2, "HDMI", size=11, anchor="start", color=purple, weight="bold")
    s.text(0.3, 13.7, "dashed = optional", size=11, anchor="start", color="#374151")
    return s


# ---------------------------------------------------------------- cards
CARD_CSS = """
@page { size: 11in 8.5in; margin: 0.35in; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, sans-serif; color: #1f2933; margin: 0; }
.card { page-break-after: always; height: 7.8in; display: grid; grid-template-columns: 6.9in 3.3in;
        gap: 0.2in; }
.card:last-child { page-break-after: auto; }
h1 { font-size: 20px; margin: 0 0 4px; } h2 { font-size: 13px; margin: 10px 0 4px; text-transform: uppercase;
     letter-spacing: .04em; color: #4b5563; }
.fig img { width: 100%; display: block; margin-bottom: 6px; }
.fig.two img { height: 3.45in; width: auto; max-width: 100%; margin: 0 auto 6px; }
ol, ul { margin: 0; padding-left: 18px; font-size: 11px; line-height: 1.32; }
ul.check { list-style: none; padding-left: 0; } ul.check li::before { content: "\\2610  "; }
.tag { font-size: 11px; color: #4b5563; }
.warn { border: 2px solid #b42318; border-radius: 6px; padding: 6px 8px; font-size: 11.5px; margin-top: 8px; }
"""


def card(title, tag, figs, contents, setup, repack, warn, cls=""):
    imgs = "".join(f'<img src="{f}" alt="">' for f in figs)
    li = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)
    rp = f'<h2>Repack</h2><ol>{li(repack)}</ol>' if repack else ""
    return (f'<section class="card"><div class="fig {cls}"><h1>{esc(title)}</h1><div class="tag">{esc(tag)}</div>'
            f'{imgs}</div><div><h2>Contents (numbers on the drawing)</h2><ul class="check">{li(contents)}</ul>'
            f'<h2>Unpack and set up</h2><ol>{li(setup)}</ol>{rp}'
            f'<div class="warn">{esc(warn)}</div></div></section>')


def cards_html():
    a_contents = ["1  Mounting plate (stays bolted in)",
                  "2  4 stacks on printed bases: nid0001-nid0014, login01, login02",
                  "3  Cabinet switch TL-SG2218 + RJ45 SFP module in slot 17", "4  3 USB chargers",
                  "5  Power strip", "6  Cable well: mains cord, 3 m uplink, 2 blue 3 m, spares"]
    b_contents = ["1  Mounting plate (stays bolted in)", "2  4 stacks on printed bases: nid0015-nid0028 + 2 hot spares",
                  "3  Cabinet switch TL-SG2218", "4  3 USB chargers", "5  Power strip",
                  "6  Cable well: mains cord, 3 m uplink, spares"]

    def compute_setup(letter):
        up = ("Plug the grey uplink into the SFP module in slot 17, other end to core switch port 1."
              if letter == "A" else "Plug the grey uplink into switch port 16, other end to core switch port 2.")
        steps = ["Lay the case flat, latches toward you, and open the lid fully.",
                 "Check each stack strap is tight and every cable is still seated.",
                 "Take the mains cord and the cables out of the cable well.", up]
        if letter == "A":
            steps.append("Blue cables: login01's and login02's USB-Ethernet adapters (layer 4 of stacks 1 and 4) "
                         "to user switch ports 2 and 3.")
        steps += ["Leave the strip switched off. Plug its cord into a venue outlet.",
                  "Wait until the service case is up (head01 first), then switch this strip on.",
                  "Check every node shows a green ACT flash and a lit switch port."]
        return steps
    compute_repack = ["From the admin laptop: scontrol update nodename=ALL state=down reason=packing, then "
                      "ansible compute:login -b -m community.general.shutdown (never all: that stops head01 first).",
                      "Wait 30 s after the last green light stops, then switch the strip off.",
                      "Unplug the cables and coil them with the mains cord into the cable well.",
                      "Straps tight on all four stacks, USB-Ethernet adapters tied down, inspectors' note on top.",
                      "Tick the contents list; close the lid; lock both latches. Weigh it: under 47 lb."]
    tray_contents = ["9  Head module: head01 + RTC HAT, SSD, USB-Eth (eth1); travels in your carry-on", "10  Core switch TL-SG108E (grey)",
                     "11  User switch TL-SG108 (blue)", "12  Pi 4 PSU and USB-C PD charger (monitor)",
                     "13  Keyboard", "14  Cable pouch: HDMI, mouse", "15  Tool roll, gaffer tape",
                     "16  Cat6 3 m: 3 grey, 1 blue", "17  Sign folder: quick-start cards, fingerprint sign",
                     "18  Portable monitor (lid)"]
    tray_setup = ["Open the case, take the monitor from the lid and the tray out.",
                  "Put the head module back on the tray (it travelled in your carry-on).",
                  "Plug the three case strips (A, B, service) into the venue's outlets; the extension cord only where the venue allows it.",
                  "Service strip: Pi 4 PSU, core switch, user switch, USB-C PD charger for the monitor.",
                  "Core switch (grey): 1 cab A, 2 cab B, 3 head01, 4 admin laptop.",
                  "User switch (blue): 1 head01's USB-Ethernet; 2-3 login01/02 from case A; 4-7 tables.",
                  "Power head01 first. Wait about 2 minutes: LDAP, NFS and Slurm must be up.",
                  "Then switch on the compute strips (A, then B).",
                  "Monitor and gamepads to login01 (stack 1, layer 4, case A) for the kiosk.",
                  "Check from the admin laptop: sinfo shows nodes idle; https://portal loads."]
    tray_repack = ["Power down compute cases first, head01 last (sudo poweroff).",
                   "Layer 1 first (other card), then the tray: switches, PSUs, keyboard, pouch, tool roll, "
                   "3 m cables, sign folder.",
                   "Head module off the tray and into your carry-on, with the spare CR1220 and any power banks.",
                   "Monitor in its sleeve in the lid, strap across; tick the list; latch. Weigh it: under 47 lb."]
    l1_contents = ["1  Extension cord 25 ft", "2  4 blue Cat6 50 ft (2 coils of 2)", "3  2 gamepads",
                   "4  Service power strip", "5  Table kit: 4 TL-SG108, adapters, USB-C PD barrel cords",
                   "6  Spares box: 1 Pi 3B, SD cards, micro-USB", "7  28 blue 2 m table cables",
                   "8  Loaner kit: 6 USB-C Ethernet, spare AX88179, spare SFP module"]
    l1_setup = ["Tape the fingerprint sign to the front of the service case.",
                "One table switch per table, in the middle; power it from a table outlet "
                "or a USB-C PD power bank (9 V) with the barrel cord.",
                "Run a 50 ft blue cable from each table switch to user switch ports 4-7. "
                "Tape it down across walkways.",
                "Seven blue 2 m cables per table, one per seat; a quick-start card at every seat.",
                "Loaner USB-C Ethernet adapters for laptops without a port: note who has them.",
                "Test one seat: a laptop gets 10.20.0.x, https://portal loads, ssh login works."]
    l1_repack = ["Collect loaner adapters and count them.",
                 "Power banks go to your carry-on, never this case (lithium).",
                 "Coil the 50 ft runs over-under, two per coil, velcro.",
                 "Pack in the numbered spots; the tray goes on top."]
    out = [card("Compute case A", "Pelican 1615 Air · checked bag, about 36 lb packed",
                ["compute-case-a.svg", "compute-case-elevation.svg"], a_contents, compute_setup("A"),
                compute_repack, "Never power a case with the lid closed. Pack only after every node has "
                "shut down: pulling power corrupts SD cards. If the SFP module shows no link, plug "
                "login02's grey cable into core port 5 instead and move the uplink to port 16."),
           card("Compute case B", "Pelican 1615 Air · checked bag, about 36 lb packed",
                ["compute-case-b.svg", "compute-case-elevation.svg"], b_contents, compute_setup("B"),
                compute_repack, "Hot spares in stack 4 are flashed and labelled but not in the inventory. "
                "To swap one in, move the failed board's SD card into it (the card holds its identity)."),
           card("Service case · tray and lid", "Pelican 1615 Air · checked bag, about 42 lb packed",
                ["service-case-lid.svg", "service-case-layer2.svg"],
                tray_contents, tray_setup, tray_repack, "head01 holds every account, home directory and the "
                "cluster CA. The head module comes off the tray and travels in your carry-on, "
                "never in a checked bag. So do the spare CR1220 and any power banks: no lithium cells in checked bags.", cls="two"),
           card("Service case · layer 1 and tables", "under the tray: the attendee network",
                ["service-case-layer1.svg"], l1_contents, l1_setup, l1_repack,
                "The user switch and the core switch never connect to each other. Blue cables go only "
                "to the user switch, grey only to the core switch."),
           card("Booth layout", "power and the two networks at a glance", ["booth-layout.svg"],
                ["Three venue outlets, one per case strip (no daisy-chains)",
                 "Each compute case uplinks to the core switch (grey)",
                 "head01, login01 and login02 also join the user switch (blue)",
                 "Four tables, each with its own switch on a 50 ft run",
                 "Kiosk monitor on login01; admin laptop on core port 4"],
                ["Service case first, then compute cases, then the tables.",
                 "Power-on order: head01, then case A, then case B.",
                 "Shut-down order: case B, case A, head01."],
                ["Every cable back where it came from; tick each case's list."],
                "Isolated mode needs no venue network at all. Attendee laptops keep Wi-Fi for the "
                "internet; the cluster gives them no route out.")]
    return ("<!doctype html><html><head><meta charset='utf-8'><title>PiHPC case cards</title>"
            f"<style>{CARD_CSS}</style></head><body>{''.join(out)}</body></html>")


def main():
    out = {
        "compute-case-a.svg": compute_case("A"),
        "compute-case-b.svg": compute_case("B"),
        "compute-case-elevation.svg": compute_elevation(),
        "compute-case-racks-option.svg": compute_case("A", "racks"),
        "service-case-layer1.svg": service_layer(1),
        "service-case-layer2.svg": service_layer(2),
        "service-case-lid.svg": service_layer(3),
        "booth-layout.svg": booth(),
    }
    for name, svg in out.items():
        svg.done(os.path.join(HERE, name))
    with open(os.path.join(HERE, "cards.html"), "w", encoding="utf-8") as fh:
        fh.write(cards_html())
    if "--pdf" in sys.argv:
        src, dst = os.path.join(HERE, "cards.html"), os.path.join(HERE, "cards.pdf")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:   # fall back to Node's Playwright
            import json
            import subprocess
            js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
                  "const p=await b.newPage();await p.goto('file://'+%s);"
                  "await p.pdf({path:%s,width:'11in',height:'8.5in',printBackground:true,"
                  "preferCSSPageSize:true});await b.close();})();" % (json.dumps(src), json.dumps(dst)))
            subprocess.run(["node", "-e", js], check=True)
        else:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page()
                pg.goto("file://" + src)
                pg.pdf(path=dst, width="11in", height="8.5in", print_background=True,
                       prefer_css_page_size=True)
                b.close()
    print("wrote", ", ".join(sorted(out)), "cards.html" + (" cards.pdf" if "--pdf" in sys.argv else ""))


if __name__ == "__main__":
    main()

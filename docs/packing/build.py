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
    "keepclear": ("#ffffff", "#9ca3af"),
}
LEGEND = [("compute", "Pi boards"), ("network", "Network"), ("power", "Power"),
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
                    ["nid0012", "nid0013", "nid0014", "(empty)"]],
          "uplink": "core port 1"},
    "B": {"racks": [["nid0015", "nid0016", "nid0017", "nid0018"],
                    ["nid0019", "nid0020", "nid0021", "nid0022"],
                    ["nid0023", "nid0024", "nid0025", "nid0026"],
                    ["nid0027", "nid0028", "(hot spare)", "(hot spare)"]],
          "uplink": "core port 2"},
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
           f"ports 1-15: nodes in {'stack' if variant == 'stacks' else 'rack'} order",
           f"16: uplink to {c['uplink']}", "4 printed corner clamps"], num=3)
    for i, chg in enumerate(PLATE.CHG):
        s.rect(*chg, "power", f"Charger {i+1}",
               ["Anker 60 W", ["S1 + S2 low", "S2 high + S3", "S4"][i]], num=4 if i == 0 else None)
    s.rect(*PLATE.STRIP, "power", "Strip", ["6 outlet", "", "3 chargers", "+ switch", "", "2 free"], num=5)
    s.rect(*PLATE.CABLE_WELL, "cable", "Cable well", ["strip's mains cord, coiled",
           "3 m Cat6 uplink", "2 spare patch + 2 micro-USB"], num=6)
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
    s.text(0, h + 0.65, "Mounting plate: laser-cut 2.3-2.5 mm aluminium (hardware/plate) or 1/4 in ABS, on 1 in of foam. "
           "The switch (1.73 in) sits in front of the stacks and is not in this section.",
           size=11, anchor="start", color="#374151")
    s.text(0, h + 1.05, "Stack 72 x 100 x 120 mm (vendor spec); case depths from Pelican. "
           "Nothing rises above the base, so the lid closes on air.", size=11, anchor="start",
           color="#374151")
    return s


# ---------------------------------------------------------------- service case
# Pelican 1535 Air interior 20.39 x 11.20 x 7.21 in: base 5.21, lid 2.00 (Pelican spec sheet)
SW, SH = 20.39, 11.2


def service_layer(n):
    s = Svg(SW, SH, top=1.3, bottom=2.4)
    if n == 1:
        s.case(SW, SH, "Service case · layer 1 (bottom, 3 in foam)", "Pelican 1535 Air, pick-and-pluck foam")
        s.circle(4.35, 4.35, 3.75, "power", "Extension cord", "25 ft, 14 AWG", num=1)
        s.rect(0.6, 8.5, 11.5, 2.2, "power", "Power strip (service)", "head PSU · core switch · monitor PD", num=2)
        s.rect(8.6, 0.6, 4.4, 3.6, "cable", "Cat6 3 m x5", "coiled, velcro", num=3)
        s.rect(8.6, 4.4, 4.4, 3.8, "compute", "Spares box", ["3 Pi 3B (bagged)", "printed SD box (8)", "3 micro-USB"], num=4)
        s.rect(13.4, 0.6, 6.4, 4.3, "console", "Gamepad 1", None, num=5)
        s.rect(13.4, 5.1, 6.4, 4.3, "console", "Gamepad 2", None)
        s.legend(0, SH + 2.0, ["compute", "power", "console", "cable"])
    elif n == 2:
        s.case(SW, SH, "Service case · layer 2 (top tray, 2.2 in)", "lift out by the tabs to reach layer 1")
        s.rect(0.6, 0.6, 7.8, 4.0, "compute", None, num=6)
        s.text(4.5, 1.12, "Head module (one velcro plate)", size=11, weight="bold")
        s.rect(0.9, 1.35, 4.6, 2.6, "compute", "head01", "Pi 4 in its case")
        s.rect(5.75, 1.6, 2.56, 1.97, "storage", "SSD", "X9 1 TB")
        s.rect(8.8, 0.6, 6.2, 4.0, "network", "Core switch", ["TL-SG108E", "1: cab A  2: cab B", "3: head01  4: laptop"], num=7)
        s.rect(15.4, 0.6, 4.4, 1.9, "power", "Pi 4 PSU", "15 W USB-C", num=8)
        s.rect(15.4, 2.7, 4.4, 1.9, "power", "USB-C PD 30 W", "for the monitor")
        s.rect(0.6, 5.0, 11.0, 4.3, "console", "Keyboard", "compact USB", num=9)
        s.rect(11.9, 5.0, 3.2, 5.6, "cable", "Pouch", ["HDMI x2", "micro-HDMI", "USB-Eth", "mouse", "router*"], num=10)
        s.rect(15.4, 5.0, 4.4, 5.6, "cable", "Tool roll", ["screwdrivers", "power meter", "serial x2", "SD reader x2", "M2.5/M4 screws", "velcro"], num=11)
        s.text(0.6, 10.3, "* travel router only for gateway or flat mode", size=10, anchor="start", color="#6b7280")
        s.legend(0, SH + 2.0, ["compute", "network", "power", "storage", "console", "cable"])
    else:
        s.case(SW, SH, "Service case · lid (2.0 in)", "monitor rides in the lid foam")
        s.rect(3.05, 1.46, 14.04, 8.28, "console", "Portable monitor", ["MSI PRO MP165 E6, 14.04 x 8.28 x 0.55 in",
               "in its sleeve, screen faces the lid"], num=12)
        s.rect(0.4, 0.4, 2.2, 10.4, "cable", None, dash=True)
        s.text(1.5, 5.6, "cards", size=11, color="#6b7280")
        s.legend(0, SH + 2.0, ["console", "cable"])
    return s


# ---------------------------------------------------------------- booth layout
def booth():
    w, h = 30.0, 15.0
    s = Svg(w, h, top=1.0)
    s.text(0, -0.45, "At the booth: power and network", size=17, anchor="start", weight="bold")

    def box(x, y, bw, bh, kind, title, lines):
        s.rect(x, y, bw, bh, kind, title, lines)

    def wire(points, color, dash=False, label=None, lx=None, ly=None):
        d = "M" + " L".join(f"{s.X(px):.1f},{s.Y(py):.1f}" for px, py in points)
        da = ' stroke-dasharray="8 5"' if dash else ""
        s.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3"{da}/>')
        if label:
            s.text(lx, ly, label, size=10, color=color, weight="bold")

    orange, green, purple = "#b5651d", "#2e7d43", "#a33b63"
    box(0.3, 6.0, 3.6, 2.6, "power", "Wall", ["one 15 A", "outlet"])
    box(5.0, 6.0, 4.2, 2.6, "power", "Extension", ["25 ft cord", "3 outlets"])
    box(12.0, 0.3, 8.0, 4.4, "compute", "Compute case A", ["15 boards, strip + switch inside", "login01 = stack 1, layer 4"])
    box(12.0, 10.0, 8.0, 4.4, "compute", "Compute case B", ["14 boards + 2 hot spares", "strip + switch inside"])
    box(12.0, 5.3, 8.0, 4.1, "network", "Service case", ["head01, core switch, monitor", "own power strip"])
    box(23.0, 0.3, 6.6, 3.4, "console", "Kiosk monitor", ["SPH / PiBrot demos", "+ 2 gamepads"])
    box(23.0, 5.6, 6.6, 3.4, "cable", "Admin laptop", ["core switch port 4", "ssh / portal"])
    box(23.0, 10.4, 6.6, 3.4, "cable", "Venue network", ["only in gateway mode:", "head USB-Ethernet"])
    wire([(3.9, 7.3), (5.0, 7.3)], orange)
    wire([(9.2, 6.8), (10.6, 6.8), (10.6, 2.5), (12.0, 2.5)], orange, label="mains", lx=10.0, ly=4.2)
    wire([(9.2, 7.3), (12.0, 7.3)], orange)
    wire([(9.2, 7.8), (10.6, 7.8), (10.6, 12.2), (12.0, 12.2)], orange)
    wire([(16.0, 4.7), (16.0, 5.3)], green, label="3 m, port 16 → 1", lx=18.0, ly=5.1)
    wire([(16.0, 10.0), (16.0, 9.4)], green, label="3 m, port 16 → 2", lx=18.0, ly=9.85)
    wire([(20.0, 7.3), (23.0, 7.3)], green, label="3 m", lx=21.5, ly=7.1)
    wire([(20.0, 2.0), (23.0, 2.0)], purple, label="HDMI 1 m", lx=21.5, ly=1.8)
    wire([(20.0, 8.6), (21.4, 8.6), (21.4, 12.1), (23.0, 12.1)], green, dash=True)
    notes = [("Isolated mode (default): nothing", False), ("connects to the venue.", False),
             ("Peak draw about 170 W in all:", False), ("one ordinary outlet is plenty.", False),
             ("Run with the lids open:", True), ("the stack fans need the airflow.", True)]
    for i, (t, bold) in enumerate(notes):
        s.text(0.3, 9.6 + i * 0.5, t, size=12, anchor="start", weight="bold" if bold else "normal")
    s.text(0.3, 13.0, "Lines: ", size=11, anchor="start", color="#374151")
    s.text(1.4, 13.0, "mains", size=11, anchor="start", color=orange, weight="bold")
    s.text(2.7, 13.0, "Ethernet", size=11, anchor="start", color=green, weight="bold")
    s.text(4.5, 13.0, "HDMI", size=11, anchor="start", color=purple, weight="bold")
    s.text(0.3, 13.5, "dashed = optional", size=11, anchor="start", color="#374151")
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
.fig.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 10px; align-content: start; }
.fig.grid h1, .fig.grid .tag { grid-column: 1 / -1; }
ol, ul { margin: 0; padding-left: 18px; font-size: 11.5px; line-height: 1.38; }
ul.check { list-style: none; padding-left: 0; } ul.check li::before { content: "\\2610  "; }
.tag { font-size: 11px; color: #4b5563; }
.warn { border: 2px solid #b42318; border-radius: 6px; padding: 6px 8px; font-size: 11.5px; margin-top: 8px; }
"""


def card(title, tag, figs, contents, setup, repack, warn, grid=False):
    imgs = "".join(f'<img src="{f}" alt="">' for f in figs)
    li = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)
    return (f'<section class="card"><div class="fig{' grid' if grid else ''}"><h1>{esc(title)}</h1><div class="tag">{esc(tag)}</div>'
            f'{imgs}</div><div><h2>Contents (numbers on the drawing)</h2><ul class="check">{li(contents)}</ul>'
            f'<h2>Unpack and set up</h2><ol>{li(setup)}</ol><h2>Repack</h2><ol>{li(repack)}</ol>'
            f'<div class="warn">{esc(warn)}</div></div></section>')


def cards_html():
    a_contents = ["1  Mounting plate (stays bolted in)", "2  4 stacks on printed bases: login01 + nid0001-nid0014",
                  "3  Cabinet switch TL-SG2218", "4  3 USB chargers", "5  Power strip",
                  "6  Cable well: mains cord, 3 m uplink, spares"]
    b_contents = ["1  Mounting plate (stays bolted in)", "2  4 stacks on printed bases: nid0015-nid0028 + 2 hot spares",
                  "3  Cabinet switch TL-SG2218", "4  3 USB chargers", "5  Power strip",
                  "6  Cable well: mains cord, 3 m uplink, spares"]
    compute_setup = ["Lay the case flat, latches toward you, and open the lid fully.",
                     "Check each stack strap is tight and every cable is still seated.",
                     "Take the mains cord and the 3 m uplink out of the cable well.",
                     "Plug the uplink into switch port 16, other end to the core switch "
                     "(case A: port 1, case B: port 2).",
                     "Leave the strip switched off. Plug its cord into the extension.",
                     "Wait until the service case is up (head01 first), then switch this strip on.",
                     "Check every node shows a green ACT flash and a lit switch port."]
    compute_repack = ["From the admin laptop: scontrol update nodename=ALL state=down reason=packing, "
                      "then sudo poweroff on every node (or: ansible all -b -m community.general.shutdown).",
                      "Wait 30 s after the last green light stops, then switch the strip off.",
                      "Unplug the uplink and coil it with the mains cord into the cable well.",
                      "Tick the contents list; close the lid; lock both latches."]
    svc_contents = ["1  Extension cord 25 ft", "2  Service power strip", "3  5 Cat6 3 m cables",
                    "4  Spares box: 3 Pi 3B, 4 SD, 3 cables", "5  2 gamepads",
                    "6  Head module: head01 + SSD", "7  Core switch TL-SG108E", "8  Pi 4 PSU and USB-C PD charger (monitor)",
                    "9  Keyboard", "10  Cable pouch: HDMI, adapters, mouse", "11  Tool roll",
                    "12  Portable monitor (lid)"]
    svc_setup = ["Open the case, take the monitor from the lid and the top tray out.",
                 "Run the extension cord to the wall; plug in the three strips (A, B, service).",
                 "Service strip: Pi 4 PSU, core switch, USB-C PD charger for the monitor.",
                 "Core switch: 1 cab A, 2 cab B, 3 head01, 4 admin laptop.",
                 "Power head01 first. Wait about 2 minutes: LDAP, NFS and Slurm must be up.",
                 "Then switch on the compute strips (A, then B).",
                 "Monitor and gamepads to login01 (stack 1, layer 4, case A) for the kiosk.",
                 "Check from the laptop: sinfo shows nodes idle; the portal loads at https://portal."]
    svc_repack = ["Power down compute cases first, head01 last (sudo poweroff).",
                  "Layer 1: cord, strip, Cat6, spares box, gamepads.",
                  "Layer 2 tray: head module, core switch, PSUs, keyboard, pouch, tool roll.",
                  "Monitor in its sleeve in the lid; tick the list; latch; this case is carry-on."]
    out = [card("Compute case A", "Pelican 1615 Air · checked bag, about 35 lb packed",
                ["compute-case-a.svg", "compute-case-elevation.svg"], a_contents, compute_setup,
                compute_repack, "Never power a case with the lid closed. Pack only after every node has "
                "shut down: pulling power corrupts SD cards."),
           card("Compute case B", "Pelican 1615 Air · checked bag, about 35 lb packed",
                ["compute-case-b.svg", "compute-case-elevation.svg"], b_contents, compute_setup,
                compute_repack, "Hot spares in stack 4 are flashed and labelled but not in the inventory. "
                "To swap one in, move the failed board's SD card into it (the card holds its identity)."),
           card("Service case", "Pelican 1535 Air · carry-on, about 22 lb packed",
                ["service-case-layer1.svg", "service-case-layer2.svg", "service-case-lid.svg"],
                svc_contents, svc_setup, svc_repack, "head01 holds every account, home directory and the "
                "cluster CA. It goes in the cabin with you, never in a checked bag.", grid=True),
           card("Booth layout", "power and network at a glance", ["booth-layout.svg"],
                ["One wall outlet, one extension cord, three strips",
                 "Each compute case uplinks to the core switch",
                 "Kiosk monitor on login01",
                 "Admin laptop on core port 4"],
                ["Service case first, then compute cases.",
                 "Power-on order: head01, then case A, then case B.",
                 "Shut-down order: case B, case A, head01."],
                ["Every cable back where it came from; tick each case's list."],
                "Isolated mode needs no venue network at all. Only plug into venue Ethernet in gateway mode, "
                "through the head's USB-Ethernet adapter.")]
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

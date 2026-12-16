#!/usr/bin/env python3
"""Mounting plate for a PiHPC compute case (Pelican 1615 Air), for laser cutting.

    python3 hardware/plate/plate.py          # plate.dxf, plate-drawing.svg, fit checks
    python3 hardware/plate/plate.py --pdf    # also plate-drawing.pdf (needs Playwright)
    python3 hardware/plate/plate.py --step   # also STEP files (needs CadQuery)

One plate per compute case; cases A and B use the same plate. All sizes are in mm.
The plate frame has its origin at the front-left corner (latch side, left end), x
along the case, y toward the hinge.

The part positions match docs/packing/build.py (which works in inches from the
interior's back-left corner) and the bolt patterns match hardware/3d/pihpc_parts.scad.
Change all three together.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
IN = 25.4

# ---------------------------------------------------------------- case and plate
CASE_W, CASE_H = 29.59 * IN, 15.50 * IN        # Pelican 1615 Air interior (Pelican spec)
W, H = 736.0, 378.0                            # plate, about 7.8 mm clear of each wall
R_CORNER = 25.0                                # check against your case's corner radius
OX, OY = (CASE_W - W) / 2, (CASE_H - H) / 2    # plate offset inside the interior

THICKNESS = {                                  # weight and offers, see README.md
    "5052 aluminium 0.090 in (2.29 mm), SendCutSend": (2.29, 2.68),
    "5052 aluminium 2.5 mm, JLCCNC": (2.5, 2.68),
    "ABS 0.187 in (4.75 mm), SendCutSend (routed)": (4.75, 1.04),
}


def from_layout(x_in, y_in):
    """build.py layout inches (back-left interior corner, y toward the front) -> plate mm."""
    return x_in * IN - OX, H - (y_in * IN - OY)


# ---------------------------------------------------------------- parts on the plate
M4 = 4.5                                       # M4 clearance hole

# GeeekPi stacks on printed stack bases (pihpc_parts.scad: stackbase). The base's
# long axis (the stack's 100 mm side) runs front to back.
STACK_X0, STACK_PITCH, STACK_W_IN = 0.75, 3.93, 2.83
STACK_CY_IN = 3.17
BASE_L, BASE_W, BASE_FLANGE = 100 + 0.8 + 6, 72 + 0.8 + 6, 12     # 106.8 x 78.8, 12 mm flanges
BASE_HOLE_ALONG = BASE_L / 2 + (BASE_FLANGE - 3) / 2              # 57.9 from the centre
BASE_HOLE_ACROSS = 8.0

# Cabinet switch (SG2218, 440 x 180 x 44 mm) held by four printed corner clamps
SW_X_IN, SW_Y_IN = 1.30, 7.10                  # back-left corner, layout inches
SW_L, SW_D = 440.0, 180.0
CLAMP_REACH = 17.0                             # clamp wall + foot beyond the box edge
CLAMP_HOLE_OUT, CLAMP_HOLE_ALONG = 10.0, 8.0   # foot hole: 10 mm out, 8 mm along the edge
SLOT_TRAVEL = 6.0                              # plate slot length beyond the hole: +-3 mm

# Hook-and-loop parts (no holes): chargers, power strip, and the cable well
CHG = [(21.0, 0.5 + i * 3.05, 3.90, 2.76) for i in range(3)]
STRIP = (26.9, 0.9, 2.2, 11.6)
CABLE_WELL = (19.3, 9.9, 7.3, 5.2)
KEEP_CLEAR = (16.6, 0.5, 4.0, 5.1)


def stacks():
    out = []
    for i in range(4):
        cx_in = STACK_X0 + i * STACK_PITCH + STACK_W_IN / 2
        out.append(from_layout(cx_in, STACK_CY_IN))
    return out


def switch_box():
    x0, ytop = from_layout(SW_X_IN, SW_Y_IN)
    return x0, ytop - SW_D, SW_L, SW_D          # x, y (front-left corner), w, h


def clamp_slots():
    """Eight slots, one under each clamp foot. A slot runs across the box edge (the
    clamp's own slot runs along it), so the clamp can be set +-3 mm either way."""
    x, y, w, h = switch_box()
    out = []
    for cx, sx in ((x, 1), (x + w, -1)):
        for cy, sy in ((y, 1), (y + h, -1)):
            # foot under the edge parallel to x: hole outside the box in y
            out.append(((cx + sx * CLAMP_HOLE_ALONG, cy - sy * CLAMP_HOLE_OUT), "y"))
            # foot under the edge parallel to y: hole outside the box in x
            out.append(((cx - sx * CLAMP_HOLE_OUT, cy + sy * CLAMP_HOLE_ALONG), "x"))
    return out


def stack_holes():
    out = []
    for cx, cy in stacks():
        for dy in (-BASE_HOLE_ALONG, BASE_HOLE_ALONG):
            for dx in (-BASE_HOLE_ACROSS, BASE_HOLE_ACROSS):
                out.append((cx + dx, cy + dy))
    return out


def cutouts():
    """Lightening and finger cutouts: (x, y, w, h, r)."""
    x, y, w, h = switch_box()
    inset = 25.0
    under_switch = (x + inset, y + inset, w - 2 * inset, h - 2 * inset, 10.0)
    kx, ky = from_layout(KEEP_CLEAR[0] + KEEP_CLEAR[2] / 2, KEEP_CLEAR[1] + KEEP_CLEAR[3] / 2)
    finger = (kx - 35, ky - 55, 70.0, 110.0, 12.0)
    return [under_switch, finger]


def layout_rect(r):
    x_in, y_in, w_in, h_in = r
    x, ytop = from_layout(x_in, y_in)
    return x, ytop - h_in * IN, w_in * IN, h_in * IN


# ---------------------------------------------------------------- geometry helpers
def rr_path(x, y, w, h, r):
    """Rounded rectangle as segments: ('L', p0, p1) and ('A', centre, r, a0, a1) CCW."""
    segs = [("L", (x + r, y), (x + w - r, y)), ("A", (x + w - r, y + r), r, 270, 360),
            ("L", (x + w, y + r), (x + w, y + h - r)), ("A", (x + w - r, y + h - r), r, 0, 90),
            ("L", (x + w - r, y + h), (x + r, y + h)), ("A", (x + r, y + h - r), r, 90, 180),
            ("L", (x, y + h - r), (x, y + r)), ("A", (x + r, y + r), r, 180, 270)]
    return segs


def slot_path(c, axis, length, d):
    """Obround slot of width d, centre-to-centre length, along 'x' or 'y'."""
    r, (cx, cy), half = d / 2, c, length / 2
    if axis == "x":
        a, b = (cx - half, cy), (cx + half, cy)
        return [("L", (a[0], cy - r), (b[0], cy - r)), ("A", b, r, 270, 450),
                ("L", (b[0], cy + r), (a[0], cy + r)), ("A", a, r, 90, 270)]
    a, b = (cx, cy - half), (cx, cy + half)
    return [("L", (cx + r, a[1]), (cx + r, b[1])), ("A", b, r, 0, 180),
            ("L", (cx - r, b[1]), (cx - r, a[1])), ("A", a, r, 180, 360)]


def inside_plate(px, py, margin=0.0):
    """Is the point inside the rounded plate outline, at least `margin` from its edge?"""
    r = R_CORNER
    if not (margin <= px <= W - margin and margin <= py <= H - margin):
        return False
    cx = min(max(px, r), W - r)
    cy = min(max(py, r), H - r)
    return math.hypot(px - cx, py - cy) <= r - margin


def rect_inside(x, y, w, h, margin=0.0):
    return all(inside_plate(px, py, margin) for px, py in
               ((x, y), (x + w, y), (x, y + h), (x + w, y + h)))


def rects_overlap(a, b, gap=0.0):
    ax, ay, aw, ah = a[:4]
    bx, by, bw, bh = b[:4]
    return ax < bx + bw + gap and bx < ax + aw + gap and ay < by + bh + gap and by < ay + ah + gap


def point_in_rect(p, r, margin=0.0):
    x, y, w, h = r[:4]
    return x - margin <= p[0] <= x + w + margin and y - margin <= p[1] <= y + h + margin


# ---------------------------------------------------------------- fit checks
def checks():
    t_max = max(t for t, _ in THICKNESS.values())
    edge = max(2 * t_max, 6.0)                 # hole edge to plate edge: 2x thickness or more
    problems = []
    holes = [(p, M4 / 2) for p in stack_holes()] + \
            [(p, M4 / 2 + SLOT_TRAVEL / 2) for p, _ in clamp_slots()]
    for p, reach in holes:
        if not inside_plate(*p, margin=reach + edge):
            problems.append("hole at (%.1f, %.1f) is closer than %.1f mm to the plate edge" % (*p, edge))
        for c in cutouts():
            if point_in_rect(p, c, reach + edge):
                problems.append("hole at (%.1f, %.1f) is within %.1f mm of a cutout" % (*p, edge))
    for c in cutouts():
        if not rect_inside(*c[:4], margin=edge):
            problems.append("cutout %s is too close to the plate edge" % (c,))

    sx, sy, sw, sh = switch_box()
    footprints = {"switch with clamps": (sx - CLAMP_REACH, sy - CLAMP_REACH, sw + 2 * CLAMP_REACH,
                                         sh + 2 * CLAMP_REACH)}
    for i, (cx, cy) in enumerate(stacks()):
        footprints["stack base %d" % (i + 1)] = (cx - BASE_W / 2, cy - BASE_L / 2, BASE_W, BASE_L)
        for end in (-1, 1):   # bolt flanges: 30 mm wide, 12 mm beyond each end
            fy = cy + end * (BASE_L / 2 + BASE_FLANGE / 2) - BASE_FLANGE / 2
            footprints["stack base %d flange %+d" % (i + 1, end)] = (cx - 15, fy, 30, BASE_FLANGE)
    for i, c in enumerate(CHG):
        footprints["charger %d" % (i + 1)] = layout_rect(c)
    footprints["power strip"] = layout_rect(STRIP)
    footprints["cable well"] = layout_rect(CABLE_WELL)
    for name, r in footprints.items():
        if not rect_inside(*r):
            problems.append("%s runs off the plate" % name)
    names = list(footprints)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a.split(" flange")[0] == b.split(" flange")[0]:
                continue                   # a base and its own flanges
            if rects_overlap(footprints[a], footprints[b]):
                problems.append("%s overlaps %s" % (a, b))
    # the finger cutout must stay in the keep-clear area
    if not rects_overlap(cutouts()[1], layout_rect(KEEP_CLEAR)) or \
            any(rects_overlap(cutouts()[1], footprints[n]) for n in names):
        problems.append("finger cutout is not clear of the parts")
    return problems, footprints


def area_and_weights():
    plate = W * H - (4 - math.pi) * R_CORNER ** 2
    holes = len(stack_holes()) * math.pi * (M4 / 2) ** 2 + \
        len(clamp_slots()) * (math.pi * (M4 / 2) ** 2 + SLOT_TRAVEL * M4)
    cut = sum(w * h - (4 - math.pi) * r ** 2 for _, _, w, h, r in cutouts())
    area = plate - holes - cut
    return area, {k: area * t * rho / 1e6 for k, (t, rho) in THICKNESS.items()}   # kg


# ---------------------------------------------------------------- DXF (R12, mm)
def all_contours():
    out = [rr_path(0, 0, W, H, R_CORNER)]
    out += [rr_path(*c) for c in cutouts()]
    out += [slot_path(p, axis, SLOT_TRAVEL, M4) for p, axis in clamp_slots()]
    return out


def write_dxf(path):
    """AutoCAD R12 DXF: one layer, closed contours of LINE and ARC, CIRCLE for holes.
    Vendors read R12 most reliably; units are mm ($INSUNITS 4)."""
    rows = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009",
            "9", "$INSUNITS", "70", "4", "9", "$MEASUREMENT", "70", "1",
            "9", "$EXTMIN", "10", "0.0", "20", "0.0", "9", "$EXTMAX", "10", "%.3f" % W, "20", "%.3f" % H,
            "0", "ENDSEC",
            "0", "SECTION", "2", "TABLES",
            "0", "TABLE", "2", "LAYER", "70", "1",
            "0", "LAYER", "2", "CUT", "70", "0", "62", "7", "6", "CONTINUOUS",
            "0", "ENDTAB", "0", "ENDSEC",
            "0", "SECTION", "2", "ENTITIES"]

    def f(v):
        return "%.4f" % v

    for contour in all_contours():
        for s in contour:
            if s[0] == "L":
                (x0, y0), (x1, y1) = s[1], s[2]
                rows += ["0", "LINE", "8", "CUT", "10", f(x0), "20", f(y0), "30", "0.0",
                         "11", f(x1), "21", f(y1), "31", "0.0"]
            else:
                (cx, cy), r, a0, a1 = s[1], s[2], s[3], s[4]
                rows += ["0", "ARC", "8", "CUT", "10", f(cx), "20", f(cy), "30", "0.0",
                         "40", f(r), "50", f(a0 % 360), "51", f(a1 % 360 if a1 % 360 else 360)]
    for x, y in stack_holes():
        rows += ["0", "CIRCLE", "8", "CUT", "10", f(x), "20", f(y), "30", "0.0", "40", f(M4 / 2)]
    rows += ["0", "ENDSEC", "0", "EOF"]
    with open(path, "w", newline="\r\n") as fh:
        fh.write("\n".join(rows) + "\n")


# ---------------------------------------------------------------- drawing (SVG, A3)
PAGE_W, PAGE_H, SCALE = 420.0, 297.0, 0.45
PX, PY = 22.0, 46.0                            # plate top-left on the page


def svg_drawing(path, problems, weights):
    def X(x):
        return PX + x * SCALE

    def Y(y):
        return PY + (H - y) * SCALE

    def path_d(contour):
        d, first = [], True
        for s in contour:
            if s[0] == "L":
                (x0, y0), (x1, y1) = s[1], s[2]
                if first:
                    d.append("M%.2f,%.2f" % (X(x0), Y(y0)))
                    first = False
                d.append("L%.2f,%.2f" % (X(x1), Y(y1)))
            else:
                (cx, cy), r, a0, a1 = s[1], s[2], s[3], s[4]
                ex, ey = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
                if first:
                    sx_, sy_ = cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))
                    d.append("M%.2f,%.2f" % (X(sx_), Y(sy_)))
                    first = False
                large = 1 if (a1 - a0) % 360 > 180 else 0
                # CCW in plate frame = clockwise on screen (y flipped): sweep 0
                d.append("A%.2f,%.2f 0 %d 0 %.2f,%.2f" % (r * SCALE, r * SCALE, large, X(ex), Y(ey)))
        return " ".join(d) + " Z"

    e = []
    add = e.append

    def text(x, y, s, size=3.2, anchor="start", weight="normal", color="#1f2933"):
        add('<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="%s" font-weight="%s" fill="%s">%s</text>'
            % (x, y, size, anchor, weight, color,
               s.replace("&", "&amp;").replace("<", "&lt;").replace("  ", "\u00a0\u00a0")))

    def ghost(r, label, sub, color, fill):
        x, y, w, h = r
        add('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="1.5" fill="%s" stroke="%s" '
            'stroke-width="0.35" stroke-dasharray="2 1.2"/>' % (X(x), Y(y + h), w * SCALE, h * SCALE, fill, color))
        cy = Y(y + h / 2)
        text(X(x + w / 2), cy - (1.6 if sub else -1.1), label, 3.0, "middle", "bold", color)
        if sub:
            text(X(x + w / 2), cy + 3.0, sub, 2.4, "middle", "normal", color)

    def hdim(x0, x1, y_page, label):
        add('<path d="M%.2f,%.2f H%.2f M%.2f,%.2f v4 M%.2f,%.2f v4" stroke="#4b5563" stroke-width="0.3" '
            'fill="none" marker-start="url(#a)" marker-end="url(#a)"/>'
            % (X(x0), y_page, X(x1), X(x0), y_page - 2, X(x1), y_page - 2))
        text((X(x0) + X(x1)) / 2, y_page - 1.2, label, 2.8, "middle", color="#374151")

    def vdim(y0, y1, x_page, label):
        add('<path d="M%.2f,%.2f V%.2f M%.2f,%.2f h4 M%.2f,%.2f h4" stroke="#4b5563" stroke-width="0.3" '
            'fill="none"/>' % (x_page, Y(y0), Y(y1), x_page - 2, Y(y0), x_page - 2, Y(y1)))
        add('<text x="%.2f" y="%.2f" font-size="2.8" text-anchor="middle" fill="#374151" '
            'transform="rotate(-90 %.2f %.2f)">%s</text>'
            % (x_page - 1.2, (Y(y0) + Y(y1)) / 2, x_page - 1.2, (Y(y0) + Y(y1)) / 2, label))

    # title
    text(PX, 14, "PiHPC compute-case mounting plate", 6.5, weight="bold")
    text(PX, 21, "Laser-cut part for a Pelican 1615 Air (cases A and B use the same plate) · "
         "A3, not to scale: use the coordinates · all dimensions in mm", 3.2, color="#4b5563")
    text(PX, 26.5, "Cut file: plate.dxf (R12, mm, one layer). STEP: plate-2.29mm.step, plate-2.5mm.step. "
         "Source: hardware/plate/plate.py", 3.0, color="#4b5563")
    text(X(W / 2), PY - 9, "HINGE (back)", 3.0, "middle", color="#6b7280")
    text(X(W / 2), Y(0) + 9, "LATCHES (front) · handle and wheels on the right", 3.0, "middle", color="#6b7280")

    # parts that sit on the plate (dashed, not cut)
    sx, sy, sw, sh = switch_box()
    ghost((sx, sy, sw, sh), "Cabinet switch SG2218, 440 x 180", "4 printed corner clamps, M4 bolts in slots B1-B8",
          "#1d4ed8", "#dbeafe")
    for i, (cx, cy) in enumerate(stacks()):
        ghost((cx - BASE_W / 2, cy - BASE_L / 2 - BASE_FLANGE, BASE_W, BASE_L + 2 * BASE_FLANGE),
              "Stack %d" % (i + 1), "printed base, 4 x M4", "#047857", "#d1fae5")
    for i, c in enumerate(CHG):
        ghost(layout_rect(c), "Charger %d" % (i + 1), "hook-and-loop", "#b45309", "#fef3c7")
    ghost(layout_rect(STRIP), "Strip", None, "#b45309", "#fef3c7")
    ghost(layout_rect(CABLE_WELL), "Cable well", "no fixings", "#6b7280", "#f3f4f6")

    # the cut geometry
    contours = all_contours()
    add('<path d="%s" fill="#cbd5e1" fill-opacity="0.35" stroke="#111827" stroke-width="0.45" '
        'fill-rule="evenodd"/>' % " ".join(path_d(c) for c in contours[:1] + contours[1:]))
    for c in contours[1:]:
        add('<path d="%s" fill="#ffffff" stroke="#111827" stroke-width="0.4"/>' % path_d(c))
    for x, y in stack_holes():
        add('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="#ffffff" stroke="#111827" stroke-width="0.35"/>'
            % (X(x), Y(y), M4 / 2 * SCALE))

    # hole labels
    for i, (x, y) in enumerate(stack_holes()):
        add('<text x="%.2f" y="%.2f" font-size="2.2" fill="#991b1b" text-anchor="middle">A%d</text>'
            % (X(x), Y(y) + (4.2 if (i // 2) % 2 == 0 else -2.6), i + 1))
    for i, (p, axis) in enumerate(clamp_slots()):
        if axis == "y":
            dx, dy = (4.0, 0.8) if p[0] < sx + sw / 2 else (-4.0, 0.8)
        else:
            dx, dy = (0, -2.4)
        add('<text x="%.2f" y="%.2f" font-size="2.2" fill="#991b1b" text-anchor="middle">B%d</text>'
            % (X(p[0]) + dx, Y(p[1]) + dy, i + 1))
    cu = cutouts()
    for c, name in zip(cu, ("C1", "C2")):
        text(X(c[0] + c[2] / 2), Y(c[1] + c[3] / 2) + 1, name, 3.0, "middle", "bold", "#991b1b")

    # overall dimensions
    hdim(0, W, PY - 3.5, "%g" % W)
    vdim(0, H, PX - 4, "%g" % H)
    text(X(W) - 2, Y(H) + 4.5, "R%g (4 corners)" % R_CORNER, 2.6, "end", color="#374151")
    add('<circle cx="%.2f" cy="%.2f" r="1.2" fill="#991b1b"/>' % (X(0), Y(0)))
    text(X(0) + 2, Y(0) - 1.8, "origin (0, 0)", 2.4, color="#991b1b")

    # tables
    ty = Y(0) + 16
    rows = [("Feature", "Centre X", "Centre Y", "Size", "Count")]
    for i, (x, y) in enumerate(stack_holes()):
        rows.append(("A%d" % (i + 1), "%.2f" % x, "%.2f" % y, "Ø%.1f hole (M4)" % M4, ""))
    for i, (p, axis) in enumerate(clamp_slots()):
        rows.append(("B%d" % (i + 1), "%.2f" % p[0], "%.2f" % p[1],
                     "slot %.1f x %.1f, long axis %s" % (M4, M4 + SLOT_TRAVEL, axis.upper()), ""))
    for name, c in zip(("C1", "C2"), cu):
        rows.append((name, "%.2f" % (c[0] + c[2] / 2), "%.2f" % (c[1] + c[3] / 2),
                     "cutout %.1f x %.1f, R%g" % (c[2], c[3], c[4]), ""))
    col = [0, 14, 29, 44]
    body = rows[1:]
    per = (len(body) + 2) // 3
    for ci3 in range(3):
        bx = PX + ci3 * 112
        for ri, row in enumerate([rows[0]] + body[ci3 * per:(ci3 + 1) * per]):
            yy = ty + ri * 3.3
            for ci, cell in enumerate(row[:4]):
                text(bx + col[ci], yy, cell, 2.4, weight="bold" if ri == 0 else "normal",
                     color="#111827" if ri == 0 else "#374151")

    # notes
    area, weights = area_and_weights()
    nx = X(W) + 7
    notes = [("Material (pick one)", True)]
    for k, kg in weights.items():
        name, vendor = k.split(", ", 1)
        notes += [("· " + name, False), ("   %s: %.2f kg (%.1f lb)" % (vendor, kg, kg * 2.2046), False)]
    notes += [("", False), ("Finish", True),
              ("· Deburr both faces, break edges.", False),
              ("· No coating needed.", False),
              ("", False), ("Fixings", True),
              ("· A: M4 x 12 bolt down through the", False),
              ("  printed base flange, M4 nylock", False),
              ("  nut under the plate (it presses", False),
              ("  into the bottom foam).", False),
              ("· B: switch corner clamps. A slot", False),
              ("  moves its clamp +-3 mm across the", False),
              ("  box edge; the clamp's own slot", False),
              ("  gives +-5 mm along it.", False),
              ("· Chargers and strip: hook-and-loop.", False),
              ("", False), ("Before you order", True),
              ("· Measure your case: interior", False),
              ("  %.1f x %.1f (Pelican spec);" % (CASE_W, CASE_H), False),
              ("  the plate clears each wall by", False),
              ("  %.1f mm. Check the corner radius." % OX, False),
              ("· Upload plate.dxf, units mm.", False),
              ("· Fit checks: %s." % ("all passed" if not problems else "%d PROBLEMS" % len(problems)), False),
              ("· Area %.0f cm² after cutouts." % (area / 100), False)]
    for i, (s_, bold) in enumerate(notes):
        text(nx, PY + 2 + i * 3.6, s_, 2.9 if bold else 2.5, weight="bold" if bold else "normal",
             color="#111827" if bold else "#374151")

    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g" '
           'font-family="DejaVu Sans, Helvetica, Arial, sans-serif">'
           '<defs><marker id="a" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" markerHeight="4" '
           'orient="auto-start-reverse"><path d="M0,0 L6,3 L0,6 z" fill="#4b5563"/></marker></defs>'
           '<rect width="100%%" height="100%%" fill="#ffffff"/>%s</svg>\n'
           % (PAGE_W, PAGE_H, PAGE_W, PAGE_H, "".join(e)))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)


def pdf(svg_path, pdf_path):
    html = os.path.join(HERE, ".plate-drawing.html")
    with open(html, "w", encoding="utf-8") as fh:
        fh.write('<!doctype html><style>@page{size:420mm 297mm;margin:0}body{margin:0}'
                 'img{width:420mm;height:297mm;display:block}</style><img src="%s">'
                 % os.path.basename(svg_path))
    try:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:   # fall back to Node's Playwright
            import json
            import subprocess
            env = dict(os.environ)
            if "NODE_PATH" not in env:
                env["NODE_PATH"] = subprocess.run(["npm", "root", "-g"], capture_output=True,
                                                  text=True).stdout.strip()
            js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
                  "const p=await b.newPage();await p.goto('file://'+%s);"
                  "await p.pdf({path:%s,width:'420mm',height:'297mm',printBackground:true});"
                  "await b.close();})();" % (json.dumps(html), json.dumps(pdf_path)))
            subprocess.run(["node", "-e", js], check=True, env=env)
        else:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page()
                pg.goto("file://" + html)
                pg.pdf(path=pdf_path, width="420mm", height="297mm", print_background=True)
                b.close()
    finally:
        os.remove(html)


def step(dxf_path, thickness, out):
    import cadquery as cq
    wp = cq.importers.importDXF(dxf_path, tol=1e-3).wires().toPending().extrude(thickness)
    solid = wp.val()
    if not solid.isValid():
        raise SystemExit("STEP: the DXF did not make a valid solid")
    cq.exporters.export(wp, out)
    bb = solid.BoundingBox()
    return solid.Volume(), (bb.xlen, bb.ylen, bb.zlen)


def main():
    problems, _ = checks()
    for p in problems:
        print("FIT PROBLEM:", p)
    area, weights = area_and_weights()
    dxf = os.path.join(HERE, "plate.dxf")
    write_dxf(dxf)
    svg_path = os.path.join(HERE, "plate-drawing.svg")
    svg_drawing(svg_path, problems, weights)
    wrote = ["plate.dxf", "plate-drawing.svg"]
    if "--pdf" in sys.argv:
        pdf(svg_path, os.path.join(HERE, "plate-drawing.pdf"))
        wrote.append("plate-drawing.pdf")
    if "--step" in sys.argv:
        for t in (2.29, 2.5):
            name = "plate-%gmm.step" % t
            vol, bb = step(dxf, t, os.path.join(HERE, name))
            print("%s: %.1f x %.1f x %.2f mm, %.0f cm³, %.2f kg in 5052"
                  % (name, bb[0], bb[1], bb[2], vol / 1000, vol * 2.68 / 1e6))
            wrote.append(name)
    print("plate %g x %g mm, %d M4 holes, %d slots, %d cutouts, area %.0f cm²"
          % (W, H, len(stack_holes()), len(clamp_slots()), len(cutouts()), area / 100))
    for k, kg in weights.items():
        print("  %-48s %.2f kg" % (k, kg))
    print("fit checks:", "passed" if not problems else "%d problem(s)" % len(problems))
    print("wrote", ", ".join(wrote))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

# Laser-cut mounting plate

Each compute case (Pelican 1615 Air) has one mounting plate that sits on the 1 in bottom foam. The
four printed stack bases and the switch's corner clamps bolt to it; the chargers and the power
strip stick to it with hook-and-loop. Cases A and B use the same plate, so order **two**.

![Mounting plate drawing](plate-drawing.svg)

| File | Use |
|---|---|
| [`plate.dxf`](plate.dxf) | Cut file: AutoCAD R12, mm, one layer, closed outlines only (no text or dimensions) |
| [`plate-2.29mm.step`](plate-2.29mm.step) | 3D model at 0.090 in, for SendCutSend's 5052 aluminium |
| [`plate-2.5mm.step`](plate-2.5mm.step) | 3D model at 2.5 mm, for JLCCNC (which needs a STEP file for every order) |
| [`plate-drawing.pdf`](plate-drawing.pdf) | A3 drawing with a coordinate table for every hole, and the notes below |
| [`plate.py`](plate.py) | Source: writes all of the above and checks the fit |

## The part

- **Plate:** 736 x 378 mm with R25 corners. That leaves about 7.8 mm to each wall of the
  751.6 x 393.7 mm interior (Pelican's figure).
- **A1–A16:** Ø4.5 mm holes (M4 clearance) for the four stack bases. Each base has 4 holes:
  16 mm apart across the base and 115.8 mm apart along it.
- **B1–B8:** 4.5 x 10.5 mm slots, one under each foot of the four switch corner clamps.
  - Each slot runs across the box edge and the clamp's own slot runs along it.
  - Together they let a clamp move ±3 mm and ±5 mm, enough for a switch that isn't exactly
    440 x 180 mm.
- **C1:** a 390 x 130 mm lightening cutout under the switch, which rests on a 25 mm ledge
  around it.
- **C2:** a 70 x 110 mm finger hole in the "keep clear" area, for lifting the plate out.

All positions are in the drawing's table, from the front-left corner (latch side, left end).

## Ordering

Pick one of these materials:

| Material | Vendor | Plate weight | Notes |
|---|---|---|---|
| 5052-H32 aluminium, 0.090 in (2.29 mm) | SendCutSend | 1.34 kg (3.0 lb) | Recommended. Fibre-laser cut. |
| 5052 aluminium, 2.5 mm | JLCCNC | 1.47 kg (3.2 lb) | Upload `plate-2.5mm.step`, plus `plate.dxf` if asked for a 2D file |
| ABS, 0.187 in (4.75 mm) | SendCutSend | 1.08 kg (2.4 lb) | CNC-routed: expect small tabs on the edges to sand off |

### SendCutSend

1. Upload `plate.dxf`, and choose **mm** when it asks for units.
2. The preview should show a 736 x 378 mm part with 16 holes, 8 slots and 2 cutouts.
3. Choose the material and thickness, and quantity 2.
4. Add **deburring** if offered. Otherwise deburr the edges yourself.

### JLCCNC

1. Order sheet-metal laser cutting.
2. Upload `plate-2.5mm.step` (and `plate.dxf` as the 2D file if asked).
3. Choose 5052 aluminium at 2.5 mm, and quantity 2.

### Vendor limits checked (December 2026)

- **SendCutSend:**
  - It stocks 5052 at 0.090 in, and its instant-quote size for that thickness is 56 x 44 in.
  - It prefers DXF at 1:1 with closed outlines on one layer, and the file meets that.
  - Its minimum laser hole is half the thickness, and 4.5 mm is well above that.
- **JLCCNC:**
  - It lists 5052 in 2.0, 2.5 and 3.0 mm (not 0.090 in), with a maximum length of 800 mm.
  - Its minimum hole is half the thickness and at least 1 mm.
  - It requires a 3D STEP file.

Vendors change their limits, so check the instant quote before you pay.

## Assembly

- **Bolt length:** the bolt must pass the 3 mm base or clamp flange, the plate and the whole
  5 mm nylock nut, or the nylon never grips and the nut backs off in transit:
  - aluminium plate (2.3–2.5 mm): M4 x 12;
  - 3/16 in (4.75 mm) ABS: M4 x 16;
  - 1/4 in (6.35 mm) ABS cut by hand: M4 x 20.

  Put a large (penny) washer under each nut on an ABS plate.
- **Stack bases:** an M4 bolt (length above) goes down through each base flange and the plate,
  with an M4 nylock nut underneath (16 per plate). The nuts press into the bottom foam.
  - If your vendor offers PEM press-in nuts, you can have M4 nuts fitted instead. Resize the A
    holes to the size the vendor's hardware page gives.
- **Switch:** the four corner clamps hold it, with M4 bolts (length above) and nylock nuts in
  slots B1–B8 (8 per plate). Its RJ45 ports face the stacks.
  - Set the clamps snug against the switch before you tighten them.
- **Chargers and power strip:** stick them on with 50 mm acrylic-adhesive hook-and-loop (3M
  Dual Lock or similar, not rubber adhesive, which creeps when hot), where the drawing shows, and
  run a hook-and-loop strap over each one as a backup. Rubber adhesive lets go in a hot hold,
  and a loose charger is a hammer next to the stacks.
- **Fitting the plate:** add two strips of hook-and-loop under the plate, to the bottom foam,
  so the plate can't shift. Lift it out by the finger hole (C2) and the switch.

## Changing the layout

The part positions live in `plate.py`, and `docs/packing/build.py` reads them from there. The
packing diagrams and the plate therefore always match.

- **Bolt patterns:** they come from `hardware/3d/pihpc_parts.scad` (`stackbase`, `clamp`).
  Change both together.
- **Fit checks:** after any change, run the commands below. The script checks that:
  - every hole is at least twice the thickest material's thickness from an edge or a cutout;
  - every part sits inside the rounded outline;
  - no two parts overlap.

  It exits non-zero if a check fails.

```bash
python3 hardware/plate/plate.py --pdf
```

```bash
python3 hardware/plate/plate.py --step   # needs CadQuery: pip install cadquery
```

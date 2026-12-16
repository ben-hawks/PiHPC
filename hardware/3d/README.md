# PiHPC printed parts

All parts come from one parametric OpenSCAD file, [`pihpc_parts.scad`](pihpc_parts.scad). The STL
files here are exported from it. To change a size, edit the constants at the top of the file and
re-export:

```bash
for p in stackbase clamp sdbox blade rack4; do openscad -D "part=\"$p\"" --export-format binstl -o $p.stl pihpc_parts.scad; done
```

![Preview](preview.png)

## Main build (GeeekPi acrylic stacks)

| Part | File | Size (mm) | Print | Hardware |
|---|---|---|---|---|
| Stack base | `stackbase.stl` | 131 x 79 x 8 | 8 (4 per compute case) | 4 M4 bolts each, one 25 mm hook-and-loop strap |
| Corner clamp | `clamp.stl` | 36 x 36 x 48 | 8 (4 per cabinet switch) | 2 M4 bolts each |
| SD card box | `sdbox.stl` | 66 x 20 x 14 | 1 | none |

- **Stack base:** the pocket fits the stack's 100 x 72 mm bottom plate, using the vendor's figure, with 0.8 mm of clearance. Measure your plate first; if it differs, change `STACK_L` and `STACK_W`. Its four M4 holes sit 16 mm apart across the base and 115.8 mm apart along it, centred in the flanges; the laser-cut mounting plate ([`../plate/`](../plate/)) uses the same pattern, so change both together.
- **Corner clamp:** `BOX_H` is 44.5 mm, for the SG2218 / TL-SG2218 (44 mm tall). To hold a different box, set `BOX_H` to its measured height plus 0.5 mm.

## Optional: blade racks instead of stacks

| Part | File | Size (mm) | Print | Hardware |
|---|---|---|---|---|
| Blade (sled) | `blade.stl` | 66 x 117 x 8.4 | 1 per Pi | 4 M2.5 x 6 mm self-tapping screws (or heat-set inserts: set `SCREW_D` to 3.5) |
| Rack, 4 slots | `rack4.stl` | 71.5 x 126 x 111 | 4 per compute case | 4 M4 bolts, one 80 mm 5 V fan (71.5 mm hole spacing) |

- **How it works:** each Pi stands on edge on a blade that lifts out of the rack by its tab, so swapping a node takes seconds and nothing unscrews. The HDMI and power edge faces the front, which an arrow engraved on the blade marks. The fan on the back wall pulls air front to back between the boards. Power the fan from the 5 V and GND pins of a Pi in that rack.
- **Fit:** in OpenSCAD, a fully populated rack shows no overlap between boards, blades and rack. That check includes the USB/Ethernet overhang, the microSD card and the solder pins, with the board's tallest part at 16 mm from the Raspberry Pi mechanical drawing. Lifting a populated blade 60 mm out of its slot hits nothing.
- **Ethernet height:** the Ethernet jacks face up. Use 90° up-angle patch cables so the plugs stay below the tabs. Straight plugs need about 2.5 in above the jacks and would press into the lid foam.
- **Status:** this option is designed and checked in CAD but not yet printed. The acrylic stacks are the tested-on-paper default. Print one rack and one blade and fit a real Pi before printing the rest.

## Print settings

- **Material:** PETG or ASA, **not PLA**. A case in a hot car or a cargo hold can pass 55 °C, where PLA creeps and the parts loosen.
- **Slicer settings:** 0.2 mm layers, 4 walls, 25 % gyroid infill, no supports.
- **Orientation:**
  - Stack base: on its floor.
  - Clamp: on its feet.
  - SD box: on its base.
  - Blade: flat, bosses up.
  - Rack: on its floor. It fits a 180 mm bed.
- **Holes:** the M4 holes are 4.5 mm and the fan screw holes 4.3 mm.

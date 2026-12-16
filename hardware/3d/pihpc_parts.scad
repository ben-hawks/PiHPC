// PiHPC printed parts for the travel cases. All sizes in mm.
//
//   openscad -D 'part="blade"' -o blade.stl pihpc_parts.scad
//   parts: stackbase, clamp, sdbox (main build); blade, rack4 (optional racks); all (preview)
//
// Print in PETG or ASA, not PLA: a case left in a hot car or cargo hold can
// pass 55 C, where PLA creeps and the blades loosen. 0.2 mm layers,
// 4 walls, 25 % infill. Print the blade flat, the rack standing on its floor,
// the clamp on its foot, the SD box on its base. No supports needed.
//
// Raspberry Pi 3B and 4B share the board outline (85 x 56) and mounting
// holes (58 x 49, M2.5), so the same blade carries the Pi 4 head node.

part = "all";
$fn = 48;

// ---- Raspberry Pi board -----------------------------------------------------
PI_L = 85; PI_W = 56;                         // board outline
PI_HOLES = [[3.5, 3.5], [61.5, 3.5], [3.5, 52.5], [61.5, 52.5]];   // along L, along W
PI_TOP = 16;                                  // tallest part above the board: USB, 16.0 (mechanical drawing)

// ---- blade (sled) -----------------------------------------------------------
PLATE = 2.4;                                  // sled plate thickness
BOSS_H = 6;  BOSS_D = 6.5;  SCREW_D = 2.2;    // M2.5 self-tapping (or 3.5 for heat-set inserts); board holes are 2.75
BLADE_X = 66;                                 // front-back depth of the blade
BLADE_Y = 104;                                // height of the plate, before the tab
BX = 5; BY = 10;                              // board position on the plate
TAB_W = 14; TAB_H = 13;                       // lift tab at the back top corner

// ---- rack -------------------------------------------------------------------
PITCH = 30;                                   // blade spacing: plate + boss + board + parts + air
SLOTS = 4;
WALL = 3;
CLEAR = 0.6;                                  // slot clearance around the plate
FLOOR = 3;
GAP = 0.5;                                    // between the blade's back edge and the fan wall
RAIL_H = 6;
RACK_L = SLOTS * PITCH + 2 * WALL;            // 126
RACK_H = FLOOR + BLADE_Y + 4;                 // to the top of the comb (board top + port overhang clears it)
FAN = 80; FAN_HOLE = 76; FAN_SCREWS = 71.5;   // standard 80 mm fan

function slot_y(i) = WALL + (i + 1) * PITCH - PLATE - 1.5;  // plate sits at the +Y end of its cell; parts face -Y

module rounded_square(size, r) {
    offset(r) offset(-r) square(size);
}

module blade() {
    difference() {
        union() {
            linear_extrude(PLATE) difference() {
                union() {
                    rounded_square([BLADE_X, BLADE_Y], 3);
                    translate([0, BLADE_Y - 6]) rounded_square([TAB_W, TAB_H + 6], 3);
                }
                // SD card access (the card faces down, toward the rack floor)
                translate([20, -1]) square([26, BY - 1]);
                // airflow and weight: window under the board, clear of the bosses
                translate([BX + 10, BY + 12]) rounded_square([PI_W - 20, 40], 4);
                translate([BX + 10, BY + 60]) rounded_square([PI_W - 20, 18], 4);
                // finger hole in the tab
                translate([TAB_W / 2, BLADE_Y + TAB_H - 7]) circle(d = 7);
            }
            for (h = PI_HOLES)
                translate([BX + h[1], BY + h[0], 0]) cylinder(d = BOSS_D, h = PLATE + BOSS_H);
        }
        for (h = PI_HOLES)
            translate([BX + h[1], BY + h[0], -1]) cylinder(d = SCREW_D, h = PLATE + BOSS_H + 2);
        // engraved arrow: this edge (HDMI and power) faces the front of the case
        translate([BLADE_X - 9, BLADE_Y / 2, PLATE - 0.6]) linear_extrude(1)
            polygon([[0, -6], [6, 0], [0, 6]]);
    }
}

module rack4() {
    gx = PLATE + CLEAR;                       // groove width
    difference() {
        union() {
            // floor
            translate([-WALL - GAP, 0, 0]) cube([BLADE_X + WALL + GAP + 2, RACK_L, FLOOR]);
            // back wall (fan wall)
            translate([-WALL - GAP, 0, 0]) cube([WALL, RACK_L, RACK_H]);
            // end walls
            for (y = [0, RACK_L - WALL]) translate([-WALL - GAP, y, 0]) cube([BLADE_X + WALL + GAP + 2, WALL, RACK_H]);
            // floor rails, back and front
            for (x = [[0, 16], [BLADE_X - 16, 16]]) translate([x[0], 0, FLOOR]) cube([x[1], RACK_L, RAIL_H]);
            // top comb along the back: only behind the board (x < BX), so a
            // populated blade drops in past it
            translate([-WALL - GAP, 0, RACK_H - 8]) cube([WALL + GAP + BX - 1.5, RACK_L, 8]);
            // front top tie bar keeps the end walls square
            translate([BLADE_X - 4, 0, RACK_H - 5]) cube([6, RACK_L, 5]);
        }
        for (i = [0 : SLOTS - 1]) {
            y = slot_y(i) - CLEAR / 2;
            // grooves in the rails
            translate([-1, y, FLOOR]) cube([BLADE_X + 2, gx, RAIL_H + 1]);
            // slots through the comb and the front tie bar
            translate([-1, y, RACK_H - 9]) cube([BLADE_X + 4, gx, 10]);
            // bolt holes (M4) to the mounting plate, between blades
            translate([33, slot_y(i) - 13, -1]) cylinder(d = 4.5, h = FLOOR + 2);
        }
        // fan opening and screw holes in the back wall
        translate([-WALL - GAP - 1, RACK_L / 2, FLOOR + BLADE_Y / 2]) rotate([0, 90, 0]) {
            cylinder(d = FAN_HOLE, h = WALL + 2);
            for (a = [-1, 1], b = [-1, 1])
                translate([a * FAN_SCREWS / 2, b * FAN_SCREWS / 2, 0]) cylinder(d = 4.3, h = WALL + 2);
        }
        // windows in the end walls (weight; side airflow when a module stands alone)
        for (y = [-1, RACK_L - WALL - 1])
            translate([18, y, FLOOR + RAIL_H + 8]) cube([BLADE_X - 36, WALL + 2, RACK_H - FLOOR - RAIL_H - 26]);
        // cable pass under the comb for the fan lead
        translate([-WALL - GAP - 1, RACK_L - 20, FLOOR]) cube([WALL + 2, 10, 6]);
    }
}

// Corner clamp: holds a box (switch, charger, SSD) down on the mounting plate.
// Set BOX_H to the measured height of the box plus 0.5. Print 4 per box.
BOX_H = 44.5;                                 // TL-SG2218 is 44; measure your chargers
module clamp(h = BOX_H) {
    t = 3; arm = 22; lip = 6; foot = 14;
    difference() {
        union() {
            // two walls of the corner
            cube([arm, t, h + t]);
            cube([t, arm, h + t]);
            // lips over the top edges, with a soft-fit chamfer
            translate([0, 0, h]) cube([arm, lip + t, t]);
            translate([0, 0, h]) cube([lip + t, arm, t]);
            // feet outward, each with a slot for an M4 bolt
            translate([0, -foot, 0]) cube([arm, foot, t]);
            translate([-foot, 0, 0]) cube([foot, arm, t]);
            translate([-foot, -foot, 0]) cube([foot, foot, t]);
        }
        hull() for (x = [6, 16]) translate([x, -foot / 2, -1]) cylinder(d = 4.5, h = t + 2);
        hull() for (y = [6, 16]) translate([-foot / 2, y, -1]) cylinder(d = 4.5, h = t + 2);
    }
}

// Stack base: locates a GeeekPi 4-layer acrylic stack (bottom plate 100 x 72 mm,
// vendor spec) on the mounting plate. Four M4 bolts hold the base down; a 25 mm
// hook-and-loop strap passes through the two slots and over the top plate, so
// the stack cannot lift or rattle. Measure your bottom plate and set STACK_*.
STACK_L = 100; STACK_W = 72; FIT = 0.8;        // pocket = plate + FIT
module stackbase() {
    t = 3; lip = 5; fl = 12;                   // floor, pocket wall height, bolt flange
    L = STACK_L + FIT + 2 * t; W = STACK_W + FIT + 2 * t;
    difference() {
        union() {
            rounded_cube_xy([L, W, t + lip], 3);
            // bolt flanges on the short ends
            for (x = [-fl, L - 3]) translate([x, W / 2 - 15, 0]) rounded_cube_xy([fl + 3, 30, t], 3);
        }
        // pocket for the bottom acrylic plate
        translate([t, t, t]) cube([STACK_L + FIT, STACK_W + FIT, lip + 1]);
        // weight and airflow window (the bottom Pi's underside)
        translate([t + 12, t + 10, -1]) rounded_cube_xy([STACK_L + FIT - 24, STACK_W + FIT - 20, t + 2], 4);
        // strap slots through the long walls, 27 x 4 mm
        for (y = [-1, W - t - 1]) translate([L / 2 - 13.5, y, t]) cube([27, t + 2, 4]);
        // M4 bolt holes, centred in the flanges: 16 mm apart across the base, L + 9
        // (115.8 mm) apart along it. The laser-cut mounting plate (hardware/plate) uses
        // the same pattern, so change both together.
        for (x = [-(fl - 3) / 2, L + (fl - 3) / 2], dy = [-8, 8]) translate([x, W / 2 + dy, -1]) cylinder(d = 4.5, h = t + 2);
    }
}

// Spare microSD cards: 8 labelled slots, sits in the service case spares box.
module sdbox() {
    n = 8; sx = 12.2; sz = 1.6; pitch = 7.5; depth = 11;
    L = n * pitch + 6; W = sx + 8; H = depth + 3;
    difference() {
        rounded_cube_xy([L, W, H], 3);
        for (i = [0 : n - 1]) translate([4 + i * pitch, (W - sx) / 2, H - depth]) cube([sz, sx, depth + 1]);
        // finger scallop to lift cards
        translate([-1, W / 2, H + 4]) rotate([0, 90, 0]) cylinder(r = 7, h = L + 2);
        // label recess on the front face
        translate([6, -0.01, 2]) cube([L - 12, 0.8, 5]);
    }
}

module rounded_cube_xy(size, r) {
    linear_extrude(size[2]) rounded_square([size[0], size[1]], r);
}

if (part == "stackbase") stackbase();
else if (part == "blade") blade();
else if (part == "rack4") rack4();
else if (part == "clamp") clamp();
else if (part == "sdbox") sdbox();
else if (part == "all") {
    // preview: a rack with four blades in place, a clamp and the SD box
    color("#9fb7d6") rack4();
    for (i = [0 : SLOTS - 1])
        color("#e8a33d") translate([0, slot_y(i) + PLATE, FLOOR]) rotate([90, 0, 0]) blade();
    color("#7fbf8f") translate([110, 20, 0]) clamp();
    color("#c8b6e2") translate([110, 80, 0]) sdbox();
    color("#d8c27a") translate([0, -110, 0]) stackbase();
}

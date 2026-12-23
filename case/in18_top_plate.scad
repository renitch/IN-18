// IN-18 nixie clock (KiCadPro10 board, 265 x 76 mm) - 3D-printable top plate with tube collars
//
// Same design as the IN-14 top plate (IN-14/final_rev1.3C1/case/in14_case.scad, part "top_plate"):
// a 2 mm stadium-shaped plate along the tube row, edge blended down by a concave fillet, one
// truncated-cone collar per tube.
//
// The whole plate is 273 mm long, so it is split into three parts, one per tube pair:
//   left (V1 V2 hours) | middle (V3 V4 minutes) | right (V5 V6 seconds)
// The seams are midway between the pairs, so no collar is cut. Seen from above each seam is one
// straight line. The joint is underneath: dovetail tabs in the lower half of the plate
// drop into pockets in the next part. They set the tube pitch across the seam.
//
//   openscad -o top_plate_1_hours.stl   -D 'part="left"'   in18_top_plate.scad
//   openscad -o top_plate_2_minutes.stl -D 'part="middle"' in18_top_plate.scad
//   openscad -o top_plate_3_seconds.stl -D 'part="right"'  in18_top_plate.scad
//
// Coordinates: board frame of tools/generate_drawings.py (X along the board, 0 at the ESP end;
// Y = 0 at the IC edge = front), seen from the component side. Z = 0 is the plate underside.

part = "assembly";   // "left" | "middle" | "right" | "assembly" | "exploded" | "check_parts" | "check_tubes"

/* [Tubes - FROZEN positions, copied from TUBE_X / TUBE_Y] */
tube_x  = [23, 63, 115, 155, 207, 247];
tube_y  = 51;
glass_d = 31;                   // IN-18 outline drawing: 31 max

/* [Plate and collars] */
tp_t        = 2.0;              // plate thickness
collar_h    = 10;               // collar height above the plate; digits start 13 mm above the glass base
collar_d1   = 37;               // collar outer diameter at the plate
collar_d2   = 34.6;             // collar outer diameter at the top
collar_bore = 32;               // glass + 1.0 clearance
collar_lip  = 0.6;              // 45-degree chamfer on the top edge of the bore
tp_blend    = 6;                // width of the edge fillet
tp_edge     = 0.4;              // plate thickness at the outer edge
tp_steps    = 12;               // fillet facets

/* [Seams] */
seam_x    = [89, 181];          // midway between the tube pairs
seam_gap  = 0.1;                // total gap between two parts
relief    = 0.4;                // chamfer on the underside of the seam (room for "elephant's foot")
tab_dy    = 9;                  // tab centres, +/- from the tube line
tab_len   = 6;
tab_w1    = 7;                  // dovetail width at the seam
tab_w2    = 10;                 // dovetail width at the tip
tab_t     = 1.0;                // tab thickness (lower half of the plate)
tab_fit   = 0.15;               // pocket clearance per side
tab_fit_z = 0.2;                // pocket clearance above the tab

$fn = 128;
eps = 0.01;

// thickness at distance d outside the full-thickness area (concave, quadratic)
function tp_h(d) = tp_edge + (tp_t - tp_edge) * pow(1 - d / tp_blend, 2);

// half cross-section of the plate, from the tube line outwards
function half_profile() = concat([[0, 0], [0, tp_t]],
    [for (i = [0 : tp_steps]) let (d = tp_blend * i / tp_steps) [collar_d1 / 2 + d, tp_h(d)]],
    [[collar_d1 / 2 + tp_blend, 0]]);

// plate between x0 and x1 with the collars of pair i; round ends under V1 and V6
module pair_body(i, x0, x1) {
    difference() {
        union() {
            translate([x0, tube_y, 0]) rotate([90, 0, 90]) linear_extrude(x1 - x0)
                polygon([for (k = [1 : tp_steps + 3]) half_profile()[k],
                         for (k = [tp_steps + 3 : -1 : 2]) [-half_profile()[k][0], half_profile()[k][1]]]);
            if (i == 0) translate([tube_x[0], tube_y, 0]) rotate_extrude() polygon(half_profile());
            if (i == 2) translate([tube_x[5], tube_y, 0]) rotate_extrude() polygon(half_profile());
            for (t = [0, 1]) translate([tube_x[2 * i + t], tube_y, tp_t - eps])
                cylinder(d1 = collar_d1, d2 = collar_d2, h = collar_h + eps);
        }
        for (t = [0, 1]) translate([tube_x[2 * i + t], tube_y, 0]) rotate_extrude()   // bore + lip
            polygon([[0, -1], [collar_bore / 2, -1], [collar_bore / 2, tp_t + collar_h - collar_lip],
                     [collar_bore / 2 + collar_lip + 1, tp_t + collar_h + 1], [0, tp_t + collar_h + 1]]);
    }
}

// dovetails pointing to +X from seam s; grow > 0 makes the pocket
module tabs(s, h, grow = 0) {
    for (dy = [-tab_dy, tab_dy]) translate([s, tube_y + dy, 0]) linear_extrude(h) offset(delta = grow)
        polygon([[-1, -tab_w1 / 2], [0, -tab_w1 / 2], [tab_len, -tab_w2 / 2],
                 [tab_len, tab_w2 / 2], [0, tab_w1 / 2], [-1, tab_w1 / 2]]);
}

module segment(i) {             // 0 left, 1 middle, 2 right
    x0 = i == 0 ? tube_x[0] : seam_x[i - 1] + seam_gap / 2;
    x1 = i == 2 ? tube_x[5] : seam_x[i] - seam_gap / 2;
    difference() {
        union() {
            difference() {
                pair_body(i, x0, x1);
                for (x = i == 0 ? [x1] : i == 2 ? [x0] : [x0, x1]) translate([x, 0, 0]) rotate([0, 45, 0])
                    cube([relief * sqrt(2), 400, relief * sqrt(2)], center = true);
            }
            if (i < 2) tabs(seam_x[i], tab_t);
        }
        if (i > 0) translate([0, 0, -eps]) tabs(seam_x[i - 1], tab_t + tab_fit_z + eps, tab_fit);
    }
}

module tubes(d = glass_d) { for (x = tube_x) translate([x, tube_y, 0]) cylinder(d = d, h = 60); }

if (part == "left") segment(0);
else if (part == "middle") translate([-seam_x[0], 0, 0]) segment(1);
else if (part == "right") translate([-seam_x[1], 0, 0]) segment(2);
else if (part == "check_parts") { intersection() { segment(0); segment(1); } intersection() { segment(1); segment(2); } }
else if (part == "check_tubes") intersection() { for (i = [0 : 2]) segment(i); tubes(); }
else {
    k = part == "exploded" ? 16 : 0;
    color("sienna") translate([-k, 0, 0]) segment(0);
    color("peru") segment(1);
    color("sienna") translate([k, 0, 0]) segment(2);
}

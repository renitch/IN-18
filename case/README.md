# 3D-printed top plate (IN-18 clock, KiCadPro10)

The IN-14 top plate (`IN-14/final_rev1.3C1/case/`) scaled to six IN-18 tubes and split into three printable parts.

| File | Tubes | Size (mm) |
|---|---|---|
| `top_plate_1_hours.stl` | V1, V2 (x 23, 63) | 96.5 x 49 x 12 |
| `top_plate_2_minutes.stl` | V3, V4 (x 115, 155) | 98 x 49 x 12 |
| `top_plate_3_seconds.stl` | V5, V6 (x 207, 247) | 90.5 x 49 x 12 |
| `in18_top_plate.scad` | source, all dimensions are parameters | assembled: 273 x 49 x 12 |

- **Plate:** 2 mm, edge blended down to 0.4 mm by a 6 mm concave fillet.
- **Collars:** 10 mm tall, 37 mm across at the plate, 34.6 mm at the top, bore **32 mm** (IN-18 glass: 31 mm max on the outline drawing). The digits start 13 mm above the glass base; the plate and collar are 12 mm together, so they don't cover the digits if the plate underside is level with the glass base or lower.
- **Seams:** at x = 89 and 181, midway between the tube pairs. Straight line on top; two dovetail tabs per seam underneath, in the lower half of the plate.
- **Overhang:** the assembled plate runs from x = -1.5 to 271.5, so it passes the 265 mm board by 1.5 mm at V1 and 6.5 mm at V6.

**Print:** flat, collars up, no supports (the 10 mm wide pocket roofs are bridged), 0.2 mm layers.

**Join:** lay part 1 flat, lower part 2 onto its tabs, then part 3 onto part 2. Glue the tabs. If they are tight, raise `tab_fit` (0.15 mm per side).

**Before printing all three:** print part 3 and try it on two tubes. The glass size comes from a drawing, not from a measurement of your tubes. If needed, change `collar_bore`.

```sh
openscad -o top_plate_1_hours.stl   -D 'part="left"'   in18_top_plate.scad
openscad -o top_plate_2_minutes.stl -D 'part="middle"' in18_top_plate.scad
openscad -o top_plate_3_seconds.stl -D 'part="right"'  in18_top_plate.scad
```

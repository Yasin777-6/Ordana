"""Ordana Sak v0 belt pack: 3D-printable case for the vest driver board.

Holds the 100 x 64 mm driver PCB (hardware/kicad/ordana_vest.kicad_pcb) with an
ESP32-DevKitC plugged into female headers. Has a belt loop for a belt up to
40 mm wide, a port for the ESP32 USB cable, a port for the USB-C power-bank
lead, and a slot for the 8 motor leads.

Run headless with FreeCAD (writes STEP + STL next to this file):

    "%LOCALAPPDATA%\\Programs\\FreeCAD 26.3\\bin\\freecadcmd.exe" hardware/enclosure/belt_pack.py

All sizes in mm. Change the numbers below and rerun.
"""

import os

import FreeCAD as App
import Mesh
import Part

V = App.Vector

# --- parameters -------------------------------------------------------------
PCB_L, PCB_W, PCB_T = 100.0, 64.0, 1.6  # hardware/kicad/ordana_vest.kicad_pcb
PCB_HOLE_INSET = 3.5                    # M2 holes, centre distance from each board edge
STANDOFF_H = 4.0                        # room for solder joints under the board
STANDOFF_D, STANDOFF_HOLE = 5.0, 1.8    # M2 self-tapping screws
END_ZONE = 8.0                          # free space at each end for screw posts and cables
SIDE_GAP = 2.0                          # clearance between board edge and wall
INNER_H = 24.0                          # devkit on headers is ~19 mm above the floor
WALL, FLOOR = 2.0, 2.0
CORNER_R = 3.0

POST_D, POST_HOLE = 6.0, 2.5            # lid screws: M3 x 8 self-tapping
LID_T, LIP_H, LIP_GAP = 2.0, 2.0, 0.25
LID_SCREW_CLEAR = 3.4

# Ports on the -X end. +Y in the case = the board edge nearest the ESP32 USB-C label side (U1 row 1).
DEVKIT_USB = dict(y=7.3, z_above_board=11.5, w=13.0, h=9.0)    # ESP32 USB cable to the laptop
POWER_USB = dict(y=-20.0, z_above_board=1.6, w=13.5, h=8.0)   # USB-C lead from the power bank
# Motor lead slot on the +X end.
MOTOR_SLOT = dict(w=48.0, h=7.0, z_above_floor=11.0)

BELT_W, BELT_T = 42.0, 4.5              # tunnel for a belt up to 40 mm x 4 mm
LOOP_LEN, LOOP_PLATE = 34.0, 2.5

# --- derived sizes ----------------------------------------------------------
IN_L = PCB_L + 2 * END_ZONE
IN_W = PCB_W + 2 * SIDE_GAP
OUT_L, OUT_W = IN_L + 2 * WALL, IN_W + 2 * WALL
OUT_H = INNER_H + FLOOR
BOARD_TOP_Z = FLOOR + STANDOFF_H + PCB_T


def rounded_box(length, width, height, radius, z=0.0):
    """Box centred on X/Y with vertical edges rounded."""
    box = Part.makeBox(length, width, height, V(-length / 2, -width / 2, z))
    if radius > 0:
        edges = [e for e in box.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1e-6]
        box = box.makeFillet(radius, edges)
    return box


def cyl(d, h, x, y, z):
    return Part.makeCylinder(d / 2, h, V(x, y, z))


def port_cut(y, z_centre, w, h, x_wall):
    """Rectangular hole through the end wall at x_wall (sign gives the end)."""
    x0 = x_wall - WALL - 1 if x_wall > 0 else x_wall - 1
    return Part.makeBox(WALL + 2, w, h, V(x0, y - w / 2, z_centre - h / 2))


def make_base():
    shell = rounded_box(OUT_L, OUT_W, OUT_H, CORNER_R)
    cavity = rounded_box(IN_L, IN_W, OUT_H, max(CORNER_R - WALL, 0.5), z=FLOOR)
    base = shell.cut(cavity)

    # PCB standoffs
    hx, hy = PCB_L / 2 - PCB_HOLE_INSET, PCB_W / 2 - PCB_HOLE_INSET
    for sx in (-1, 1):
        for sy in (-1, 1):
            post = cyl(STANDOFF_D, STANDOFF_H, sx * hx, sy * hy, FLOOR - 0.01)
            base = base.fuse(post)
            base = base.cut(cyl(STANDOFF_HOLE, STANDOFF_H + 1, sx * hx, sy * hy, FLOOR + 0.6))

    # Lid screw posts in the end zones, against the side walls
    px = IN_L / 2 - END_ZONE / 2
    py = IN_W / 2 - POST_D / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.fuse(cyl(POST_D, INNER_H - LIP_H - 0.3, sx * px, sy * py, FLOOR - 0.01))
            base = base.cut(cyl(POST_HOLE, INNER_H, sx * px, sy * py, FLOOR + 3))

    # Ports
    xw = -OUT_L / 2
    for p in (DEVKIT_USB, POWER_USB):
        base = base.cut(port_cut(p["y"], BOARD_TOP_Z + p["z_above_board"], p["w"], p["h"], xw))
    m = MOTOR_SLOT
    base = base.cut(port_cut(0.0, FLOOR + m["z_above_floor"], m["w"], m["h"], OUT_L / 2))
    # zip-tie bar for strain relief, just inside the motor slot
    for sy in (-1, 1):
        base = base.cut(Part.makeBox(3.0, 4.0, FLOOR + 0.02,
                                     V(IN_L / 2 - 6.0, sy * (m["w"] / 2 - 2.0) - 2.0, -0.01)))

    # Belt loop under the floor: two side rails and a plate, open at both X ends
    half = BELT_W / 2
    rail_t = 3.0
    for sy in (-1, 1):
        y0 = half if sy > 0 else -half - rail_t
        base = base.fuse(Part.makeBox(LOOP_LEN, rail_t, BELT_T + 0.01,
                                      V(-LOOP_LEN / 2, y0, -BELT_T)))
    base = base.fuse(Part.makeBox(LOOP_LEN, BELT_W + 2 * rail_t, LOOP_PLATE,
                                  V(-LOOP_LEN / 2, -half - rail_t, -BELT_T - LOOP_PLATE)))
    return base.removeSplitter()


def make_lid():
    plate = rounded_box(OUT_L, OUT_W, LID_T, CORNER_R)
    lip_out = rounded_box(IN_L - 2 * LIP_GAP, IN_W - 2 * LIP_GAP, LIP_H, max(CORNER_R - WALL, 0.5),
                          z=-LIP_H)
    lip_in = rounded_box(IN_L - 2 * LIP_GAP - 3.0, IN_W - 2 * LIP_GAP - 3.0, LIP_H + 0.02, 0.5,
                         z=-LIP_H - 0.01)
    lid = plate.fuse(lip_out.cut(lip_in))
    px = IN_L / 2 - END_ZONE / 2
    py = IN_W / 2 - POST_D / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            # notch the lip around each post, then the screw hole
            lid = lid.cut(cyl(POST_D + 1.0, LIP_H + 0.02, sx * px, sy * py, -LIP_H - 0.01))
            lid = lid.cut(cyl(LID_SCREW_CLEAR, LID_T + LIP_H + 1, sx * px, sy * py, -LIP_H - 0.5))
            lid = lid.cut(Part.makeCone(LID_SCREW_CLEAR / 2, 3.2, 1.2, V(sx * px, sy * py, LID_T - 1.2)))
    # three small vent slots
    for i in range(3):
        lid = lid.cut(Part.makeBox(16.0, 1.6, LID_T + 1, V(-8.0, -6.0 + i * 6.0, -0.5)))
    return lid.removeSplitter()


def export(shape, name, out_dir):
    step = os.path.join(out_dir, name + ".step")
    stl = os.path.join(out_dir, name + ".stl")
    shape.exportStep(step)
    mesh = Mesh.Mesh(shape.tessellate(0.05))
    mesh.write(stl)
    bb = shape.BoundBox
    print("%-14s %6.1f x %5.1f x %5.1f mm  volume %6.1f cm3  valid=%s" % (
        name, bb.XLength, bb.YLength, bb.ZLength, shape.Volume / 1000.0, shape.isValid()))


def main():
    out_dir = os.environ.get("ORDANA_OUT") or os.getcwd()
    export(make_base(), "belt_pack_base", out_dir)
    lid = make_lid()
    # place the lid flat side down for printing
    lid.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    export(lid, "belt_pack_lid", out_dir)


main()

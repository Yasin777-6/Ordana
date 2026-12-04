"""Ordana Sak v0 wearable parts: vibration pad pod and magnetic collar camera pod.

Run headless with FreeCAD from this folder (writes STEP + STL here):

    "%LOCALAPPDATA%\\Programs\\FreeCAD 26.3\\bin\\freecadcmd.exe" wearables.py

Parts:
  pad_pod_body / pad_pod_cap   holds one 10 mm coin motor; sew the flange to the shirt (x8)
  collar_pod_body / _back      houses a 32 x 32 mm USB camera board, 4 magnets in the back
  collar_base                  sewn under the collar; its magnets hold the pod (removable)

All sizes in mm.
"""

import math
import os

import FreeCAD as App
import Mesh
import Part

V = App.Vector

# --- pad pod ----------------------------------------------------------------
MOTOR_D, MOTOR_H = 10.0, 3.6          # 1027 / 1034 coin motor
POD_D = 30.0                          # flange diameter
POD_BODY_D = 18.0
POD_SKIN_T = 1.2                      # skin-side wall: thin so the buzz comes through
POD_H = MOTOR_H + POD_SKIN_T + 1.0
FLANGE_T = 1.4
SEW_HOLE_D, SEW_HOLES = 1.8, 8
CABLE_NOTCH_W = 2.6
CAP_T, CAP_LIP = 1.0, 1.0
FIT = 0.15

# --- collar camera pod --------------------------------------------------------
CAM_BOARD = 32.0                      # common USB camera board (OV2710 / IMX291 / OV5640 "32x32")
CAM_HOLE_PITCH, CAM_HOLE_D = 28.0, 2.2
CAM_DEPTH = 22.0                      # board + M12 lens holder + lens
LENS_D = 16.5
WALL = 2.0
MAGNET_D, MAGNET_T = 10.2, 3.1        # 10 x 3 mm neodymium discs, glued in
CABLE_D = 5.0
COLLAR_BASE_T = 4.5


def rbox(lx, ly, lz, r, x=0.0, y=0.0, z=0.0):
    b = Part.makeBox(lx, ly, lz, V(x - lx / 2, y - ly / 2, z))
    vert = [e for e in b.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1e-6]
    return b.makeFillet(r, vert) if r > 0 else b


def cyl(d, h, x=0.0, y=0.0, z=0.0, axis=None):
    return Part.makeCylinder(d / 2, h, V(x, y, z), axis or V(0, 0, 1))


# ---------------------------------------------------------------------------- pad pod

def pad_pod_body():
    """Printed skin side down. Motor drops in from the top, cap closes it."""
    flange = cyl(POD_D, FLANGE_T)
    body = cyl(POD_BODY_D, POD_H)
    pod = flange.fuse(body)
    # soften the skin-side edge
    pod = pod.makeFillet(0.6, [e for e in pod.Edges
                               if abs(e.BoundBox.ZMax) < 1e-6 and abs(e.BoundBox.XLength - POD_D) < 1e-3])
    pod = pod.cut(cyl(MOTOR_D + 2 * FIT, POD_H, z=POD_SKIN_T))           # motor pocket
    pod = pod.cut(cyl(MOTOR_D + 2 * FIT + 2.0, CAP_LIP + 0.01, z=POD_H - CAP_LIP))  # cap recess
    pod = pod.cut(Part.makeBox(POD_BODY_D, CABLE_NOTCH_W, 2.2,
                               V(0, -CABLE_NOTCH_W / 2, POD_H - 2.2)))    # lead exit
    ring_r = (POD_D / 2 + POD_BODY_D / 2) / 2 + 0.6
    for i in range(SEW_HOLES):
        a = 2 * math.pi * (i + 0.5) / SEW_HOLES
        pod = pod.cut(cyl(SEW_HOLE_D, FLANGE_T + 1, ring_r * math.cos(a), ring_r * math.sin(a), -0.5))
    return pod.removeSplitter()


def pad_pod_cap():
    d = MOTOR_D + 2 * FIT + 2.0 - 2 * FIT
    cap = cyl(d, CAP_T)
    cap = cap.cut(Part.makeBox(d, CABLE_NOTCH_W, CAP_T + 1, V(d / 2 - 2.5, -CABLE_NOTCH_W / 2, -0.5)))
    return cap.removeSplitter()


# ---------------------------------------------------------------------------- collar pod

IN_XY = CAM_BOARD + 1.0
OUT_XY = IN_XY + 2 * WALL
MAG_OFF = OUT_XY / 2 - MAGNET_D / 2 - 1.6


def collar_pod_body():
    """Front shell, printed lens face down. Camera board screws to 4 bosses."""
    shell = rbox(OUT_XY, OUT_XY, CAM_DEPTH + WALL, 5.0)
    shell = shell.makeFillet(1.5, [e for e in shell.Edges if e.BoundBox.ZMax < 1e-6])
    shell = shell.cut(rbox(IN_XY, IN_XY, CAM_DEPTH + 1, 3.0, z=WALL))
    shell = shell.cut(cyl(LENS_D, WALL + 2, z=-1))                    # lens window
    # slight hood around the lens against glare
    hood = cyl(LENS_D + 4.0, 2.0, z=-2.0).cut(cyl(LENS_D, 3.0, z=-2.5))
    shell = shell.fuse(hood)
    h = CAM_HOLE_PITCH / 2
    boss_h = CAM_DEPTH - 8.0                                          # board sits 8 mm from back
    for sx in (-1, 1):
        for sy in (-1, 1):
            shell = shell.fuse(cyl(4.2, boss_h, sx * h, sy * h, WALL - 0.01))
            shell = shell.cut(cyl(1.7, boss_h, sx * h, sy * h, WALL + 2))  # M2 self-tapping
    # cable exit at the bottom edge (pod hangs with the cable pointing down the spine)
    shell = shell.cut(cyl(CABLE_D, WALL + 2, 0, -OUT_XY / 2 - 1, CAM_DEPTH - 3.0, V(0, 1, 0)))
    shell = shell.cut(Part.makeBox(CABLE_D, WALL + 2, 4.0,
                                   V(-CABLE_D / 2, -OUT_XY / 2 - 1, CAM_DEPTH - 3.0)))
    return shell.removeSplitter()


def collar_pod_back():
    """Back plate: press fit into the shell, magnets face the collar base."""
    t = 3.6
    plate = rbox(OUT_XY, OUT_XY, t, 5.0)
    plug = rbox(IN_XY - 2 * FIT, IN_XY - 2 * FIT, 1.5, 3.0, z=-1.5)
    plug = plug.cut(rbox(IN_XY - 4, IN_XY - 4, 2.0, 2.0, z=-1.75))
    back = plate.fuse(plug)
    for sx in (-1, 1):
        for sy in (-1, 1):
            back = back.cut(cyl(MAGNET_D, MAGNET_T, sx * MAG_OFF, sy * MAG_OFF, t - MAGNET_T + 0.01))
    # cable notch matching the shell
    back = back.cut(Part.makeBox(CABLE_D, 4.0, t + 3, V(-CABLE_D / 2, -IN_XY / 2 - 1.5, -2)))
    return back.removeSplitter()


def collar_base():
    """Sewn or glued inside the collar. Magnets pull the pod through the fabric."""
    base = rbox(OUT_XY + 6, OUT_XY, COLLAR_BASE_T, 5.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.cut(cyl(MAGNET_D, MAGNET_T, sx * MAG_OFF, sy * MAG_OFF, COLLAR_BASE_T - MAGNET_T + 0.01))
    # sewing slots on both sides
    for sx in (-1, 1):
        base = base.cut(Part.makeBox(2.0, OUT_XY - 12, COLLAR_BASE_T + 2,
                                     V(sx * (OUT_XY / 2 + 1.0) - 1.0, -(OUT_XY - 12) / 2, -1)))
    return base.removeSplitter()


def export(shape, name, out_dir):
    shape.exportStep(os.path.join(out_dir, name + ".step"))
    Mesh.Mesh(shape.tessellate(0.03)).write(os.path.join(out_dir, name + ".stl"))
    bb = shape.BoundBox
    print("%-16s %5.1f x %5.1f x %5.1f mm  valid=%s" % (name, bb.XLength, bb.YLength, bb.ZLength,
                                                       shape.isValid()))


def main():
    out = os.environ.get("ORDANA_OUT") or os.getcwd()
    export(pad_pod_body(), "pad_pod_body", out)
    export(pad_pod_cap(), "pad_pod_cap", out)
    export(collar_pod_body(), "collar_pod_body", out)
    export(collar_pod_back(), "collar_pod_back", out)
    export(collar_base(), "collar_base", out)


main()

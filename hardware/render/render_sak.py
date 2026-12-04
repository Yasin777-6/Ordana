"""Render the Sak v0 wearable: a mannequin with the shirt, 8 pads, belt pack and collar camera pod.

Uses the STL files in hardware/enclosure. Run with Blender 4.2+ in the background:

    blender -b --factory-startup -P hardware/render/render_sak.py -- <view> <out.png>

view: back, front, side, closeup, parts, board (belt pack opened with the PCB inside)
Set ORDANA_BLEND=<file.blend> to also save the scene for opening in the Blender window.
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(os.path.dirname(HERE), "enclosure")
BOARD_GLB = os.path.join(os.path.dirname(HERE), "kicad", "render", "ordana_vest_board.glb")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["back", os.path.join(HERE, "back.png")]
VIEW, OUT = args[0], os.path.abspath(args[1])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = scene.collection

# ----------------------------------------------------------------------------- materials


def mat(name, rgb, rough=0.6, metal=0.0, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 4.0
    m.diffuse_color = (*rgb, 1)
    return m


SKIN = mat("mannequin", (0.72, 0.70, 0.67), 0.45)
SHIRT = mat("shirt", (0.035, 0.04, 0.05), 0.85)
PANTS = mat("pants", (0.05, 0.06, 0.09), 0.8)
BELT = mat("belt", (0.02, 0.02, 0.02), 0.5)
CASE = mat("case", (0.10, 0.105, 0.115), 0.45)
ACCENT = mat("accent", (0.90, 0.42, 0.08), 0.4)
CABLE = mat("cable", (0.85, 0.40, 0.08), 0.5)
CABLE_DARK = mat("cable_dark", (0.03, 0.03, 0.03), 0.4)
LENS = mat("lens", (0.01, 0.01, 0.015), 0.05, metal=0.5)
METAL = mat("metal", (0.6, 0.6, 0.62), 0.3, metal=1.0)
FLOOR = mat("floor", (0.93, 0.93, 0.92), 0.9)

# ----------------------------------------------------------------------------- body shape

N_RING = 72
SUPER = 2.6  # superellipse exponent: rounder than a box, flatter than an ellipse

# z, half width (x), half depth (y), y offset   (mm, wearer faces -Y)
TORSO = [
    (860, 170, 118, 6), (930, 178, 125, 8), (1000, 172, 120, 6), (1060, 148, 104, 2),
    (1140, 152, 108, 0), (1230, 163, 116, -2), (1320, 175, 124, -8), (1395, 188, 116, -4),
    (1440, 182, 100, 0), (1470, 120, 78, 4), (1490, 66, 58, 6), (1580, 56, 54, 8),
]


def sradius(a, b, ang):
    c, s = abs(math.cos(ang)), abs(math.sin(ang))
    return 1.0 / ((c / a) ** SUPER + (s / b) ** SUPER) ** (1.0 / SUPER)


def ring_at(z, grow=0.0):
    """Interpolated (a, b, c) of the torso at height z."""
    for (z0, a0, b0, c0), (z1, a1, b1, c1) in zip(TORSO, TORSO[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            t = t * t * (3 - 2 * t)
            return a0 + (a1 - a0) * t + grow, b0 + (b1 - b0) * t + grow, c0 + (c1 - c0) * t
    raise ValueError(z)


def surface(z, ang, grow=0.0):
    """Point on the torso surface; ang 0 = front (-Y), increasing toward the wearer's right (-X)."""
    a, b, c = ring_at(z, grow)
    # angle measured in the XY plane from -Y, clockwise seen from above
    dx, dy = -math.sin(ang), -math.cos(ang)
    r = sradius(a, b, math.atan2(dy, dx))
    return Vector((dx * r, dy * r + c, z))


def normal(z, ang, grow=0.0):
    p0, p1 = surface(z, ang - 0.01, grow), surface(z, ang + 0.01, grow)
    tangent = (p1 - p0).normalized()
    n = tangent.cross(Vector((0, 0, 1)))
    out = Vector((-math.sin(ang), -math.cos(ang), 0))
    return n if n.dot(out) > 0 else -n


def loft(name, sections, material, cap_bottom=True, cap_top=True, smooth=True):
    bm = bmesh.new()
    rings = []
    for z, a, b, c in sections:
        ring = []
        for i in range(N_RING):
            ang = 2 * math.pi * i / N_RING
            r = sradius(a, b, ang)
            ring.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang) + c, z)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(N_RING):
            j = (i + 1) % N_RING
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top:
        bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = True
    if smooth:
        mod = ob.modifiers.new("sub", "SUBSURF")
        mod.levels = mod.render_levels = 2
    return ob


def tube(name, p0, p1, r0, r1, material):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r0, radius2=r1, depth=d.length,
                                    location=(p0 + p1) / 2)
    ob = bpy.context.active_object
    ob.name = name
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    ob.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return ob


def ball(name, p, r, material, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r, location=p)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = scale
    ob.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return ob


def curve(name, pts, radius, material):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1)
    sp.order_u = min(4, len(pts))
    sp.use_endpoint_u = True
    cu.resolution_u = 24
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    cu.materials.append(material)
    return ob


def load_stl(name, material):
    bpy.ops.wm.stl_import(filepath=os.path.join(PARTS, name + ".stl"))
    ob = bpy.context.selected_objects[0]
    ob.name = name
    ob.data.materials.append(material)
    return ob


def load_board():
    """KiCad 3D export of the driver PCB (scene units are mm), centred on X/Y with its bottom at z = 0."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=BOARD_GLB)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new("driver_pcb", None)
    coll.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    root.location = -Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    print("board size %.1f x %.1f x %.1f mm" % tuple(hi - lo))
    return root


def place(ob, origin, z_axis, x_axis, local_offset=(0, 0, 0)):
    """Orient ob so its local +Z = z_axis and +X = x_axis, at origin (+ offset in local axes)."""
    z = Vector(z_axis).normalized()
    x = (Vector(x_axis) - z * Vector(x_axis).dot(z)).normalized()
    y = z.cross(x)
    rot = Matrix((x, y, z)).transposed()
    ob.matrix_world = Matrix.Translation(Vector(origin) + rot @ Vector(local_offset)) @ rot.to_4x4()
    return ob


# ----------------------------------------------------------------------------- mannequin + clothes


def build_person():
    loft("torso", [(z, a, b, c) for z, a, b, c in TORSO], SKIN)
    tube("neck", (0, 8, 1560), (0, 8, 1600), 52, 50, SKIN)
    ball("head", (0, 2, 1690), 96, SKIN, scale=(0.86, 1.0, 1.18))
    ball("nose", (0, -92, 1690), 16, SKIN, scale=(0.7, 1.0, 1.5))
    for sx in (-1, 1):
        ball("ear", (sx * 82, 8, 1690), 18, SKIN, scale=(0.4, 0.8, 1.2))
        ball("brow", (sx * 32, -80, 1722), 22, SKIN, scale=(1.2, 0.5, 0.4))
    for sx in (-1, 1):
        sh = Vector((sx * 192, 0, 1405))
        el = Vector((sx * 228, 18, 1140))
        wr = Vector((sx * 236, -30, 900))
        ball("shoulder", sh, 52, SKIN)
        tube("upper_arm", sh, el, 48, 40, SKIN)
        ball("elbow", el, 40, SKIN)
        tube("forearm", el, wr, 39, 30, SKIN)
        ball("hand", wr + Vector((0, -4, -55)), 42, SKIN, scale=(0.55, 0.9, 1.4))
        # legs + trousers
        tube("leg", (sx * 92, 10, 900), (sx * 98, 20, 300), 86, 62, PANTS)
        # short sleeves
        tube("sleeve", sh + Vector((0, 0, 8)), sh + (el - sh) * 0.42, 56, 49, SHIRT)

    # compression shirt: torso from the hips to the collar, 4 mm proud of the body
    shirt = [(z, a + 4, b + 4, c) for z, a, b, c in TORSO if 1010 <= z <= 1490]
    shirt.insert(0, (1010,) + ring_at(1010, 4))
    loft("shirt", shirt, SHIRT, cap_top=False)
    # collar band
    loft("collar", [(1478,) + ring_at(1478, 6), (1505, 70, 62, 6)], SHIRT, cap_bottom=False, cap_top=False,
         smooth=False)
    # trousers over the hips
    loft("trousers", [(z,) + ring_at(max(z, 860), 6) for z in (800, 860, 900, 950, 1000, 1045)], PANTS,
         cap_bottom=False, smooth=False)
    # belt
    loft("belt", [(z,) + ring_at(z, 11) for z in (1012, 1020, 1030, 1040, 1048)], BELT, smooth=False)

    # floor
    bpy.ops.mesh.primitive_plane_add(size=6000, location=(0, 0, 300))
    bpy.context.active_object.data.materials.append(FLOOR)


# ----------------------------------------------------------------------------- Sak parts

PAD_Z = 1230
PAD_NAMES = ["F", "FR", "R", "BR", "B", "BL", "L", "FL"]
WAIST_Z = 1075
PACK_ANG = math.radians(140)   # back, right hip
PACK_Z = 1030


def build_sak():
    # belt pack frame: on the belt, back right; local +X = motor-lead end, -X = USB end
    pack_p = surface(PACK_Z, PACK_ANG, 11)
    pack_n = normal(PACK_Z, PACK_ANG, 11)
    pack_t = Vector((0, 0, 1)).cross(pack_n)
    motor_slot = pack_p + pack_t * 62 + pack_n * 19
    usb_end = pack_p - pack_t * 62 + pack_n * 22

    # 8 vibration pads at lower-rib height, clockwise from the front
    for k in range(8):
        ang = math.radians(45 * k)
        p = surface(PAD_Z, ang, 4.5)
        n = normal(PAD_Z, ang, 4.5)
        pod = load_stl("pad_pod_body", ACCENT)
        place(pod, p, n, Vector((0, 0, 1)).cross(n))
        cap = load_stl("pad_pod_cap", CASE)
        place(cap, p, n, Vector((0, 0, 1)).cross(n), local_offset=(0, 0, 4.8))
        # lead: down the shirt to the waist, then round the waist to the belt pack
        pts = [p + n * 4, surface(PAD_Z - 60, ang, 6), surface(WAIST_Z, ang, 6)]
        # walk round the waist the short way to the pack
        diff = (PACK_ANG - ang + math.pi) % (2 * math.pi) - math.pi
        steps = max(1, int(abs(diff) / math.radians(20)))
        end_ang = PACK_ANG - math.radians(14)  # just past the motor-lead end of the pack
        diff = (end_ang - ang + math.pi) % (2 * math.pi) - math.pi
        steps = max(1, int(abs(diff) / math.radians(20)))
        for s in range(1, steps + 1):
            pts.append(surface(WAIST_Z - 8 * s / steps, ang + diff * s / steps, 6 + 1.2 * k))
        pts += [motor_slot + pack_t * 28 + Vector((0, 0, 4)), motor_slot + pack_t * 4]
        curve("lead_%d" % k, [tuple(v) for v in pts], 1.3, CABLE)

    # belt pack on the belt, back right
    p, n, tangent = pack_p, pack_n, pack_t
    base = load_stl("belt_pack_base", CASE)
    place(base, p, n, tangent, local_offset=(0, 0, 7))
    lid = load_stl("belt_pack_lid", CASE)
    # lid STL is stored print-side down; flip it back on top of the base
    place(lid, p, -n, tangent, local_offset=(0, 0, -7 - 26))

    # collar camera pod, back of the neck, lens looking backwards
    ang = math.pi
    cp = surface(1482, ang, 10) + Vector((0, 0, 0))
    outward = Vector((0, 1, 0.18)).normalized()
    inward = -outward
    across = Vector((1, 0, 0))
    body = load_stl("collar_pod_body", CASE)
    place(body, cp, inward, across, local_offset=(0, 0, -34))
    back = load_stl("collar_pod_back", ACCENT)
    place(back, cp, inward, across, local_offset=(0, 0, -34 + 24))
    lens = tube("lens", cp + outward * 36, cp + outward * 44, 7.5, 7.0, LENS)
    ring = tube("lens_ring", cp + outward * 33, cp + outward * 37, 9.5, 9.5, METAL)

    # camera USB cable: from the bottom of the pod down the spine, past the USB end of the pack,
    # then together with the ESP32 cable down to the computer (laptop / phone)
    drop = usb_end - pack_t * 14
    spine = [cp + outward * 20 + Vector((0, 0, -22))]
    for z in (1420, 1330, 1240, 1150, WAIST_Z):
        spine.append(surface(z, math.pi, 7))
    spine += [surface(WAIST_Z - 15, PACK_ANG + math.radians(14), 14), drop + Vector((0, 0, -10)),
              drop + pack_n * 6 + Vector((0, 0, -160)), drop + pack_n * 14 + Vector((0, 0, -420))]
    curve("camera_cable", [tuple(v) for v in spine], 2.4, CABLE_DARK)

    # ESP32 USB lead out of the pack's port end
    pts = [usb_end + pack_t * 4, usb_end - pack_t * 10, usb_end - pack_t * 12 + Vector((0, 0, -40)),
           drop + pack_n * 8 + Vector((4, 0, -170)), drop + pack_n * 16 + Vector((4, 0, -420))]
    curve("usb_out", [tuple(v) for v in pts], 2.2, CABLE_DARK)


# ----------------------------------------------------------------------------- parts layout


def build_parts():
    bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, -6))
    bpy.context.active_object.data.materials.append(FLOOR)
    items = [
        ("belt_pack_base", CASE, (-70, 10, 6.5), (0, 0, 0)),
        ("belt_pack_lid", ACCENT, (40, 10, 2), (0, 0, 0)),
        ("collar_pod_body", CASE, (-95, -85, 2), (0, 0, 0)),
        ("collar_pod_back", ACCENT, (-45, -85, 1.5), (0, 0, 0)),
        ("collar_base", CASE, (5, -85, 0), (0, 0, 0)),
    ]
    for name, m, loc, rot in items:
        ob = load_stl(name, m)
        ob.location = loc
        ob.rotation_euler = rot
    for k in range(8):
        ob = load_stl("pad_pod_body", ACCENT)
        ob.location = (55 + (k % 4) * 36, -70 - (k // 4) * 36, 0)
    for k in range(8):
        ob = load_stl("pad_pod_cap", CASE)
        ob.location = (58 + k * 16, -136, 0)


def build_board_view():
    bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, -7))
    bpy.context.active_object.data.materials.append(FLOOR)
    load_stl("belt_pack_base", CASE)                 # floor top at z = 2, belt loop below z = 0
    board = load_board()
    board.location.z += 2 + 4.0                       # floor + standoffs
    lid = load_stl("belt_pack_lid", ACCENT)
    lid.rotation_euler = (math.pi, 0, 0)              # STL is print-side down; turn it back
    lid.location = (0, 0, 26 + 85 + 4)                # lifted off: exploded view


# ----------------------------------------------------------------------------- camera / light / render


def look(pos, target, lens=50):
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = lens
    cam_data.clip_start, cam_data.clip_end = 10, 20000
    cam = bpy.data.objects.new("cam", cam_data)
    coll.objects.link(cam)
    scene.camera = cam
    cam.location = pos
    cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def light(name, pos, energy, size, target=(0, 0, 1200)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def setup_render():
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.unit_settings.scale_length = 0.001
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.82, 0.83, 0.85, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    scene.world = world
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
    scene.render.filepath = OUT
    if OUT.lower().endswith((".jpg", ".jpeg")):
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 90
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        pass
    try:
        scene.eevee.use_shadows = True
    except AttributeError:
        pass


setup_render()
if VIEW == "parts":
    build_parts()
    look((30, -470, 430), (30, -40, 0), lens=58)
    light("key", (-300, -400, 600), 2.5e6, 600, (0, -30, 0))
    light("fill", (500, 200, 400), 1.0e6, 800, (0, -30, 0))
elif VIEW == "board":
    build_board_view()
    look((-230, -260, 260), (0, 0, 30), lens=50)
    light("key", (-300, -400, 600), 2.5e6, 600, (0, 0, 20))
    light("fill", (500, 200, 400), 1.0e6, 800, (0, 0, 20))
else:
    build_person()
    build_sak()
    target = {"back": (0, 0, 1260), "front": (0, 0, 1250), "side": (0, 0, 1250),
              "closeup": (-80, 90, 1150)}[VIEW]
    pos = {"back": (1000, 1750, 1600), "front": (-700, -1900, 1500), "side": (-2000, 250, 1400),
           "closeup": (-520, 760, 1330)}[VIEW]
    look(pos, target, lens={"closeup": 55}.get(VIEW, 50))
    key = (-1800, -1800, 2800) if VIEW in ("front", "side") else (1800, 2200, 2800)
    rim = (1800, 2400, 2400) if VIEW in ("front", "side") else (-1800, -1600, 2400)
    light("key", key, 1.6e8, 1500)
    light("rim", rim, 0.9e8, 1500)
    light("fill", (-2200, 800, 1200), 0.35e8, 2000)
bpy.ops.render.render(write_still=True)
print("saved", OUT)
if os.environ.get("ORDANA_BLEND"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ["ORDANA_BLEND"]))
    print("saved", os.environ["ORDANA_BLEND"])

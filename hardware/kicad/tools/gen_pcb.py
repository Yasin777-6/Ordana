"""Generate the Ordana Sak v0 driver PCB (KiCad 10) from the schematic.

Run with KiCad's Python after gen_schematic.py:

    "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" hardware/kicad/tools/gen_pcb.py

It exports the netlist from ordana_vest.kicad_sch, places every footprint, routes
all copper (hand-planned, no autorouter), pours GND on both layers and saves
ordana_vest.kicad_pcb. Then check it:

    kicad-cli pcb drc --schematic-parity hardware/kicad/ordana_vest.kicad_pcb

Board: 100 x 60 mm, 2 layers. All coordinates below are in mm from the board's
top-left corner, x to the right, y down.
"""

import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_schematic as gs  # noqa: E402  (s-expression parser, channel table)

KICAD = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "KiCad", "10.0")
FP_DIR = os.path.join(KICAD, "share", "kicad", "footprints")
KICAD_CLI = os.path.join(KICAD, "bin", "kicad-cli.exe")
SCH = os.path.join(KDIR, "ordana_vest.kicad_sch")
PCB = os.path.join(KDIR, "ordana_vest.kicad_pcb")
PRETTY = os.path.join(KDIR, "ordana.pretty")

W, H = 100.0, 64.0
PWR_Y = 52.0              # USB-C input row
BUS_Y = H - 2.5           # +5V bus along the bottom edge
JST_X = 91.5
OX, OY = 100.0, 100.0      # board origin on the KiCad canvas
HOLE_INSET = 3.5
U1_PIN1 = (52.0, 12.0)     # DevKitC socket pin 1 (3V3)
ROW_SPACING = 25.4          # centre-to-centre of the two DevKitC pin rows: measure your board
ROW_Y0, ROW_PITCH = 7.5, 7.0

TW_SIG, TW_CC, TW_MOT, TW_PWR, TW_BUS = 0.3, 0.25, 0.5, 0.8, 1.0
VIA_D, VIA_DRILL = 0.6, 0.3


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# --------------------------------------------------------------------------- footprint library

def write_devkit_footprint():
    """Two 1x19 female headers, 25.4 mm apart, for the 38-pin ESP32-DevKitC V4.

    Pin numbers match the Ordana:ESP32-DevKitC_V4 symbol: 1-19 = left header (3V3 ... 5V),
    20-38 = right header (GND ... IO6). Placed with the antenna to +X, USB to -X.
    """
    os.makedirs(PRETTY, exist_ok=True)
    lines = ['(footprint "ESP32-DevKitC_V4_Socket"', '\t(version 20240108)', '\t(generator "ordana_gen")',
             '\t(layer "F.Cu")',
             '\t(descr "Two 1x19 2.54 mm female headers, 25.4 mm apart, for Espressif ESP32-DevKitC V4 (38 pin)")',
             '\t(tags "ESP32 DevKitC socket")',
             '\t(property "Reference" "U1" (at -22.86 -3.2 0) (layer "F.SilkS") '
             '(effects (font (size 1 1) (thickness 0.15))))',
             '\t(property "Value" "ESP32-DevKitC_V4_Socket" (at -22.86 12.7 0) (layer "F.Fab") '
             '(effects (font (size 1 1) (thickness 0.15))))',
             '\t(attr through_hole)']

    def rect(layer, x0, y0, x1, y1, w):
        lines.append('\t(fp_rect (start %.3f %.3f) (end %.3f %.3f) (stroke (width %.2f) (type solid)) '
                     '(fill none) (layer "%s"))' % (x0, y0, x1, y1, w, layer))

    def text(s, x, y, layer="F.SilkS", size=1.0):
        lines.append('\t(fp_text user "%s" (at %.3f %.3f 0) (layer "%s") '
                     '(effects (font (size %.2f %.2f) (thickness 0.15))))' % (s, x, y, layer, size, size))

    # DevKitC board outline (54.4 x 28 mm), USB connector beyond pin 19
    rect("F.SilkS", -50.0, -1.3, 4.4, 26.7, 0.12)
    rect("F.SilkS", -51.8, 9.2, -46.2, 16.2, 0.12)
    text("USB", -44.0, 12.7)
    text("ESP32-DevKitC V4", -22.86, 6.0)
    text("antenna", 1.0, 12.7, size=0.8)
    rect("F.Fab", -50.0, -1.3, 4.4, 26.7, 0.1)
    # courtyard: only the two header rows (parts may sit under the module)
    for y in (0.0, ROW_SPACING):
        rect("F.CrtYd", -47.5, y - 1.8, 1.8, y + 1.8, 0.05)
    for i in range(19):
        x = -i * 2.54
        for n, y in ((i + 1, 0.0), (i + 20, ROW_SPACING)):
            shape = "rect" if n == 1 else "oval"
            lines.append('\t(pad "%d" thru_hole %s (at %.3f %.3f) (size 1.7 1.7) (drill 1.0) '
                         '(layers "*.Cu" "*.Mask"))' % (n, shape, x, y))
    # two pin-socket 3D models along -X
    for y in (0.0, ROW_SPACING):
        lines.append('\t(model "${KICAD10_3DMODEL_DIR}/Connector_PinSocket_2.54mm.3dshapes/'
                     'PinSocket_1x19_P2.54mm_Vertical.step" (offset (xyz 0 %.2f 0)) (scale (xyz 1 1 1)) '
                     '(rotate (xyz 0 0 90)))' % (-y))
    lines.append(')')
    with open(os.path.join(PRETTY, "ESP32-DevKitC_V4_Socket.kicad_mod"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(KDIR, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "Ordana")(type "KiCad")'
                '(uri "${KIPRJMOD}/ordana.pretty")(options "")(descr "Ordana Sak footprints"))\n)\n')


def load_fp(lib_name):
    lib, name = lib_name.split(":")
    path = PRETTY if lib == "Ordana" else os.path.join(FP_DIR, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit("footprint not found: " + lib_name)
    return fp


# --------------------------------------------------------------------------- netlist

def read_netlist():
    out = os.path.join(os.environ.get("TEMP", KDIR), "ordana_vest.net")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH],
                   check=True, capture_output=True)
    with open(out, encoding="utf-8") as f:
        tree = gs.parse(f.read())
    comps = {}
    for c in gs.find(gs.first(tree, "components"), "comp"):
        comps[gs.first(c, "ref")[1]] = {
            "value": gs.first(c, "value")[1],
            "footprint": gs.first(c, "footprint")[1],
            "uuid": gs.first(c, "tstamps")[1],
            "fields": {k: (gs.first(c, k.lower()) or [None, ""])[1] for k in ("Datasheet", "Description")},
        }
    pin_net = {}
    for n in gs.find(gs.first(tree, "nets"), "net"):
        name = gs.first(n, "name")[1]
        for node in gs.find(n, "node"):
            pin_net[(gs.first(node, "ref")[1], gs.first(node, "pin")[1])] = name
    return comps, pin_net


# --------------------------------------------------------------------------- placement plan

def channel_rows():
    """Row order on the board chosen so the GPIO lanes never cross (see README)."""
    by_gpio = {g: (i, n) for i, n, g in gs.CHANNELS}
    order = [27, 26, 25, 33, 32, 23, 19, 18]  # rows 0..7, top to bottom
    rows = []
    for r, gpio in enumerate(order):
        pad, short = by_gpio[gpio]
        rows.append({"row": r, "gpio": gpio, "pad": pad, "short": short, "yc": ROW_Y0 + r * ROW_PITCH})
    return rows


def devkit_pin_xy(pin):
    x1, y1 = U1_PIN1
    if pin <= 19:
        return x1 - (pin - 1) * 2.54, y1
    return x1 - (pin - 20) * 2.54, y1 + ROW_SPACING


def gpio_pin(gpio):
    name = "IO%d" % gpio
    if name in gs.DEVKIT_LEFT:
        return gs.DEVKIT_LEFT.index(name) + 1
    return gs.DEVKIT_RIGHT.index(name) + 20


def placements():
    """ref -> (x, y, rotation_deg, bottom_side)"""
    p = {"U1": (U1_PIN1[0], U1_PIN1[1], 0, False),
         "J1": None,  # USB-C, placed by place_usb()
         "F1": (14.5, PWR_Y, 0, False),
         "C1": (44.0, PWR_Y + 1.0, 0, False),
         "C2": (55.0, PWR_Y + 4.5, 0, False),
         }
    for row in channel_rows():
        i, yc = row["pad"], row["yc"]
        p["R%d" % (10 + i)] = (74.0, yc - 1.2, 0, False)     # gate series
        p["R%d" % (20 + i)] = (74.0, yc + 1.6, 180, False)   # gate pull-down
        p["Q%d" % (10 + i)] = (77.8, yc + 0.3, 0, False)
        p["D%d" % (10 + i)] = (83.8, yc + 0.3, 180, False)
        p["J%d" % (10 + i)] = ("jst", yc)
    return p


# --------------------------------------------------------------------------- board building

class Board:
    def __init__(self):
        self.b = pcbnew.CreateEmptyBoard()
        self.nets = {}
        self.fps = {}
        ds = self.b.GetDesignSettings()
        ds.SetCopperLayerCount(2)
        try:
            ds.m_TrackMinWidth = mm(0.2)
            ds.m_ViasMinSize = mm(0.5)
            ds.m_MinThroughDrill = mm(0.3)
        except AttributeError:
            pass

    def net(self, name):
        if name not in self.nets:
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.nets[name] = ni
        return self.nets[name]

    def add_fp(self, ref, info, pin_net):
        fp = load_fp(info["footprint"])
        lib, name = info["footprint"].split(":")
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(info["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + info["uuid"]))
        for key, val in info["fields"].items():
            field = fp.GetField(key) if hasattr(fp, "GetField") else None
            if field is not None:
                field.SetText(val)
        self.b.Add(fp)
        for pad in fp.Pads():
            name = pin_net.get((ref, pad.GetNumber()))
            if name:
                pad.SetNet(self.net(name))
        self.fps[ref] = fp
        return fp

    def put(self, ref, x, y, rot=0, bottom=False):
        fp = self.fps[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pt(x, y))
        if bottom and not fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT
                    if hasattr(pcbnew, "FLIP_DIRECTION_LEFT_RIGHT") else False)

    def pad(self, ref, num):
        for p in self.fps[ref].Pads():
            if p.GetNumber() == num:
                v = p.GetPosition()
                return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY
        raise KeyError((ref, num))

    def pads_named(self, ref, num):
        return [(pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY)
                for p in self.fps[ref].Pads() if p.GetNumber() == num]

    def track(self, net, pts, width, layer=pcbnew.F_Cu):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pt(x0, y0))
            t.SetEnd(pt(x1, y1))
            t.SetWidth(mm(width))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pt(x, y))
        v.SetDrill(mm(VIA_DRILL))
        v.SetWidth(mm(VIA_D))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.net(net))
        self.b.Add(v)

    def line(self, layer, x0, y0, x1, y1, width=0.1):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x0, y0))
        s.SetEnd(pt(x1, y1))
        s.SetLayer(layer)
        s.SetWidth(mm(width))
        self.b.Add(s)

    def text(self, s, x, y, size=1.0, layer=pcbnew.F_SilkS, angle=0):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(s)
        t.SetPosition(pt(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(size * 0.15))
        t.SetTextAngleDegrees(angle)
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        self.b.Add(t)

    def hole(self, x, y):
        fp = load_fp("MountingHole:MountingHole_2.2mm_M2")
        fp.SetReference("H%d" % (len([r for r in self.fps if r.startswith("H")]) + 1))
        fp.SetPosition(pt(x, y))
        fp.Reference().SetVisible(False)
        fp.SetBoardOnly(True)
        self.b.Add(fp)
        self.fps[fp.GetReference()] = fp

    def zone(self, net, layer, inset=0.3):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((inset, inset), (W - inset, inset), (W - inset, H - inset), (inset, H - inset)):
            ol.Append(mm(OX + x), mm(OY + y))
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetIsFilled(False)
        self.b.Add(z)


def build():
    write_devkit_footprint()
    comps, pin_net = read_netlist()
    bd = Board()
    for ref, info in sorted(comps.items()):
        bd.add_fp(ref, info, pin_net)

    # ---- placement
    plan = placements()
    for ref, spec in plan.items():
        if spec is None:
            continue
        if spec[0] == "jst":
            yc = spec[1]
            # pins vertical, pin 1 on top at (JST_X, yc - 1)
            for rot in (90, 270):
                bd.put(ref, JST_X, yc, rot)
                (x1, y1), (x2, y2) = bd.pad(ref, "1"), bd.pad(ref, "2")
                if y2 > y1:
                    break
            fx, fy = bd.pad(ref, "1")
            p = bd.fps[ref].GetPosition()
            bd.put(ref, pcbnew.ToMM(p.x) - OX + (JST_X - fx), pcbnew.ToMM(p.y) - OY + (yc - 1.0 - fy), rot)
        else:
            bd.put(ref, *spec)
    # USB-C: signal pads in one vertical column, shell opening (front shield pads) towards -X
    for rot in (0, 90, 180, 270):
        bd.put("J1", 3.4, PWR_Y, rot)
        sig = [bd.pad("J1", n) for n in ("A5", "B5", "A9", "B9")]
        shield_x = min(p[0] for p in bd.pads_named("J1", "SH"))
        if max(p[0] for p in sig) - min(p[0] for p in sig) < 0.05 and shield_x < sig[0][0] - 1:
            break
    else:
        raise SystemExit("could not orient J1")
    # move it so the signal pad column sits at x = 6.48 and is centred on PWR_Y
    xs = bd.pad("J1", "A9")[0]
    ys = (bd.pad("J1", "A12")[1] + bd.pad("J1", "B12")[1]) / 2
    p = bd.fps["J1"].GetPosition()
    bd.put("J1", pcbnew.ToMM(p.x) - OX + 6.48 - xs, pcbnew.ToMM(p.y) - OY + PWR_Y - ys, rot)

    # CC pull-downs on the bottom, each on the side of its CC pad; pad 1 (CC) faces the USB-C row
    cc1_up = bd.pad("J1", "A5")[1] < bd.pad("J1", "B5")[1]
    for ref, cy in (("R1", PWR_Y - 3.0 if cc1_up else PWR_Y + 3.0), ("R2", PWR_Y + 3.0 if cc1_up else PWR_Y - 3.0)):
        for rot in (90, 270):
            bd.put(ref, 12.5, cy, rot, True)
            if abs(bd.pad(ref, "1")[1] - PWR_Y) < abs(bd.pad(ref, "2")[1] - PWR_Y):
                break

    # ---- board outline, holes, labels
    # resistor pairs sit 2.8 mm apart: keep their labels on the assembly (Fab) layer
    for ref, fp in bd.fps.items():
        if ref.startswith("R") and len(ref) == 3:
            fp.Reference().SetLayer(pcbnew.F_Fab)
    for (x0, y0), (x1, y1) in (((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))):
        bd.line(pcbnew.Edge_Cuts, x0, y0, x1, y1, 0.1)
    for x in (HOLE_INSET, W - HOLE_INSET):
        for y in (HOLE_INSET, H - HOLE_INSET):
            bd.hole(x, y)
    bd.text("ORDANA SAK v0", 30.0, 30.5, 1.5)
    bd.text("8-pad vibration driver", 30.0, 33.0, 0.9)
    bd.text("5V IN", 6.0, PWR_Y - 7.0, 0.9)
    bd.text("power bank only", 24.0, PWR_Y - 6.0, 0.8)
    for row in channel_rows():
        bd.text("%d %s" % (row["pad"], row["short"]), 97.6, row["yc"], 0.8, angle=90)

    # ---- routing
    # GPIO lanes: J2 (top header) signals go up, J3 (bottom header) signals go down.
    rows = channel_rows()
    for row in rows:
        gpio, yc, pad = row["gpio"], row["yc"], row["pad"]
        net = pin_net[("U1", str(gpio_pin(gpio)))]
        px, py = devkit_pin_xy(gpio_pin(gpio))
        rg1 = bd.pad("R%d" % (10 + pad), "1")
        r = row["row"]
        if r <= 4:
            lane, turn = 3.0 + 1.2 * r, 70.0 - r
        else:
            lane, turn = {5: (43.0, 68.0), 6: (44.2, 70.0), 7: (45.4, 69.0)}[r]
        bd.track(net, [(px, py), (px, lane), (turn, lane), (turn, rg1[1]), rg1], TW_SIG)

        rg2 = bd.pad("R%d" % (10 + pad), "2")
        rp1 = bd.pad("R%d" % (20 + pad), "1")
        rp2 = bd.pad("R%d" % (20 + pad), "2")
        qg, qs, qd = (bd.pad("Q%d" % (10 + pad), n) for n in ("1", "2", "3"))
        dk, da = bd.pad("D%d" % (10 + pad), "1"), bd.pad("D%d" % (10 + pad), "2")
        j1, j2 = bd.pad("J%d" % (10 + pad), "1"), bd.pad("J%d" % (10 + pad), "2")
        gate, mot = "/GATE%d" % pad, "/MOT%d" % pad
        # gate node
        bd.track(gate, [rg2, rp1], TW_SIG)
        bd.track(gate, [(rg2[0], qg[1]), qg], TW_SIG)
        # grounds to the bottom plane
        bd.track("GND", [qs, (qs[0], yc + 2.7)], TW_SIG)
        bd.via("GND", qs[0], yc + 2.7)
        bd.track("GND", [rp2, (rp2[0], yc + 3.0)], TW_SIG)
        bd.via("GND", rp2[0], yc + 3.0)
        # motor node: FET drain -> diode anode, and on the bottom layer to the connector
        bd.track(mot, [qd, da], TW_MOT)
        bd.track(mot, [(80.6, qd[1]), (80.6, yc + 2.7)], TW_MOT)
        bd.via(mot, 80.6, yc + 2.7)
        bd.track(mot, [(80.6, yc + 2.7), (j2[0], yc + 2.7), j2], TW_MOT, pcbnew.B_Cu)
        # +5V taps to the bus at x = 89
        bd.track("+5V", [dk, (89.0, dk[1])], 0.6)
        bd.track("+5V", [j1, (89.0, j1[1])], 0.6)

    top = min(bd.pad("J%d" % (10 + r["pad"]), "1")[1] for r in rows)
    bd.track("+5V", [(89.0, top), (89.0, BUS_Y), (17.0, BUS_Y), (17.0, PWR_Y), bd.pad("F1", "2")], TW_BUS)
    c1 = bd.pad("C1", "1")
    bd.track("+5V", [(c1[0], BUS_Y), c1], TW_PWR)
    c2p, c2n = bd.pad("C2", "1"), bd.pad("C2", "2")
    bd.track("+5V", [(c2p[0], BUS_Y), c2p], TW_PWR)
    bd.track("GND", [c2n, (c2n[0] + 1.4, c2n[1])], TW_PWR)
    bd.via("GND", c2n[0] + 1.4, c2n[1])

    # USB-C input
    vb = sorted(bd.pads_named("J1", "A9") + bd.pads_named("J1", "B9"), key=lambda p: p[1])
    for p in vb:
        bd.track("/VBUS_IN", [p, (10.0, p[1])], 0.6)
    bd.track("/VBUS_IN", [(10.0, vb[0][1]), (10.0, vb[-1][1])], 0.6)
    bd.track("/VBUS_IN", [(10.0, PWR_Y), bd.pad("F1", "1")], TW_PWR)
    for n in ("A12", "B12"):
        x, y = bd.pad("J1", n)
        bd.track("GND", [(x, y), (x + 1.6, y)], 0.4)
        bd.via("GND", x + 1.6, y)
    for n, net, ref in (("A5", "/CC1", "R1"), ("B5", "/CC2", "R2")):
        x, y = bd.pad("J1", n)
        bd.track(net, [(x, y), (x + 1.4, y)], TW_CC)
        bd.via(net, x + 1.4, y)
        # on the bottom layer to pad 1 of the pull-down resistor (pad 2 is GND)
        rp = bd.pad(ref, "1")
        bd.track(net, [(x + 1.4, y), (rp[0], y), rp], TW_CC, pcbnew.B_Cu)

    # ---- ground pours, both layers
    bd.zone("GND", pcbnew.F_Cu)
    bd.zone("GND", pcbnew.B_Cu)
    pcbnew.ZONE_FILLER(bd.b).Fill(bd.b.Zones())

    bd.b.Save(PCB)
    print("wrote", PCB, "-", len(comps), "parts,", len(bd.b.GetTracks()), "track/via items")


if __name__ == "__main__":
    build()

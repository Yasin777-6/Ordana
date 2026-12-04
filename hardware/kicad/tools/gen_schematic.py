"""Generate the Ordana Sak v0 vest driver schematic (KiCad 10).

Run with KiCad's bundled Python so the stock symbol libraries are found:

    "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" hardware/kicad/tools/gen_schematic.py

Every connection is made with a short wire stub plus a net label or power
symbol, so the drawing reads like a netlist and the script stays simple.
Edit the CHANNELS table or the parts below, rerun, then run ERC:

    kicad-cli sch erc hardware/kicad/ordana_vest.kicad_sch
"""

import copy
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(HERE)
PROJECT = "ordana_vest"
KICAD_SHARE = os.environ.get(
    "KICAD_SHARE",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "KiCad", "10.0", "share", "kicad"),
)
SYM_DIR = os.path.join(KICAD_SHARE, "symbols")
GRID = 2.54
STUB = 2.54

# Eight vibration pads, clockwise from the front of the wearer.
# (pad index, short name, ESP32 GPIO)
CHANNELS = [
    (0, "F", 18),
    (1, "FR", 19),
    (2, "R", 27),
    (3, "BR", 33),
    (4, "B", 26),
    (5, "BL", 32),
    (6, "L", 25),
    (7, "FL", 23),
]

# ESP32-DevKitC V4 header pinout, top (antenna end) to bottom.
DEVKIT_LEFT = ["3V3", "EN", "IO36", "IO39", "IO34", "IO35", "IO32", "IO33", "IO25", "IO26",
               "IO27", "IO14", "IO12", "GND", "IO13", "IO9", "IO10", "IO11", "5V"]
DEVKIT_RIGHT = ["GND", "IO23", "IO22", "IO1/TX", "IO3/RX", "IO21", "GND", "IO19", "IO18", "IO5",
                "IO17", "IO16", "IO4", "IO0", "IO2", "IO15", "IO8", "IO7", "IO6"]


# --------------------------------------------------------------------------- s-expressions

class Str(str):
    """A quoted string atom (bare atoms are plain str)."""


def parse(text):
    pos = 0
    n = len(text)

    def skip():
        nonlocal pos
        while pos < n and text[pos] in " \t\r\n":
            pos += 1

    def read():
        nonlocal pos
        skip()
        c = text[pos]
        if c == "(":
            pos += 1
            items = []
            while True:
                skip()
                if text[pos] == ")":
                    pos += 1
                    return items
                items.append(read())
        if c == '"':
            pos += 1
            out = []
            while text[pos] != '"':
                if text[pos] == "\\":
                    pos += 1
                    out.append({"n": "\n", "t": "\t"}.get(text[pos], text[pos]))
                else:
                    out.append(text[pos])
                pos += 1
            pos += 1
            return Str("".join(out))
        start = pos
        while pos < n and text[pos] not in " \t\r\n()":
            pos += 1
        return text[start:pos]

    return read()


def dump(node, indent=0):
    tab = "\t" * indent
    if isinstance(node, Str):
        return '"' + node.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(node, str):
        return node
    if isinstance(node, (int, float)):
        return fmt(node)
    simple = all(not isinstance(x, list) for x in node)
    if simple:
        return "(" + " ".join(dump(x) for x in node) + ")"
    parts = [dump(node[0])]
    out = "(" + parts[0]
    for x in node[1:]:
        if isinstance(x, list):
            out += "\n" + "\t" * (indent + 1) + dump(x, indent + 1)
        else:
            out += " " + dump(x)
    return out + "\n" + tab + ")"


def fmt(v):
    v = round(float(v), 4)
    if v == int(v):
        return str(int(v))
    return ("%.4f" % v).rstrip("0").rstrip(".")


def find(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def first(node, key):
    r = find(node, key)
    return r[0] if r else None


# --------------------------------------------------------------------------- library loading

_lib_cache = {}


def load_lib(lib):
    if lib not in _lib_cache:
        with open(os.path.join(SYM_DIR, lib + ".kicad_sym"), encoding="utf-8") as f:
            tree = parse(f.read())
        _lib_cache[lib] = {s[1]: s for s in find(tree, "symbol")}
    return _lib_cache[lib]


def flatten(lib, name):
    """Return a lib symbol with any `extends` chain resolved, named `lib:name`."""
    syms = load_lib(lib)
    sym = copy.deepcopy(syms[name])
    ext = first(sym, "extends")
    if ext is None:
        sym[1] = Str(lib + ":" + name)
        return sym
    parent = flatten(lib, ext[1])
    parent_name = parent[1].split(":", 1)[1]
    child_props = {p[1]: p for p in find(sym, "property")}
    out = [parent[0], Str(lib + ":" + name)]
    for item in parent[2:]:
        if isinstance(item, list) and item[0] == "property" and item[1] in child_props:
            out.append(child_props.pop(item[1]))
        elif isinstance(item, list) and item[0] == "symbol":
            sub = copy.deepcopy(item)
            sub[1] = Str(sub[1].replace(parent_name + "_", name + "_", 1))
            out.append(sub)
        else:
            out.append(item)
    # child-only properties go before the first sub-symbol
    idx = next(i for i, x in enumerate(out) if isinstance(x, list) and x[0] == "symbol")
    for p in child_props.values():
        out.insert(idx, p)
        idx += 1
    return out


def pins_of(sym):
    """Pins of unit 1 / body style 1 as dicts: number, name, x, y, angle, type."""
    pins = []
    for sub in find(sym, "symbol"):
        unit, style = sub[1].rsplit("_", 2)[-2:]
        if unit not in ("0", "1") or style not in ("0", "1"):
            continue
        for p in find(sub, "pin"):
            at = first(p, "at")
            pins.append({
                "type": p[1],
                "name": first(p, "name")[1],
                "number": first(p, "number")[1],
                "x": float(at[1]),
                "y": float(at[2]),
                "angle": int(float(at[3])) if len(at) > 3 else 0,
                "hidden": any(x == "hide" for x in p) or any(
                    isinstance(x, list) and x[:2] == ["hide", "yes"] for x in p),
            })
    return pins


# --------------------------------------------------------------------------- custom ESP32 DevKitC symbol

def effects(size=1.27, justify=None, hide=False):
    e = ["effects", ["font", ["size", size, size]]]
    if justify:
        e.append(["justify"] + justify.split())
    if hide:
        e.append(["hide", "yes"])
    return e


def prop(key, value, x, y, angle=0, hide=False, justify=None):
    p = ["property", Str(key), Str(value), ["at", x, y, angle]]
    if hide:
        p.append(["hide", "yes"])
    p.append(effects(justify=justify))
    return p


def devkit_symbol(lib_prefix="Ordana"):
    name = "ESP32-DevKitC_V4"
    half_h = 25.4
    body = ["symbol", Str(name + "_0_1"),
            ["rectangle", ["start", -12.7, half_h], ["end", 12.7, -half_h],
             ["stroke", ["width", 0.254], ["type", "default"]], ["fill", ["type", "background"]]]]
    pins = ["symbol", Str(name + "_1_1")]
    for i, pname in enumerate(DEVKIT_LEFT):
        y = 22.86 - i * GRID
        ptype = "passive"
        pins.append(["pin", ptype, "line", ["at", -17.78, y, 0], ["length", 5.08],
                     ["name", Str(pname), effects()], ["number", Str(str(i + 1)), effects()]])
    for i, pname in enumerate(DEVKIT_RIGHT):
        y = 22.86 - i * GRID
        pins.append(["pin", "passive", "line", ["at", 17.78, y, 180], ["length", 5.08],
                     ["name", Str(pname), effects()], ["number", Str(str(i + 20)), effects()]])
    sym = ["symbol", Str(lib_prefix + ":" + name),
           ["pin_names", ["offset", 1.016]],
           ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
           prop("Reference", "U", 0, 27.94),
           prop("Value", name, 0, -27.94),
           prop("Footprint", "", 0, 0, hide=True),
           prop("Datasheet",
                "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html",
                0, 0, hide=True),
           prop("Description", "Espressif ESP32-DevKitC V4 module (plugs into two 1x19 female headers)",
                0, 0, hide=True),
           body, pins,
           ["embedded_fonts", "no"]]
    return sym


def write_custom_lib(sym):
    lib_sym = copy.deepcopy(sym)
    lib_sym[1] = Str(sym[1].split(":", 1)[1])
    tree = ["kicad_symbol_lib", ["version", "20250610"], ["generator", Str("ordana_gen")],
            ["generator_version", Str("10.0")], lib_sym]
    with open(os.path.join(OUT_DIR, "ordana.kicad_sym"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(tree) + "\n")
    with open(os.path.join(OUT_DIR, "sym-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(sym_lib_table\n\t(version 7)\n\t(lib (name "Ordana")(type "KiCad")'
                '(uri "${KIPRJMOD}/ordana.kicad_sym")(options "")(descr "Ordana Sak parts"))\n)\n')


# --------------------------------------------------------------------------- schematic builder

ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, "ordana-sak-v0-root"))
_uuid_counter = [0]


def uid():
    _uuid_counter[0] += 1
    return Str(str(uuid.uuid5(uuid.NAMESPACE_URL, "ordana-sak-v0-%d" % _uuid_counter[0])))


DIRS = {0: (-1, 0), 90: (0, 1), 180: (1, 0), 270: (0, -1)}  # stub direction, schematic coords (y down)


class Sheet:
    def __init__(self):
        self.lib_symbols = {}
        self.items = []
        self.refcount = {}
        self.pwr_n = 0
        self.used_points = {}

    def libsym(self, lib_id):
        if lib_id not in self.lib_symbols:
            if lib_id.startswith("Ordana:"):
                self.lib_symbols[lib_id] = devkit_symbol()
            else:
                lib, name = lib_id.split(":")
                self.lib_symbols[lib_id] = flatten(lib, name)
        return self.lib_symbols[lib_id]

    def place(self, lib_id, ref, value, x, y, footprint="", rot=0, fields=None, pin_nets=None):
        """Place a symbol (rot 0 only for parts with pins off-origin) and wire every pin.

        pin_nets maps pin number -> net. A net starting with "+" or equal to "GND" becomes a power
        symbol, "NC" becomes a no-connect flag, anything else a local net label.
        """
        sym = self.libsym(lib_id)
        props = {p[1]: p for p in find(sym, "property")}
        node = ["symbol", ["lib_id", Str(lib_id)], ["at", x, y, rot], ["unit", 1],
                ["exclude_from_sim", "no"], ["in_bom", "no" if ref.startswith("#") else "yes"],
                ["on_board", "yes"], ["dnp", "no"], ["uuid", uid()]]
        values = {"Reference": ref, "Value": value, "Footprint": footprint}
        if fields:
            values.update(fields)
        for key in ["Reference", "Value", "Footprint", "Datasheet", "Description"] + list((fields or {}).keys()):
            if key in [p[1] for p in find(node, "property")]:
                continue
            lp = props.get(key)
            val = values.get(key, lp[2] if lp else "")
            if lp is not None:
                at = first(lp, "at")
                px, py = float(at[1]), float(at[2])
                pang = int(float(at[3])) if len(at) > 3 else 0
                hidden = any(isinstance(z, list) and z[:2] == ["hide", "yes"] for z in lp)
            else:
                px, py, pang, hidden = 0, 0, 0, True
            if rot:
                px, py = rotate(px, py, rot)
            if ref.startswith("#") and key == "Reference":
                hidden = True
            if key not in ("Reference", "Value"):
                hidden = True
            node.append(prop(key, val, x + px, y - py, pang, hide=hidden))
        pins = pins_of(sym)
        for p in pins:
            node.append(["pin", Str(p["number"]), ["uuid", uid()]])
        node.append(["instances", ["project", Str(PROJECT),
                                   ["path", Str("/" + ROOT_UUID), ["reference", Str(ref)], ["unit", 1]]]])
        self.items.append(node)
        if pin_nets is None:
            return
        done = set()
        for p in pins:
            if p["hidden"] and lib_id.startswith("power:"):
                continue
            px, py = rotate(p["x"], p["y"], rot)
            ax, ay = x + px, y - py
            key = (round(ax, 3), round(ay, 3))
            if key in done:
                continue  # stacked pins share one connection point
            done.add(key)
            net = pin_nets.get(p["number"], pin_nets.get(p["name"], "NC"))
            ang = (p["angle"] + rot) % 360
            self.connect(ax, ay, ang, net)

    def connect(self, ax, ay, pin_angle, net):
        if net == "NC":
            self.items.append(["no_connect", ["at", ax, ay], ["uuid", uid()]])
            return
        dx, dy = DIRS[pin_angle]
        ex, ey = ax + dx * STUB, ay + dy * STUB
        self.items.append(["wire", ["pts", ["xy", ax, ay], ["xy", ex, ey]],
                           ["stroke", ["width", 0], ["type", "default"]], ["uuid", uid()]])
        if net == "GND" or net.startswith("+"):
            self.power(net, ex, ey, (dx, dy))
        else:
            ang = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}[(dx, dy)]
            just = "left bottom" if ang in (0, 90) else "right bottom"
            self.items.append(["label", Str(net), ["at", ex, ey, ang if ang in (0, 90) else ang - 180],
                               effects(justify=just), ["uuid", uid()]])

    def power(self, net, x, y, direction):
        self.pwr_n += 1
        lib_id = "power:GND" if net == "GND" else "power:" + net
        # body must point away from the stub
        if net == "GND":
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[direction]
        else:
            rot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[direction]
        self.place(lib_id, "#PWR%02d" % self.pwr_n, net, x, y, rot=rot)

    def text(self, s, x, y, size=1.27):
        self.items.append(["text", Str(s), ["exclude_from_sim", "no"], ["at", x, y, 0],
                           ["effects", ["font", ["size", size, size]], ["justify", "left", "top"]],
                           ["uuid", uid()]])

    def save(self, path, title):
        tree = ["kicad_sch", ["version", "20250610"], ["generator", Str("eeschema")],
                ["generator_version", Str("10.0")], ["uuid", Str(ROOT_UUID)], ["paper", Str("A3")],
                ["title_block", ["title", Str(title)], ["date", Str("2026-12-04")], ["rev", Str("v0")],
                 ["company", Str("Ordana")],
                 ["comment", 1, Str("8-channel vibration pad driver, ESP32-DevKitC carrier")]],
                ["lib_symbols"] + list(self.lib_symbols.values())]
        tree += self.items
        tree += [["sheet_instances", ["path", Str("/"), ["page", Str("1")]]],
                 ["embedded_fonts", "no"]]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(dump(tree) + "\n")


def rotate(px, py, rot):
    """Rotate library coordinates (y up) counter-clockwise by rot degrees."""
    r = rot % 360
    if r == 0:
        return px, py
    if r == 90:
        return -py, px
    if r == 180:
        return -px, -py
    return py, -px


# --------------------------------------------------------------------------- the design

FP = {
    "R": "Resistor_SMD:R_0805_2012Metric",
    "Q": "Package_TO_SOT_SMD:SOT-23",
    "D": "Diode_SMD:D_SMA",
    "Cbulk": "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm",
    "C": "Capacitor_SMD:C_0805_2012Metric",
    "F": "Fuse:Fuse_1206_3216Metric",
    "JST": "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical",
    "USBC": "Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x-0190_6P_TopMnt_Horizontal",
}


def build():
    s = Sheet()

    # ESP32 DevKitC: GPIO -> PADn nets, GND pins to ground, everything else unused.
    gpio_net = {"IO%d" % g: "PAD%d_%s" % (i, n) for i, n, g in CHANNELS}
    nets = {}
    for i, pname in enumerate(DEVKIT_LEFT):
        nets[str(i + 1)] = "GND" if pname == "GND" else gpio_net.get(pname, "NC")
    for i, pname in enumerate(DEVKIT_RIGHT):
        nets[str(i + 20)] = "GND" if pname == "GND" else gpio_net.get(pname, "NC")
    s.place("Ordana:ESP32-DevKitC_V4", "U1", "ESP32-DevKitC_V4", 76.2, 106.68,
            footprint="Ordana:ESP32-DevKitC_V4_Socket", pin_nets=nets)
    s.text("ESP32-DevKitC V4 plugs into two 1x19 female headers.\n"
           "It is powered and talks to the phone/laptop over its own USB port.\n"
           "Only GND is shared with the motor supply. Do NOT link the 5V pins.",
           45.72, 144.78)

    # Motor supply: USB-C power-only input (power bank), resettable fuse, bulk capacitors.
    s.place("Connector:USB_C_Receptacle_PowerOnly_6P", "J1", "USB-C 5V in", 160.02, 55.88,
            footprint=FP["USBC"],
            pin_nets={"A9": "VBUS_IN", "B9": "VBUS_IN", "A5": "CC1", "B5": "CC2",
                      "A12": "GND", "B12": "GND", "S1": "GND",
                      "VBUS": "VBUS_IN", "CC1": "CC1", "CC2": "CC2", "GND": "GND", "SHIELD": "GND"})
    s.place("Device:R", "R1", "5.1k", 185.42, 50.8, footprint=FP["R"], pin_nets={"1": "CC1", "2": "GND"})
    s.place("Device:R", "R2", "5.1k", 195.58, 50.8, footprint=FP["R"], pin_nets={"1": "CC2", "2": "GND"})
    s.place("Device:Polyfuse", "F1", "1.1A hold", 213.36, 50.8, footprint=FP["F"],
            pin_nets={"1": "VBUS_IN", "2": "+5V"})
    s.place("Device:C_Polarized", "C1", "470uF 10V", 228.6, 50.8, footprint=FP["Cbulk"],
            pin_nets={"1": "+5V", "2": "GND"})
    s.place("Device:C", "C2", "100nF", 238.76, 50.8, footprint=FP["C"], pin_nets={"1": "+5V", "2": "GND"})
    s.place("power:PWR_FLAG", "#FLG01", "PWR_FLAG", 251.46, 45.72, pin_nets={"1": "+5V"})
    s.place("power:PWR_FLAG", "#FLG02", "PWR_FLAG", 261.62, 45.72, pin_nets={"1": "GND"})
    s.text("Motor supply: any USB power bank (5V, >=1A). 5.1k on CC1/CC2 makes USB-C banks switch on.\n"
           "+5V here feeds ONLY the vibration motors.", 160.02, 71.12)

    # Eight identical low-side drivers, two rows of four.
    for k, (i, short, gpio) in enumerate(CHANNELS):
        col, row = k % 4, k // 4
        x0 = 160.02 + col * 55.88
        y0 = 116.84 + row * 78.74
        pad = "PAD%d_%s" % (i, short)
        gate, mot = "GATE%d" % i, "MOT%d" % i
        s.text("Pad %d (%s) - GPIO%d" % (i, short, gpio), x0 - 5.08, y0 - 33.02, size=1.524)
        s.place("Connector_Generic:Conn_01x02", "J%d" % (10 + i), "Pad %d %s" % (i, short),
                x0 + 43.18, y0 - 20.32, footprint=FP["JST"], pin_nets={"1": "+5V", "2": mot})
        s.place("Diode:SS14", "D%d" % (10 + i), "SS14", x0 + 20.32, y0 - 10.16, footprint=FP["D"],
                pin_nets={"1": "+5V", "2": mot})
        s.place("Device:R", "R%d" % (10 + i), "100", x0, y0 + 2.54, footprint=FP["R"],
                pin_nets={"1": pad, "2": gate})
        s.place("Transistor_FET:AO3400A", "Q%d" % (10 + i), "AO3400A", x0 + 20.32, y0 + 12.7,
                footprint=FP["Q"], pin_nets={"1": gate, "2": "GND", "3": mot,
                                             "G": gate, "S": "GND", "D": mot})
        s.place("Device:R", "R%d" % (20 + i), "100k", x0 + 35.56, y0 + 20.32, footprint=FP["R"],
                pin_nets={"1": gate, "2": "GND"})

    s.text("Each pad: 10 mm coin vibration motor (3V ERM, ~80 mA) on a 2-pin JST-PH lead.\n"
           "Firmware caps PWM at ~65% so the 3V motors see ~3.3V average from the 5V rail.\n"
           "SS14 flyback diode across every motor. 100k pulldown keeps motors off during ESP32 boot.",
           45.72, 165.1)

    write_custom_lib(s.libsym("Ordana:ESP32-DevKitC_V4"))
    path = os.path.join(OUT_DIR, PROJECT + ".kicad_sch")
    s.save(path, "Ordana Sak v0 - vest driver")
    print("wrote", path)


if __name__ == "__main__":
    if not os.path.isdir(SYM_DIR):
        sys.exit("KiCad symbol libraries not found at %s (set KICAD_SHARE)" % SYM_DIR)
    build()

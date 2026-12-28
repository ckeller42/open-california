"""Build the simplified van model in Blender, render its views and save `out/van.blend`.

Run with `blender -b --factory-startup -P build.py` after `textures.py`.
"""

import math
import os

import bpy
from bpy_extras.object_utils import world_to_camera_view as W
from mathutils import Vector

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "")

D = bpy.data
C = bpy.context
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = C.scene


def mat(n, c, r=0.4, m=0, e=0, coat=0):
    a = D.materials.new(n)
    a.use_nodes = True
    b = a.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = r
    b.inputs["Metallic"].default_value = m
    b.inputs["Coat Weight"].default_value = coat
    if e:
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = e
    return a


WHITE = mat("white", (0.74, 0.74, 0.72), 0.4, coat=0.1)
BLACK = mat("black", (0.012, 0.012, 0.014), 0.45)
RUB = mat("rubber", (0.01, 0.01, 0.01), 0.8)
ALU = mat("alu", (0.35, 0.36, 0.38), 0.35, 0.9)
RIM = mat("rim", (0.045, 0.045, 0.05), 0.3, 0.5)
AWN = mat("awning", (0.075, 0.08, 0.09), 0.38)
ORANGE = mat("sensor", (1, 0.17, 0.0), 0.4, e=0.35)
GROUND = mat("ground", (0.50, 0.52, 0.55), 0.9)


def extr(n, pts, axis, a, b):
    v = []
    k = len(pts)
    for t in (a, b):
        for p, q in pts:
            v.append({"y": (p, t, q), "x": (t, p, q), "z": (p, q, t)}[axis])
    fs = [tuple(range(k)), tuple(range(2 * k - 1, k - 1, -1))] + [
        (i, (i + 1) % k + 0, (i + 1) % k + k, i + k) for i in range(k)
    ]
    me = D.meshes.new(n)
    me.from_pydata(v, [], fs)
    o = D.objects.new(n, me)
    sc.collection.objects.link(o)
    C.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    o.select_set(False)
    return o


def apply(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    C.view_layer.objects.active = o
    bpy.ops.object.convert(target="MESH")


def boo(o, t, op):
    m = o.modifiers.new("b", "BOOLEAN")
    m.operation = op
    m.object = t
    m.solver = "EXACT"
    apply(o)
    D.objects.remove(t)


def bev(o, w, s=4):
    m = o.modifiers.new("v", "BEVEL")
    m.width = w
    m.segments = s
    m.limit_method = "ANGLE"
    for p in o.data.polygons:
        p.use_smooth = True


def box(n, x0, x1, y0, y1, z0, z1, m, b=0.01):
    o = extr(n, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], "y", y0, y1)
    o.data.materials.append(m)
    bev(o, b)
    return o


def arc(cx, cy, r, a0, a1, n=8):
    return [
        (
            cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
            cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)),
        )
        for i in range(n + 1)
    ]


def cat(p, n=6):
    q = [p[0]] + p + [p[-1]]
    o = []
    for i in range(1, len(q) - 2):
        for k in range(n):
            t = k / n
            o.append(
                tuple(
                    0.5
                    * (
                        2 * q[i][j]
                        + (q[i + 1][j] - q[i - 1][j]) * t
                        + (2 * q[i - 1][j] - 5 * q[i][j] + 4 * q[i + 1][j] - q[i + 2][j]) * t * t
                        + (3 * q[i][j] - q[i - 1][j] - 3 * q[i + 1][j] + q[i + 2][j]) * t**3
                    )
                    for j in (0, 1)
                )
            )
    return o + [p[-1]]


# Outer dimensions: 5173 x 1941 x 1972 mm, wheelbase 3124 mm (ADAC catalogue)
# --- body: side profile x rear profile x plan view
side = cat(
    [
        (0.16, 0.22),
        (0.03, 0.36),
        (0.0, 0.56),
        (0.03, 0.78),
        (0.13, 0.96),
        (0.34, 1.09),
        (0.70, 1.21),
        (1.02, 1.31),
        (1.42, 1.56),
        (1.80, 1.755),
        (2.15, 1.835),
        (2.8, 1.862),
        (4.0, 1.862),
        (4.70, 1.845),
        (4.96, 1.80),
        (5.01, 1.70),
        (5.07, 1.42),
        (5.115, 1.10),
        (5.115, 0.80),
        (5.10, 0.64),
        (5.165, 0.60),
        (5.173, 0.46),
        (5.14, 0.32),
        (5.04, 0.24),
    ]
)
body = extr("body", side, "y", -1, 1)
half = cat(
    [
        (0.86, 0.20),
        (0.945, 0.33),
        (0.9705, 0.60),
        (0.9705, 0.90),
        (0.955, 1.13),
        (0.925, 1.32),
        (0.865, 1.60),
        (0.80, 1.77),
        (0.70, 1.86),
    ]
)
sec = half + [(-a, b) for a, b in reversed(half)]
boo(body, extr("s", sec, "x", -0.5, 6), "INTERSECT")
hw = 0.97
pr = cat(
    [
        (0.0, 0.0),
        (0.015, 0.35),
        (0.09, 0.64),
        (0.30, 0.85),
        (0.75, 0.955),
        (1.3, 0.9705),
        (3.9, 0.9705),
        (4.55, 0.955),
        (4.90, 0.90),
        (5.08, 0.76),
        (5.15, 0.50),
        (5.173, 0.0),
    ]
)
plan = pr + [(a, -b) for a, b in reversed(pr[1:-1])]
boo(body, extr("p", plan, "z", 0, 2.5), "INTERSECT")
AX = (0.93, 4.054)
for x in AX:
    for s in (-1, 1):
        boo(
            body,
            extr(
                "w", arc(x, 0.36, 0.42, 0, 345, 40), "y", 0.66 * s if s > 0 else -1.2, 1.2 if s > 0 else -0.66
            ),
            "DIFFERENCE",
        )
m = body.modifiers.new("r", "REMESH")
m.mode = "VOXEL"
m.voxel_size = 0.011
m.use_smooth_shade = True
m = body.modifiers.new("s", "SMOOTH")
m.factor = 0.5
m.iterations = 14
apply(body)
for p in body.data.polygons:
    p.use_smooth = True
# paint by projection
pm = D.materials.new("paint")
pm.use_nodes = True
nt = pm.node_tree
N = nt.nodes
L = nt.links
bs = N["Principled BSDF"]
bs.inputs["Roughness"].default_value = 0.38
bs.inputs["Coat Weight"].default_value = 0.15
geo = N.new("ShaderNodeNewGeometry")
sp = N.new("ShaderNodeSeparateXYZ")
L.new(geo.outputs["Position"], sp.inputs[0])
sn = N.new("ShaderNodeSeparateXYZ")
L.new(geo.outputs["Normal"], sn.inputs[0])


def ma(op, a, b):
    n = N.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L.new(v, n.inputs[i])
    return n.outputs[0]


def tex(f, u, w):
    c = N.new("ShaderNodeCombineXYZ")
    L.new(ma("DIVIDE", u, w), c.inputs[0])
    L.new(ma("DIVIDE", sp.outputs[2], 2.1), c.inputs[1])
    t = N.new("ShaderNodeTexImage")
    t.image = D.images.load(DIR + f)
    t.extension = "EXTEND"
    L.new(c.outputs[0], t.inputs[0])
    return t.outputs[0]


yy = ma("ADD", sp.outputs[1], 1.0)
ts = tex("side.png", sp.outputs[0], 5.2)
tr = tex("rear.png", yy, 2.0)
tf = tex("front.png", yy, 2.0)


def mix(f, a, b):
    n = N.new("ShaderNodeMix")
    n.data_type = "RGBA"
    L.new(f, n.inputs[0])
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            n.inputs[i].default_value = v
        else:
            L.new(v, n.inputs[i])
    return n.outputs[2]


c = mix(ma("GREATER_THAN", sn.outputs[0], 0.60), ts, tr)
c = mix(ma("LESS_THAN", sn.outputs[0], -0.35), c, tf)
top = ma("MULTIPLY", ma("GREATER_THAN", sn.outputs[2], 0.80), ma("GREATER_THAN", sp.outputs[2], 1.80))
c = mix(top, c, (0.76, 0.76, 0.74, 1))
L.new(c, bs.inputs["Base Color"])
body.data.materials.clear()
body.data.materials.append(pm)
body.data.polygons.foreach_set("material_index", [0] * len(body.data.polygons))
# --- wheels
for x in AX:
    for s in (-1, 1):

        def cyl(r, d, y, m, b, x=x, s=s):
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=96, radius=r, depth=d, location=(x, y * s, 0.355), rotation=(math.pi / 2, 0, 0)
            )
            o = C.object
            o.data.materials.append(m)
            bev(o, b)
            return o

        cyl(0.355, 0.23, 0.83, RUB, 0.03)
        cyl(0.245, 0.02, 0.945, BLACK, 0.004)
        cyl(0.055, 0.03, 0.955, RIM, 0.006)
        for k in range(10):
            a = k * math.pi / 5
            bpy.ops.mesh.primitive_cube_add(
                size=1,
                location=(x + 0.145 * math.cos(a), 0.955 * s, 0.355 + 0.145 * math.sin(a)),
                rotation=(0, -a, 0),
            )
            o = C.object
            o.scale = (0.20, 0.02, 0.032)
            o.data.materials.append(RIM)
        o = cyl(0.262, 0.02, 0.948, RIM, 0.004)
        o2 = cyl(0.238, 0.1, 0.95, RIM, 0)
        bpy.ops.object.select_all(action="DESELECT")
        boo(o, o2, "DIFFERENCE")


# --- pop-up roof: black seal, white shell (rounded corners)
def rr(x0, x1, h, r):
    return (
        arc(x0 + r, -h + r, r, 180, 270)
        + arc(x1 - r, -h + r, r, 270, 360)
        + arc(x1 - r, h - r, r, 0, 90)
        + arc(x0 + r, h - r, r, 90, 180)
    )


o = extr("seal", rr(1.93, 4.93, 0.745, 0.13), "z", 1.835, 1.885)
o.data.materials.append(RUB)
bev(o, 0.018)
o = extr("roof", rr(1.95, 4.91, 0.727, 0.12), "z", 1.875, 1.972)
o.data.materials.append(WHITE)
bev(o, 0.04, 8)
# --- C-rails and two Califaktur solar modules, 925 x 780 x 4 mm each, on 2 mm sheets
CELL = mat("cell", (0.012, 0.014, 0.022), 0.22, coat=0.4)
LINE = mat("line", (0.16, 0.17, 0.19), 0.4, 0.5)
BOLT = mat("bolt", (0.55, 0.55, 0.55), 0.3, 0.9)
for s in (-1, 1):
    box("crail", 2.15, 4.78, min(0.505 * s, 0.535 * s), max(0.505 * s, 0.535 * s), 1.968, 1.980, BLACK, 0.003)
for x0 in (2.96, 3.76):
    box("sheet", x0 - 0.008, x0 + 0.788, -0.545, 0.545, 1.980, 1.984, BLACK, 0.001)
    box("module", x0, x0 + 0.78, -0.4625, 0.4625, 1.984, 1.988, CELL, 0.001)
    for k in range(5):
        x = x0 + 0.03 + 0.18 * k
        box("line", x - 0.0012, x + 0.0012, -0.445, 0.445, 1.988, 1.9884, LINE, 0)
    for y in (-0.445, 0, 0.445):
        box("line", x0 + 0.03, x0 + 0.75, y - 0.0012, y + 0.0012, 1.988, 1.9884, LINE, 0)
    for x in (x0 + 0.05, x0 + 0.39, x0 + 0.73):
        for s in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=16, radius=0.009, depth=0.006, location=(x, 0.52 * s, 1.987)
            )
            C.object.data.materials.append(BOLT)
# --- awning on the left side (y<0), roof rail, brackets, thermometer
o = extr(
    "case",
    [
        (-0.950, 1.900),
        (-0.850, 1.900),
        (-0.835, 1.925),
        (-0.835, 2.010),
        (-0.855, 2.035),
        (-0.905, 2.035),
        (-0.950, 2.005),
        (-0.975, 1.950),
    ],
    "x",
    2.02,
    4.80,
)
o.data.materials.append(AWN)
bev(o, 0.014, 6)
for x0, x1 in ((2.0, 2.03), (4.79, 4.83)):
    o = extr(
        "cap",
        [
            (-0.955, 1.893),
            (-0.843, 1.893),
            (-0.828, 1.92),
            (-0.828, 2.016),
            (-0.850, 2.043),
            (-0.908, 2.043),
            (-0.957, 2.011),
            (-0.983, 1.95),
        ],
        "x",
        x0,
        x1,
    )
    o.data.materials.append(BLACK)
    bev(o, 0.008)
# roof spoiler above the tailgate
o = extr(
    "spoiler",
    [(4.80, -0.74), (5.06, -0.72), (5.10, -0.62), (5.12, 0), (5.10, 0.62), (5.06, 0.72), (4.80, 0.74)],
    "z",
    1.795,
    1.838,
)
o.data.materials.append(WHITE)
bev(o, 0.016)
o = extr(
    "spoiler2",
    [(4.80, -0.73), (5.055, -0.71), (5.095, -0.61), (5.115, 0), (5.095, 0.61), (5.055, 0.71), (4.80, 0.73)],
    "z",
    1.772,
    1.797,
)
o.data.materials.append(BLACK)
bev(o, 0.008)
box("rail", 2.05, 4.86, -0.800, -0.770, 1.850, 1.872, RUB, 0.005)
for x in (2.25, 3.40, 4.63):
    box("br", x, x + 0.11, -0.850, -0.765, 1.868, 1.900, BLACK, 0.006)
    box("br2", x, x + 0.11, -0.836, -0.822, 1.868, 1.99, BLACK, 0.004)
# mirror
for s in (-1, 1):
    box("mirror", 1.52, 1.66, min(0.95 * s, 1.12 * s), max(0.95 * s, 1.12 * s), 1.33, 1.48, BLACK, 0.03)
SX, SY, SZ = 4.72, -0.800, 1.945
t = box("thermo", SX - 0.0315, SX + 0.0315, -0.0115, 0.0115, -0.0175, 0.0175, ORANGE, 0.006)
t.location = (0, SY, SZ)
t.rotation_euler = (math.radians(68), 0, 0)
box("strap", SX - 0.004, SX + 0.004, -0.836, -0.772, 1.944, 1.950, BLACK, 0.001)
# --- light, ground, cameras
bpy.ops.mesh.primitive_plane_add(size=200)
C.object.data.materials.append(GROUND)
w = D.worlds.new("w")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.90, 0.96, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.42


def area(loc, to, sz, p):
    l = D.lights.new("a", "AREA")
    l.size = sz
    l.energy = p
    o = D.objects.new("a", l)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


area((5, -6, 7), (2.6, 0, 1), 5, 420)
area((9, 1, 5), (4.5, 0, 1), 3, 130)


def cam(loc, to, lens):
    c = D.cameras.new("c")
    c.lens = lens
    o = D.objects.new("c", c)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


sc.render.engine = "CYCLES"
p = C.preferences.addons["cycles"].preferences
sc.cycles.device = "CPU"
for backend in ("OPTIX", "CUDA", "METAL"):
    try:
        p.compute_device_type = backend
    except TypeError:  # this Blender build does not offer the backend
        continue
    p.get_devices()
    for d in p.devices:
        d.use = d.type == backend
    if any(d.use for d in p.devices):
        sc.cycles.device = "GPU"
        break
print("CYCLES", sc.cycles.device, p.compute_device_type)
sc.cycles.use_denoising = True
sc.view_settings.view_transform = "Standard"

for n, cc, res, sm in (
    ("overview", cam((9.6, -7.6, 4.1), (2.85, -0.1, 0.92), 62), (1600, 1000), 128),
    ("detail", cam((5.42, -0.90, 2.30), (4.66, -0.775, 1.93), 62), (1000, 1000), 160),
    ("profile", cam((2.6, -14, 1.3), (2.6, 0, 1.0), 85), (1600, 700), 64),
    ("front", cam((-4.2, -6.6, 2.6), (2.2, -0.1, 0.9), 60), (1600, 1000), 96),
):
    sc.camera = cc
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.cycles.samples = sm
    sc.render.filepath = DIR + ("front_view" if n == "front" else n) + ".png"
    C.view_layer.update()
    q = W(sc, cc, Vector((SX, SY, SZ)))
    print("POS", n, round(q.x * res[0]), round((1 - q.y) * res[1]))
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=DIR + "van.blend", compress=True)

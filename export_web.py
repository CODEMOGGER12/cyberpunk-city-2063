"""
export_web.py - export the city for the web viewer in docs/ (GitHub Pages).

Builds the city with generate_city.py, then merges its ~100k objects into one
mesh per material (a browser can't draw that many separate objects), and writes:

    docs/city.glb    the whole city, Draco-compressed
    docs/city.json   material settings, camera views, smog outline, sun and moon

Blender's node materials don't survive export, so the viewer (docs/app.js)
rebuilds them as WebGL shaders from the settings in city.json.

Run:  blender -b --python export_web.py
"""

import inspect
import json
import math
import os
import random
import re

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "generate_city.py")
OUT = os.path.join(HERE, "docs")
os.makedirs(OUT, exist_ok=True)

# ---- build the city, remembering the settings every material was made with ----
src = open(GEN).read()
for name, value in (("RENDER_ON_RUN", "False"), ("SAVE_BLEND", "False"), ("DAYTIME", "False")):
    src = re.sub(rf"^{name}\s*=.*$", f"{name} = {value}", src, flags=re.M)
hook = '''
WEB_MATS = {}
def _web_wrap(fn, kind):
    sig = inspect.signature(fn)
    def wrapped(*a, **k):
        b = sig.bind(*a, **k)
        b.apply_defaults()
        args = dict(b.arguments)
        WEB_MATS[args.pop("name")] = dict(kind=kind, **args)
        return fn(*a, **k)
    return wrapped
facade_material = _web_wrap(facade_material, "facade")
emission_material = _web_wrap(emission_material, "emission")
wet_material = _web_wrap(wet_material, "wet")
corrugated_material = _web_wrap(corrugated_material, "tin")
'''
marker = "clear_scene()\nscene = bpy.context.scene\n"
assert src.count(marker) == 1
src = src.replace(marker, hook + marker)
city = {"__file__": GEN, "__name__": "__main__", "inspect": inspect}
exec(compile(src, GEN, "exec"), city)
C = city
bpy.context.view_layer.update()            # object matrices are stale until this runs

# ---- camera views (Blender coordinates, Z up) ----
cameras = []
for ob in sorted(C["CAMS"].objects, key=lambda o: o.name):
    fwd = ob.matrix_world.to_3x3() @ Vector((0, 0, -1))
    target = ob.location + fwd * 200
    cameras.append({"name": ob.name, "pos": list(ob.location), "target": list(target), "lens": ob.data.lens})

# ---- merge every mesh into one buffer per material ----
mesh_cache = {}


def mesh_arrays(me):
    if me.name in mesh_cache:
        return mesh_cache[me.name]
    me.calc_loop_triangles()
    nv, nl, nt = len(me.vertices), len(me.loops), len(me.loop_triangles)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    lv = np.empty(nl, np.int32)
    me.loops.foreach_get("vertex_index", lv)
    cn = np.empty(nl * 3, np.float32)
    me.corner_normals.foreach_get("vector", cn)
    tl = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tl)
    tm = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get("material_index", tm)
    ground = None
    if "ground" in me.attributes:
        g = np.empty(nv, np.float32)
        me.attributes["ground"].data.foreach_get("value", g)
        ground = g[lv]
    parts = {}
    for slot in np.unique(tm):
        tris = tl.reshape(-1, 3)[tm == slot]
        used, remap = np.unique(tris, return_inverse=True)
        parts[int(slot)] = (co.reshape(-1, 3)[lv[used]], cn.reshape(-1, 3)[used],
                            remap.reshape(-1).astype(np.uint32),
                            None if ground is None else ground[used])
    mesh_cache[me.name] = parts
    return parts


buffers = {}          # material name -> lists of positions, normals, colours, indices
rng = random.Random(2063)
skip = ("Smog", "Smog_Shade", "Cloud_Deck")
for ob in list(bpy.data.objects):
    if ob.type != "MESH" or ob.name.startswith(skip) or not ob.material_slots:
        continue
    m = np.array(ob.matrix_world, np.float32)
    nm = np.linalg.inv(m[:3, :3]).T
    r1, r2 = rng.random(), rng.random()
    for slot, (pos, nor, idx, ground) in mesh_arrays(ob.data).items():
        mat = ob.material_slots[min(slot, len(ob.material_slots) - 1)].material
        if mat is None:
            continue
        p = pos @ m[:3, :3].T + m[:3, 3]
        n = nor @ nm.T
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-8)
        col = np.empty((len(p), 4), np.float32)
        col[:, 0] = r1 if ground is None else ground
        col[:, 1] = r2
        col[:, 2] = 0.0
        col[:, 3] = 1.0
        b = buffers.setdefault(mat.name, {"p": [], "n": [], "c": [], "i": [], "count": 0})
        b["p"].append(p)
        b["n"].append(n)
        b["c"].append(col)
        b["i"].append(idx + b["count"])
        b["count"] += len(p)

# replace the whole scene with the merged meshes
mats = {name: bpy.data.materials[name] for name in buffers}
bpy.data.batch_remove([o for o in bpy.data.objects])
total_v = total_t = 0
for name, b in buffers.items():
    pos = np.concatenate(b["p"])
    nor = np.concatenate(b["n"])
    col = np.concatenate(b["c"])
    idx = np.concatenate(b["i"]).astype(np.int32)
    nv, nt = len(pos), len(idx) // 3
    total_v += nv
    total_t += nt
    me = bpy.data.meshes.new(name)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", pos.ravel())
    me.loops.add(nt * 3)
    me.loops.foreach_set("vertex_index", idx)
    me.polygons.add(nt)
    me.polygons.foreach_set("loop_start", np.arange(0, nt * 3, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.normals_split_custom_set_from_vertices(nor)
    ca = me.color_attributes.new("Col", "BYTE_COLOR", "POINT")
    ca.data.foreach_set("color", col.ravel())
    me.color_attributes.active_color = ca
    me.materials.append(mats[name])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    print(f"[web] {name}: {nv} verts, {nt} tris")
print(f"[web] total {total_v} verts, {total_t} tris in {len(buffers)} meshes")

glb = os.path.join(OUT, "city.glb")
bpy.ops.export_scene.gltf(
    filepath=glb, export_format="GLB", export_yup=False, export_texcoords=False, export_normals=True,
    export_vertex_color="ACTIVE", export_materials="PLACEHOLDER", export_cameras=False, export_lights=False,
    export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
    export_draco_position_quantization=16, export_draco_normal_quantization=10,
    export_draco_color_quantization=8)

# ---- everything the viewer needs to rebuild the look ----
moon_dir = C["moon_dir"]
info = {
    "materials": {k: v for k, v in C["WEB_MATS"].items() if k in buffers},
    "meshes": sorted(buffers),
    "cameras": cameras,
    "city_r": C["city_r"],
    "edge_waves": C["EDGE_WAVES"],
    "haze_height": C["HAZE_HEIGHT"],
    "smog_spill": C["SMOG_SPILL"],
    "wall_height": C["WALL_HEIGHT"] if C["CITY_WALL"] else 0,
    "sun_direction": list(Vector(C["SUN_DIRECTION"]).normalized()),
    "moon_direction": list(moon_dir),
    "sky_zenith": C["SKY_ZENITH"], "sky_horizon": C["SKY_HORIZON"],
    "night_zenith": C["NIGHT_ZENITH"], "night_horizon": C["NIGHT_HORIZON"],
    "smog_color": C["SMOG_COLOR"], "smog_glow_color": C["SMOG_GLOW_COLOR"], "seep_color": C["SEEP_COLOR"],
    "moon_color": C["MOON_COLOR"],
    "desert_radius": C["DESERT_RADIUS"],
}
with open(os.path.join(OUT, "city.json"), "w") as f:
    json.dump(info, f, indent=1, default=lambda o: list(o) if hasattr(o, "__iter__") else str(o))
print(f"[web] wrote {glb} ({os.path.getsize(glb) / 1e6:.1f} MB) and city.json")
